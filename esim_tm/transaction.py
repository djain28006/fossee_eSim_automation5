"""Transaction engine: install, update, and rollback state machine with snapshot safety."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
import json
import logging
from pathlib import Path
import sys
from typing import Any, Optional, Sequence

from esim_tm.adapters.base import CommandResult, PackageAdapter, select_adapter
from esim_tm.config import (
    load_functions,
    load_mandatory_config,
    load_matching_config,
    load_settings,
    load_tools,
    load_user_override,
)
from esim_tm.db import (
    get_default_db_path,
    get_environment,
    get_last_good,
    has_failed_fingerprint,
    init_db,
    record_action,
    record_environment,
    record_install,
    record_tests,
)
from esim_tm.discovery import DiscoveryResult, discover_all_tools
from esim_tm.fingerprint import FingerprintResult, generate_fingerprint
from esim_tm.functions import resolve_selected_functions
from esim_tm.health import SystemHealthResult, evaluate_system_health
from esim_tm.manifest import build_manifest
from esim_tm.matching import match_environment
from esim_tm.registry import load_registry, lookup
from esim_tm.smoke.runner import run_all_smoke_tests
from esim_tm.trace import Trace
from esim_tm.updates import resolve_tool_package_name
from esim_tm.versions import normalise_version

logger = logging.getLogger(__name__)


class TransactionState(str, Enum):
    IDLE = "IDLE"
    SNAPSHOT = "SNAPSHOT"
    PREFLIGHT = "PREFLIGHT"
    APPLY = "APPLY"
    VERIFY = "VERIFY"
    COMMIT = "COMMIT"
    ROLLBACK = "ROLLBACK"


@dataclass
class TransactionResult:
    """Outcome of a transaction execution."""

    success: bool
    state: TransactionState
    message: str
    actions: list[str] = field(default_factory=list)
    commands_run: list[list[str]] = field(default_factory=list)
    dry_run: bool = False
    rollback_status: Optional[str] = None  # "RESTORED" | "ROLLBACK_INCOMPLETE" | None
    snapshot_env_id: Optional[int] = None
    committed_env_id: Optional[int] = None
    fingerprint: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        """Convert TransactionResult to dictionary."""
        return {
            "success": self.success,
            "state": self.state.value,
            "message": self.message,
            "actions": self.actions,
            "commands_run": self.commands_run,
            "dry_run": self.dry_run,
            "rollback_status": self.rollback_status,
            "snapshot_env_id": self.snapshot_env_id,
            "committed_env_id": self.committed_env_id,
            "fingerprint": self.fingerprint,
        }


def get_package_cache_dir(settings: dict[str, Any]) -> Path:
    """Resolve and create local package cache directory."""
    dir_rel = settings.get("package_cache_dir", "data/cache")
    p = Path(dir_rel)
    p.mkdir(parents=True, exist_ok=True)
    return p


class TransactionManager:
    """Manages transactional state transitions for tool mutations."""

    def __init__(
        self,
        adapter: Optional[PackageAdapter] = None,
        db_path: Optional[Path | str] = None,
        config_dir: Optional[Path | str] = None,
        override_path: Optional[Path | str] = None,
        registry_path: Optional[Path | str] = None,
        trace: Optional[Trace] = None,
    ) -> None:
        self.settings = load_settings(config_dir)
        self.tools_cfg = load_tools(config_dir, override_path)
        self.functions_cfg = load_functions(config_dir, self.tools_cfg)
        self.mandatory_cfg = load_mandatory_config(config_dir)
        self.matching_cfg = load_matching_config(config_dir)
        self.overrides = load_user_override(override_path)

        self.db_path = Path(db_path) if db_path else get_default_db_path()
        init_db(self.db_path)

        self.adapter = adapter or select_adapter()
        self.registry_path = registry_path
        self.cache_dir = get_package_cache_dir(self.settings)
        self.trace = trace or Trace()
        self.state = TransactionState.IDLE

    def _prompt_confirmation(self, message: str) -> bool:
        """Prompt user for confirmation (y/n)."""
        sys.stdout.write(f"{message} [y/N]: ")
        sys.stdout.flush()
        try:
            choice = input().strip().lower()
            return choice in ("y", "yes")
        except EOFError:
            return False

    def install_or_update(
        self,
        tool: str,
        target_version: Optional[str] = None,
        action_name: str = "install",
        selected_functions: Optional[Sequence[str]] = None,
        hold: bool = False,
        dry_run: bool = False,
        yes: bool = False,
        simulate_failure: bool = False,
        force: bool = False,
    ) -> TransactionResult:
        """Execute transactional install or update flow."""
        self.state = TransactionState.IDLE
        actions_log: list[str] = []
        commands_run: list[list[str]] = []

        selected = resolve_selected_functions(
            cli_flag=selected_functions,
            overrides=self.overrides,
            functions_cfg=self.functions_cfg,
        )

        # Bug 1: Scope verification to selected functions that the changed tool is relevant to
        relevant_functions = [
            fn for fn in selected
            if float(self.functions_cfg.get(fn, {}).get(tool, 0.0)) > 0.0
        ]
        eval_functions = relevant_functions if relevant_functions else list(selected)

        pkg_name = resolve_tool_package_name(tool, self.tools_cfg, self.adapter.name)
        if not pkg_name:
            return TransactionResult(
                success=False,
                state=self.state,
                message=f"No package name configured for tool '{tool}' with adapter '{self.adapter.name}' in tools.toml",
            )

        # 1. Current state discovery
        current_discovery = discover_all_tools(self.tools_cfg, self.settings, self.overrides)
        current_manifest = build_manifest(current_discovery)
        snapshot_fp = generate_fingerprint(current_manifest)

        prev_tool_disc = current_discovery.get(tool)
        prev_installed_v = prev_tool_disc.raw_version if (prev_tool_disc and prev_tool_disc.status == "FOUND") else None

        # Build proposed manifest & fingerprint
        norm_v = normalise_version(target_version) if target_version else "latest"
        proposed_manifest = json.loads(json.dumps(current_manifest))
        proposed_manifest.setdefault("tools", {})[tool] = norm_v
        proposed_fp = generate_fingerprint(proposed_manifest)

        # 2. PREFLIGHT
        self.state = TransactionState.PREFLIGHT
        self.trace.add("PREFLIGHT", tool, "INFO", f"Checking target fingerprint {proposed_fp.short_id}")

        if not force and has_failed_fingerprint(proposed_fp.full_hash, db_path=self.db_path):
            msg = f"Refusing {action_name}: fingerprint {proposed_fp.short_id} previously failed verification on this machine. Use --force to override."
            self.trace.add("PREFLIGHT", tool, "FAIL", msg)
            return TransactionResult(
                success=False,
                state=self.state,
                message=msg,
                fingerprint=proposed_fp.full_hash,
            )

        planned_cmd = self.adapter.build_command("install", pkg_name, target_version)
        hold_cmd = self.adapter.build_command("hold", pkg_name) if hold else None

        if dry_run:
            msg = f"[dry-run] Planned action: {action_name} {tool} ({pkg_name})\n"
            msg += f"Command: {' '.join(planned_cmd)}"
            if hold_cmd:
                msg += f"\nHold command: {' '.join(hold_cmd)}"
            return TransactionResult(
                success=True,
                state=self.state,
                message=msg,
                commands_run=[planned_cmd] + ([hold_cmd] if hold_cmd else []),
                dry_run=True,
                fingerprint=proposed_fp.full_hash,
            )

        # Prompt user if not confirmed
        if not yes:
            prompt_text = f"Proceed with {action_name} of {tool} (command: {' '.join(planned_cmd)})?"
            if not self._prompt_confirmation(prompt_text):
                record_action(
                    action="abort",
                    tool=tool,
                    outcome="ABORTED",
                    details={"reason": "User refused confirmation", "target_version": target_version},
                    db_path=self.db_path,
                )
                return TransactionResult(
                    success=False,
                    state=self.state,
                    message="Transaction aborted by user.",
                )

        # 3. SNAPSHOT
        self.state = TransactionState.SNAPSHOT
        snapshot_env_id = record_environment(
            manifest=current_manifest,
            readable_id=snapshot_fp.readable_id,
            label="snapshot",
            db_path=self.db_path,
        )
        actions_log.append(f"Created pre-transaction snapshot #{snapshot_env_id} ({snapshot_fp.short_id})")
        self.trace.add("SNAPSHOT", tool, "PASS", f"Recorded snapshot #{snapshot_env_id}")

        # Compute pre-change health baseline for eval_functions
        pre_smoke = run_all_smoke_tests(
            discovery_results=current_discovery,
            tools_cfg=self.tools_cfg,
            selected_functions=eval_functions,
            functions_cfg=self.functions_cfg,
            settings_cfg=self.settings,
            trace=self.trace,
        )
        pre_health = evaluate_system_health(
            smoke_results=pre_smoke,
            selected_functions=eval_functions,
            mandatory_cfg=self.mandatory_cfg,
            functions_cfg=self.functions_cfg,
        )

        # Best-effort package caching of CURRENT version
        cached_file_path: Optional[str] = None
        pkg_version_to_cache = self.adapter.installed_version(pkg_name) or prev_installed_v
        if pkg_version_to_cache:
            cached_file_path = self.adapter.download(pkg_name, pkg_version_to_cache, dest_dir=self.cache_dir)
            if cached_file_path:
                actions_log.append(f"Cached current version package: {cached_file_path}")
            else:
                actions_log.append("Package download caching not available for current version")

        record_install(
            env_id=snapshot_env_id,
            tool=tool,
            version=prev_installed_v or "not-installed",
            method=self.adapter.name,
            package=pkg_name,
            pinned=False,
            cached_path=cached_file_path,
            db_path=self.db_path,
        )

        # 4. APPLY
        self.state = TransactionState.APPLY
        self.trace.add("APPLY", tool, "INFO", f"Executing: {' '.join(planned_cmd)}")

        pkgs_before: set[str] = set()
        if hasattr(self.adapter, "get_installed_packages"):
            try:
                pkgs_before = set(self.adapter.get_installed_packages())
            except Exception as e:
                logger.debug("Failed getting installed packages before apply: %s", e)

        apply_res = self.adapter.install(pkg_name, target_version)
        commands_run.append(apply_res.command)

        newly_installed_packages: list[str] = []
        if apply_res.ok:
            if hasattr(self.adapter, "get_installed_packages"):
                try:
                    pkgs_after = set(self.adapter.get_installed_packages())
                    if pkgs_after:
                        newly_installed_packages = sorted(list(pkgs_after - pkgs_before))
                except Exception as e:
                    logger.debug("Failed getting installed packages after apply: %s", e)
            if hasattr(self.adapter, "_pulled_packages") and pkg_name in self.adapter._pulled_packages:
                pulled = self.adapter._pulled_packages[pkg_name]
                newly_installed_packages = sorted(list(set(newly_installed_packages) | set(pulled)))

        if not apply_res.ok:
            self.trace.add("APPLY", tool, "FAIL", apply_res.output)
            record_action(
                action=action_name,
                tool=tool,
                outcome="FAILED",
                from_env=snapshot_env_id,
                details={"error": apply_res.output, "command": apply_res.command},
                db_path=self.db_path,
            )
            return TransactionResult(
                success=False,
                state=self.state,
                message=f"Installation failed: {apply_res.output}",
                actions=actions_log,
                commands_run=commands_run,
                snapshot_env_id=snapshot_env_id,
            )

        if hold:
            hold_res = self.adapter.hold(pkg_name)
            commands_run.append(hold_res.command)

        actions_log.append(f"Applied package install: {' '.join(planned_cmd)}")

        # 5. VERIFY
        self.state = TransactionState.VERIFY
        self.trace.add("VERIFY", tool, "INFO", "Re-detecting environment and running smoke tests")

        verified_ok = False
        new_disc = discover_all_tools(self.tools_cfg, self.settings, self.overrides)
        new_manifest = build_manifest(new_disc)
        new_fp = generate_fingerprint(new_manifest)

        if simulate_failure:
            self.trace.add("VERIFY", tool, "FAIL", "Simulated verification failure (--simulate-failure)")
            verified_ok = False
            post_smoke: dict[str, Any] = {}
        else:
            post_smoke = run_all_smoke_tests(
                discovery_results=new_disc,
                tools_cfg=self.tools_cfg,
                selected_functions=eval_functions,
                functions_cfg=self.functions_cfg,
                settings_cfg=self.settings,
                trace=self.trace,
            )
            post_health = evaluate_system_health(
                smoke_results=post_smoke,
                selected_functions=eval_functions,
                mandatory_cfg=self.mandatory_cfg,
                functions_cfg=self.functions_cfg,
            )

            # Check 1: did the changed tool fail L1-L3?
            tool_smoke = post_smoke.get(tool)
            tool_ok = tool_smoke is not None and tool_smoke.overall == "HEALTHY"

            # Check 2: did any function regress compared to pre-change health?
            # A function that was already BROKEN before for the same reason is not a regression.
            severity = {"WORKING": 0, "DEGRADED": 1, "BROKEN": 2}
            regressed = False
            for fn in eval_functions:
                pre_fn = pre_health.functions.get(fn)
                post_fn = post_health.functions.get(fn)
                if not post_fn:
                    continue
                if not pre_fn:
                    if post_fn.status == "BROKEN":
                        regressed = True
                        break
                    continue

                if severity.get(post_fn.status, 2) > severity.get(pre_fn.status, 2):
                    regressed = True
                    break

                pre_fails = {tf.tool for tf in pre_fn.failing_tools}
                post_fails = {tf.tool for tf in post_fn.failing_tools}
                if post_fails - pre_fails:
                    regressed = True
                    break

            verified_ok = tool_ok and (not regressed)

        # 6. COMMIT or ROLLBACK
        if verified_ok:
            self.state = TransactionState.COMMIT
            committed_id = record_environment(
                manifest=new_manifest,
                readable_id=new_fp.readable_id,
                label="good",
                db_path=self.db_path,
            )
            record_tests(committed_id, post_smoke, db_path=self.db_path)
            record_install(
                env_id=committed_id,
                tool=tool,
                version=target_version or "latest",
                method=self.adapter.name,
                package=pkg_name,
                pinned=hold,
                db_path=self.db_path,
            )
            record_action(
                action=action_name,
                tool=tool,
                outcome="SUCCESS",
                from_env=snapshot_env_id,
                to_env=committed_id,
                details={"fingerprint": new_fp.full_hash, "short_id": new_fp.short_id},
                db_path=self.db_path,
            )
            record_action(
                action="commit",
                tool=tool,
                outcome="SUCCESS",
                from_env=snapshot_env_id,
                to_env=committed_id,
                details={"action": action_name, "fingerprint": new_fp.full_hash, "short_id": new_fp.short_id},
                db_path=self.db_path,
            )
            actions_log.append(f"Verification passed. Committed environment #{committed_id} ({new_fp.short_id})")
            return TransactionResult(
                success=True,
                state=self.state,
                message=f"Transaction committed successfully ({new_fp.short_id}).",
                actions=actions_log,
                commands_run=commands_run,
                snapshot_env_id=snapshot_env_id,
                committed_env_id=committed_id,
                fingerprint=new_fp.full_hash,
            )

        # Verification failed -> ROLLBACK
        self.state = TransactionState.ROLLBACK
        actions_log.append("Verification failed! Initiating rollback to snapshot...")
        self.trace.add("ROLLBACK", tool, "INFO", f"Rolling back to snapshot #{snapshot_env_id}")

        rb_status, rb_cmds = self._restore_tool(
            tool=tool,
            pkg_name=pkg_name,
            prev_version=prev_installed_v,
            cached_path=cached_file_path,
            extra_packages=newly_installed_packages,
        )
        commands_run.extend(rb_cmds)

        # After restoring, re-detect and compare fingerprint with snapshot fingerprint
        post_rb_disc = discover_all_tools(self.tools_cfg, self.settings, self.overrides)
        post_rb_manifest = build_manifest(post_rb_disc)
        post_rb_fp = generate_fingerprint(post_rb_manifest)

        # Check if fresh install was completely removed
        tool_still_present = False
        if not prev_installed_v or prev_installed_v.lower() in ("not-installed", "none"):
            disc_entry = post_rb_disc.get(tool)
            if disc_entry and disc_entry.status == "FOUND":
                tool_still_present = True

        if (
            not tool_still_present
            and post_rb_fp.full_hash == snapshot_fp.full_hash
        ):
            final_rb_status = "RESTORED"
            msg = "Verification failed. System rolled back successfully: RESTORED."
        else:
            final_rb_status = "ROLLBACK_INCOMPLETE"
            if tool_still_present:
                msg = f"Verification failed. Rollback incomplete: package '{pkg_name}' could not be removed and is still present."
            else:
                msg = f"Verification failed. Rollback incomplete: environment fingerprint differs ({post_rb_fp.short_id} != {snapshot_fp.short_id})."

        # Record failed fingerprint in DB
        record_action(
            action="rollback",
            tool=tool,
            outcome=final_rb_status,
            from_env=snapshot_env_id,
            details={
                "action": action_name,
                "failed_fingerprint": proposed_fp.full_hash,
                "snapshot_fingerprint": snapshot_fp.full_hash,
                "post_rollback_fingerprint": post_rb_fp.full_hash,
                "rollback_status": final_rb_status,
            },
            db_path=self.db_path,
        )

        return TransactionResult(
            success=False,
            state=self.state,
            message=msg,
            actions=actions_log,
            commands_run=commands_run,
            rollback_status=final_rb_status,
            snapshot_env_id=snapshot_env_id,
            fingerprint=post_rb_fp.full_hash,
        )

    def _restore_tool(
        self,
        tool: str,
        pkg_name: str,
        prev_version: Optional[str],
        cached_path: Optional[str],
        extra_packages: Optional[Sequence[str]] = None,
    ) -> tuple[str, list[list[str]]]:
        """Restore an individual tool to its prior state."""
        cmds_run: list[list[str]] = []

        # If previously not installed: remove it along with all packages pulled in
        if not prev_version or prev_version.lower() in ("not-installed", "none"):
            to_remove = [pkg_name]
            if extra_packages:
                for ep in extra_packages:
                    if ep and ep not in to_remove:
                        to_remove.append(ep)

            # Check if adapter.remove accepts extra_packages
            import inspect
            sig = inspect.signature(self.adapter.remove)
            if "extra_packages" in sig.parameters:
                rem_res = self.adapter.remove(pkg_name, extra_packages=to_remove[1:])
                cmds_run.append(rem_res.command)
            else:
                rem_res = self.adapter.remove(pkg_name)
                cmds_run.append(rem_res.command)
                for ep in to_remove[1:]:
                    try:
                        ep_res = self.adapter.remove(ep)
                        cmds_run.append(ep_res.command)
                    except Exception as e:
                        logger.debug("Failed removing extra package %s: %s", ep, e)

            logger.info(
                "adapter.remove output for %s: %s (exit code %d)",
                ", ".join(to_remove),
                rem_res.output,
                rem_res.returncode,
            )
            self.trace.add(
                "ROLLBACK",
                tool,
                "INFO" if rem_res.ok else "FAIL",
                f"Remove {', '.join(to_remove)}: {rem_res.output} (exit code {rem_res.returncode})",
            )
            return ("REMOVED" if rem_res.ok else "REMOVE_FAILED", cmds_run)

        # Try cache first
        if cached_path and Path(cached_path).exists():
            inst_f_res = self.adapter.install_from_file(cached_path)
            cmds_run.append(inst_f_res.command)
            logger.info(
                "adapter.install_from_file output for %s: %s (exit code %d)",
                cached_path,
                inst_f_res.output,
                inst_f_res.returncode,
            )
            if inst_f_res.ok:
                return ("INSTALLED_FROM_CACHE", cmds_run)

        # Try repository package with old version
        repo_res = self.adapter.install(pkg_name, version=prev_version)
        cmds_run.append(repo_res.command)
        logger.info(
            "adapter.install output for %s=%s: %s (exit code %d)",
            pkg_name,
            prev_version,
            repo_res.output,
            repo_res.returncode,
        )
        if repo_res.ok:
            return ("INSTALLED_FROM_REPO", cmds_run)

        return ("UNAVAILABLE", cmds_run)

    def rollback_to_environment(
        self,
        target_env_id: Optional[int | str] = None,
        dry_run: bool = False,
        yes: bool = False,
    ) -> TransactionResult:
        """Rollback whole environment to a designated target or the last good environment."""
        if target_env_id is not None:
            target_env = get_environment(target_env_id, db_path=self.db_path)
        else:
            target_env = get_last_good(db_path=self.db_path)

        if not target_env:
            return TransactionResult(
                success=False,
                state=TransactionState.IDLE,
                message="No valid target environment found to rollback to.",
            )

        target_manifest = target_env["manifest"]
        target_fp = generate_fingerprint(target_manifest)

        current_discovery = discover_all_tools(self.tools_cfg, self.settings, self.overrides)
        current_manifest = build_manifest(current_discovery)
        snapshot_fp = generate_fingerprint(current_manifest)

        if snapshot_fp.full_hash == target_fp.full_hash:
            return TransactionResult(
                success=True,
                state=TransactionState.IDLE,
                message="Current environment already matches the target environment. Nothing to do.",
                fingerprint=snapshot_fp.full_hash,
            )

        # Find tool differences
        diff_tools: dict[str, tuple[Optional[str], Optional[str]]] = {}
        all_tool_names = set(current_manifest.get("tools", {}).keys()) | set(target_manifest.get("tools", {}).keys())

        for t in all_tool_names:
            curr_v = current_manifest.get("tools", {}).get(t)
            targ_v = target_manifest.get("tools", {}).get(t)
            if curr_v != targ_v:
                diff_tools[t] = (curr_v, targ_v)

        if not diff_tools:
            return TransactionResult(
                success=True,
                state=TransactionState.IDLE,
                message="No differences between current and target tool versions.",
            )

        planned_commands: list[list[str]] = []
        for t, (curr_v, targ_v) in diff_tools.items():
            pkg = resolve_tool_package_name(t, self.tools_cfg, self.adapter.name)
            if not pkg:
                continue
            if not targ_v or targ_v.lower() in ("not-installed", "none"):
                planned_commands.append(self.adapter.build_command("remove", pkg))
            else:
                planned_commands.append(self.adapter.build_command("install", pkg, targ_v))

        if dry_run:
            msg = f"[dry-run] Planned rollback to environment #{target_env['id']} ({target_fp.short_id}):\n"
            msg += "\n".join(" ".join(cmd) for cmd in planned_commands)
            return TransactionResult(
                success=True,
                state=TransactionState.PREFLIGHT,
                message=msg,
                commands_run=planned_commands,
                dry_run=True,
                fingerprint=target_fp.full_hash,
            )

        if not yes:
            lines = [f"Rollback to environment #{target_env['id']} ({target_fp.short_id}) will run:"]
            lines.extend("  " + " ".join(c) for c in planned_commands)
            if not self._prompt_confirmation("\n".join(lines)):
                record_action(
                    action="abort",
                    tool="all",
                    outcome="ABORTED",
                    details={"reason": "User refused confirmation for rollback", "target_env": target_env["id"]},
                    db_path=self.db_path,
                )
                return TransactionResult(
                    success=False,
                    state=TransactionState.IDLE,
                    message="Rollback aborted by user.",
                )

        commands_run: list[list[str]] = []
        for cmd in planned_commands:
            # Execute command
            res = self.adapter._run_safe(cmd) if hasattr(self.adapter, "_run_safe") else CommandResult(True, 0, "", cmd)
            commands_run.append(res.command)

        # After restoring, re-detect discovery and check fingerprint
        post_disc = discover_all_tools(self.tools_cfg, self.settings, self.overrides)
        post_manifest = build_manifest(post_disc)
        post_fp = generate_fingerprint(post_manifest)

        if post_fp.full_hash == target_fp.full_hash:
            final_status = "RESTORED"
            success = True
            msg = f"Rollback succeeded: RESTORED to #{target_env['id']} ({target_fp.short_id})."
        else:
            final_status = "ROLLBACK_INCOMPLETE"
            success = False
            msg = f"Rollback incomplete: fingerprint {post_fp.short_id} differs from target {target_fp.short_id}."

        record_action(
            action="rollback",
            tool="all",
            outcome=final_status,
            to_env=target_env["id"],
            details={"target_fingerprint": target_fp.full_hash, "result_fingerprint": post_fp.full_hash},
            db_path=self.db_path,
        )

        return TransactionResult(
            success=success,
            state=TransactionState.ROLLBACK,
            message=msg,
            commands_run=commands_run,
            rollback_status=final_status,
            fingerprint=post_fp.full_hash,
        )
