"""Update checker: pre-flight compatibility evaluation, impact calculation, and throttling."""

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import sys
from typing import Any, Optional, Sequence

from esim_tm.adapters.base import PackageAdapter, select_adapter
from esim_tm.config import (
    load_functions,
    load_matching_config,
    load_settings,
    load_tools,
    load_user_override,
)
from esim_tm.db import (
    get_meta,
    has_failed_fingerprint,
    init_db,
    set_meta,
)
from esim_tm.discovery import discover_all_tools
from esim_tm.fingerprint import generate_fingerprint
from esim_tm.functions import resolve_selected_functions
from esim_tm.manifest import build_manifest
from esim_tm.matching import match_environment
from esim_tm.registry import load_registry, lookup
from esim_tm.risk import classify_risk_level
from esim_tm.versions import normalise_version

logger = logging.getLogger(__name__)


@dataclass
class UpdateItem:
    """An available package update for an external tool."""

    tool: str
    package: str
    installed_version: str
    candidate_version: str
    impact_score: float
    function_impacts: dict[str, str]  # {function_name: "HIGH"|"MEDIUM"|"LOW"}
    compatibility: str  # "VERIFIED_COMPATIBLE" | "NOT_YET_VERIFIED" | "PREVIOUSLY_FAILED_HERE"
    proposed_manifest: dict[str, Any]
    proposed_fingerprint: str
    proposed_short_id: str
    diff: list[dict[str, Any]]
    refuse: bool = False
    refuse_reason: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        """Convert UpdateItem to dictionary representation."""
        return {
            "tool": self.tool,
            "package": self.package,
            "installed_version": self.installed_version,
            "candidate_version": self.candidate_version,
            "impact_score": round(self.impact_score, 4),
            "function_impacts": self.function_impacts,
            "compatibility": self.compatibility,
            "proposed_fingerprint": self.proposed_fingerprint,
            "proposed_short_id": self.proposed_short_id,
            "diff": self.diff,
            "refuse": self.refuse,
            "refuse_reason": self.refuse_reason,
        }


@dataclass
class CheckUpdatesResult:
    """Result of an update check invocation."""

    updates: list[UpdateItem]
    throttled: bool = False
    message: Optional[str] = None
    last_check: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        """Convert CheckUpdatesResult to dictionary."""
        return {
            "throttled": self.throttled,
            "message": self.message,
            "last_check": self.last_check,
            "updates": [u.to_dict() for u in self.updates],
        }


def resolve_tool_package_name(tool_name: str, tools_cfg: dict[str, Any], adapter_name: str) -> Optional[str]:
    """Resolve the package name for a tool given the active package adapter."""
    cfg = tools_cfg.get(tool_name, {})
    if adapter_name == "apt":
        return cfg.get("apt_package")
    elif adapter_name == "choco":
        return cfg.get("choco_package")
    elif adapter_name == "brew":
        return cfg.get("brew_package")
    return None


def get_skipped_versions(db_path: Optional[Path | str] = None) -> dict[str, list[str]]:
    """Retrieve mapping of tool -> skipped versions from DB meta."""
    meta_val = get_meta("skip_versions", default="{}", db_path=db_path)
    try:
        return json.loads(meta_val or "{}")
    except Exception:
        return {}


def add_skip_version(tool: str, version: str, db_path: Optional[Path | str] = None) -> None:
    """Record a version to skip in the DB meta."""
    skips = get_skipped_versions(db_path=db_path)
    tool_skips = skips.setdefault(tool, [])
    if version not in tool_skips:
        tool_skips.append(version)
    set_meta("skip_versions", json.dumps(skips), db_path=db_path)


def check_updates(
    adapter: Optional[PackageAdapter] = None,
    selected_functions: Optional[Sequence[str]] = None,
    force: bool = False,
    registry_path: Optional[Path | str] = None,
    db_path: Optional[Path | str] = None,
    config_dir: Optional[Path | str] = None,
    override_path: Optional[Path | str] = None,
) -> CheckUpdatesResult:
    """Check for external tool updates with pre-flight compatibility evaluation.

    Rules:
    - Compares installed vs candidate versions via adapter.
    - Evaluates proposed manifest fingerprint:
        - previously failed locally -> PREVIOUSLY_FAILED_HERE (refuse unless force)
        - exact match in registry -> VERIFIED_COMPATIBLE
        - else -> NOT_YET_VERIFIED (with diff)
    - Function-aware impact: weight(function, tool) mapped to HIGH/MEDIUM/LOW.
    - Throttling: checks last_check timestamp in meta against settings interval unless force.
    - Respects skipped version list in meta.
    - Sorts updates by highest impact score first.

    Args:
        adapter: Optional PackageAdapter (defaults to select_adapter()).
        selected_functions: Active functions.
        force: Bypass throttling and previously failed blocks.
        registry_path: Registry compat.json path.
        db_path: SQLite history DB path.
        config_dir: Config directory path.
        override_path: Optional esim-tm.toml path.

    Returns:
        CheckUpdatesResult dataclass.
    """
    settings = load_settings(config_dir)
    tools_cfg = load_tools(config_dir, override_path)
    functions_cfg = load_functions(config_dir, tools_cfg)
    matching_cfg = load_matching_config(config_dir)
    overrides = load_user_override(override_path)

    init_db(db_path)
    active_adapter = adapter or select_adapter()

    # 1. Throttling check
    interval_hours = float(settings.get("update_check_interval_hours", 24))
    last_check_str = get_meta("last_check_ts", db_path=db_path)
    now = datetime.now(timezone.utc)

    if not force and last_check_str:
        try:
            last_dt = datetime.fromisoformat(last_check_str)
            elapsed_hours = (now - last_dt).total_seconds() / 3600.0
            if elapsed_hours < interval_hours:
                msg = (
                    f"Update check throttled. Checked {elapsed_hours:.1f}h ago "
                    f"(interval: {interval_hours}h). Use --force to check now."
                )
                logger.info(msg)
                return CheckUpdatesResult(
                    updates=[],
                    throttled=True,
                    message=msg,
                    last_check=last_check_str,
                )
        except Exception as e:
            logger.warning("Could not parse last_check_ts '%s': %e", last_check_str, e)

    # Record current timestamp
    set_meta("last_check_ts", now.isoformat(), db_path=db_path)

    selected = resolve_selected_functions(
        cli_flag=selected_functions,
        overrides=overrides,
        functions_cfg=functions_cfg,
    )

    # 2. Current environment discovery
    discovery_res = discover_all_tools(tools_cfg, settings, overrides)
    current_manifest = build_manifest(discovery_res)
    registry = load_registry(registry_path)
    skip_map = get_skipped_versions(db_path=db_path)

    updates: list[UpdateItem] = []

    # 3. Check each tool for candidate updates
    for tool_name, disc in discovery_res.items():
        pkg_name = resolve_tool_package_name(tool_name, tools_cfg, active_adapter.name)
        if not pkg_name:
            continue

        installed_v = active_adapter.installed_version(pkg_name)
        if not installed_v and disc.raw_version:
            installed_v = disc.raw_version

        candidate_v = active_adapter.candidate_version(pkg_name)
        if not candidate_v or not installed_v:
            continue

        if candidate_v == installed_v:
            continue

        # Skip version check
        if not force and candidate_v in skip_map.get(tool_name, []):
            logger.debug("Skipping ignored version %s for %s", candidate_v, tool_name)
            continue

        # Build proposed manifest
        norm_candidate = normalise_version(candidate_v)
        proposed_manifest = json.loads(json.dumps(current_manifest))
        proposed_manifest.setdefault("tools", {})[tool_name] = norm_candidate

        proposed_fp = generate_fingerprint(proposed_manifest)

        # Pre-flight compatibility evaluation
        diff: list[dict[str, Any]] = []
        refuse = False
        refuse_reason = None

        if has_failed_fingerprint(proposed_fp.full_hash, db_path=db_path):
            compatibility = "PREVIOUSLY_FAILED_HERE"
            refuse = not force
            refuse_reason = "This version previously failed smoke verification on this machine"
        else:
            exact_hit = lookup(proposed_fp.full_hash, registry)
            if exact_hit:
                compatibility = "VERIFIED_COMPATIBLE"
            else:
                compatibility = "NOT_YET_VERIFIED"
                match_res = match_environment(
                    current_manifest=proposed_manifest,
                    registry=registry,
                    selected_functions=selected,
                    matching_cfg=matching_cfg,
                    settings_cfg=settings,
                    functions_cfg=functions_cfg,
                )
                if match_res and match_res.diff:
                    diff = [d.to_dict() for d in match_res.diff]

        # Function-aware impact
        fn_impacts: dict[str, str] = {}
        tool_weights: list[float] = []
        for fn in selected:
            w = float(functions_cfg.get(fn, {}).get(tool_name, 0.0))
            tool_weights.append(w)
            fn_impacts[fn] = classify_risk_level(w, settings)

        impact_score = max(tool_weights) if tool_weights else 0.0

        updates.append(
            UpdateItem(
                tool=tool_name,
                package=pkg_name,
                installed_version=installed_v,
                candidate_version=candidate_v,
                impact_score=impact_score,
                function_impacts=fn_impacts,
                compatibility=compatibility,
                proposed_manifest=proposed_manifest,
                proposed_fingerprint=proposed_fp.full_hash,
                proposed_short_id=proposed_fp.short_id,
                diff=diff,
                refuse=refuse,
                refuse_reason=refuse_reason,
            )
        )

    # Sort by highest impact first
    updates.sort(key=lambda u: u.impact_score, reverse=True)

    return CheckUpdatesResult(
        updates=updates,
        throttled=False,
        message=None,
        last_check=now.isoformat(),
    )


def render_update_box(update: UpdateItem) -> str:
    """Format a popup-style text box for an available update."""
    impact_items = [f"{fn} {lvl}" for fn, lvl in update.function_impacts.items()]
    impact_str = ", ".join(impact_items) if impact_items else "NONE"

    width = 62
    lines = [
        "+" + "-" * (width - 2) + "+",
        "|" + "UPDATE AVAILABLE".center(width - 2) + "|",
        "+" + "-" * (width - 2) + "+",
        f"{update.tool}: {update.installed_version} -> {update.candidate_version}",
        f"Impact: {impact_str}",
        f"Compatibility: {update.compatibility.replace('_', ' ')}",
    ]
    if update.refuse:
        lines.append(f"Notice: {update.refuse_reason} (use --force to override)")
    lines.append("[U]pdate  [L]ater  [S]kip version")
    return "\n".join(lines)
