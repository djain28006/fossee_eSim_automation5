"""Weighted nearest-match and diff calculation for environment manifests."""

from dataclasses import asdict, dataclass
import logging
from typing import Any, Optional, Sequence

from esim_tm.config import load_matching_config, load_settings
from esim_tm.fingerprint import generate_fingerprint
from esim_tm.functions import load_function_definitions, relevance, resolve_selected_functions
from esim_tm.versions import normalise

logger = logging.getLogger(__name__)

DEFAULT_UNKNOWN_THRESHOLD = 0.6
HEALTH_CHECK_NOTE = (
    "Exact fingerprint match is historical evidence only. Local health checks are still required."
)


@dataclass
class DiffItem:
    """Detailed diff for a single environment or tool attribute."""

    field: str
    current: Any
    known_good: Any
    mismatch: float
    weight: float
    ignored: bool
    category: str = "tool"  # "environment" or "tool"

    def to_dict(self) -> dict[str, Any]:
        """Convert diff item to dictionary."""
        return {
            "field": self.field,
            "current": self.current,
            "known_good": self.known_good,
            "mismatch": self.mismatch,
            "weight": self.weight,
            "ignored": self.ignored,
        }


@dataclass
class MatchResult:
    """Result of matching an environment manifest against the verified registry."""

    status: str  # EXACT, CLOSE, UNKNOWN
    distance: float
    entry: Optional[dict[str, Any]]
    diff: list[DiffItem]
    note: str = HEALTH_CHECK_NOTE

    def to_dict(self) -> dict[str, Any]:
        """Convert MatchResult to dictionary representation."""
        return {
            "status": self.status,
            "distance": round(self.distance, 4),
            "entry": self.entry,
            "diff": [d.to_dict() for d in self.diff],
            "note": self.note,
        }


def calculate_version_mismatch(
    v1: Optional[str],
    v2: Optional[str],
    mismatch_cfg: Optional[dict[str, float]] = None,
) -> float:
    """Calculate mismatch score between two version strings.

    Rules:
    - Equal -> same (0.0)
    - Same major, different minor -> minor_diff (0.5)
    - Different major -> major_diff (1.0)
    - One side 'not-installed', other has it -> missing (1.0)
    - Both 'not-installed' -> same (0.0)
    - Unparseable and unequal -> major_diff (1.0)

    Args:
        v1: First version string.
        v2: Second version string.
        mismatch_cfg: Optional penalty scores from matching.toml.

    Returns:
        Mismatch score (float between 0.0 and 1.0).
    """
    cfg = mismatch_cfg or {"same": 0.0, "minor_diff": 0.5, "major_diff": 1.0, "missing": 1.0}

    s1 = str(v1 or "").strip()
    s2 = str(v2 or "").strip()

    missing_sentinels = {"not-installed", "none", "unknown", ""}
    is_missing1 = s1.lower() in missing_sentinels
    is_missing2 = s2.lower() in missing_sentinels

    if is_missing1 and is_missing2:
        return float(cfg.get("same", 0.0))

    if is_missing1 != is_missing2:
        return float(cfg.get("missing", 1.0))

    if s1 == s2:
        return float(cfg.get("same", 0.0))

    try:
        norm_major1 = normalise(s1, granularity="major")
        norm_major2 = normalise(s2, granularity="major")
        norm_minor1 = normalise(s1, granularity="minor")
        norm_minor2 = normalise(s2, granularity="minor")

        if norm_minor1 and norm_minor2 and norm_minor1 == norm_minor2:
            return float(cfg.get("same", 0.0))

        if norm_major1 and norm_major2 and norm_major1 == norm_major2:
            return float(cfg.get("minor_diff", 0.5))

        return float(cfg.get("major_diff", 1.0))
    except Exception as exc:
        logger.debug("Failed to compare version pair (%r, %r): %s", v1, v2, exc)
        return float(cfg.get("major_diff", 1.0))


def calculate_diff_and_distance(
    current: dict[str, Any],
    candidate: dict[str, Any],
    selected_functions: Sequence[str],
    matching_cfg: Optional[dict[str, Any]] = None,
    functions_cfg: Optional[dict[str, Any]] = None,
) -> tuple[float, list[DiffItem]]:
    """Compute weighted distance and diff items between two environment manifests.

    Args:
        current: Current environment manifest.
        candidate: Candidate verified environment manifest.
        selected_functions: Sequence of active functions.
        matching_cfg: Field weights and mismatch penalties.
        functions_cfg: Function definitions and tool weights.

    Returns:
        Tuple of (total_distance, sorted_diff_items).
    """
    matching_cfg = matching_cfg or load_matching_config()
    functions_cfg = functions_cfg or load_function_definitions()

    field_weights = matching_cfg.get("field_weights", {})
    mismatch_cfg = matching_cfg.get("mismatch", {})

    diff_items: list[DiffItem] = []
    total_distance = 0.0

    # 1. OS Field
    os_weight = float(field_weights.get("os", 0.20))
    c_os = current.get("os", "")
    cand_os = candidate.get("os", "")
    if c_os != cand_os:
        os_mismatch = 1.0
    else:
        c_ver = current.get("os_version", "")
        cand_ver = candidate.get("os_version", "")
        if c_ver == cand_ver:
            os_mismatch = 0.0
        else:
            os_mismatch = calculate_version_mismatch(c_ver, cand_ver, mismatch_cfg)

    diff_items.append(
        DiffItem(
            field="os",
            current=f"{c_os} {current.get('os_version', '')}".strip(),
            known_good=f"{cand_os} {candidate.get('os_version', '')}".strip(),
            mismatch=os_mismatch,
            weight=os_weight,
            ignored=False,
            category="environment",
        )
    )
    total_distance += os_weight * os_mismatch

    # 2. Architecture Field
    arch_weight = float(field_weights.get("arch", 0.15))
    c_arch = current.get("arch", "")
    cand_arch = candidate.get("arch", "")
    arch_mismatch = 0.0 if c_arch == cand_arch else 1.0
    diff_items.append(
        DiffItem(
            field="arch",
            current=c_arch,
            known_good=cand_arch,
            mismatch=arch_mismatch,
            weight=arch_weight,
            ignored=False,
            category="environment",
        )
    )
    total_distance += arch_weight * arch_mismatch

    # 3. Python Runtime Field
    py_weight = float(field_weights.get("python", 0.10))
    c_py = current.get("python", "")
    cand_py = candidate.get("python", "")
    py_mismatch = calculate_version_mismatch(c_py, cand_py, mismatch_cfg)
    py_diff_item = DiffItem(
        field="python",
        current=c_py,
        known_good=cand_py,
        mismatch=py_mismatch,
        weight=py_weight,
        ignored=False,
        category="environment",
    )
    diff_items.append(py_diff_item)
    total_distance += py_weight * py_mismatch

    # 4. eSim Version Field
    esim_weight = float(field_weights.get("esim", 0.15))
    c_esim = current.get("esim", "")
    cand_esim = candidate.get("esim", "")
    esim_mismatch = calculate_version_mismatch(c_esim, cand_esim, mismatch_cfg)
    diff_items.append(
        DiffItem(
            field="esim",
            current=c_esim,
            known_good=cand_esim,
            mismatch=esim_mismatch,
            weight=esim_weight,
            ignored=False,
            category="environment",
        )
    )
    total_distance += esim_weight * esim_mismatch

    # 5. Tools (Function-Aware Weighted Share)
    tools_share = float(field_weights.get("tools", 0.40))
    current_tools = current.get("tools", {})
    candidate_tools = candidate.get("tools", {})

    all_tool_names = set(current_tools.keys()) | set(candidate_tools.keys())
    for fn in selected_functions:
        if fn in functions_cfg:
            all_tool_names.update(functions_cfg[fn].keys())

    # Calculate relevance per tool
    tool_relevances = {
        tool: relevance(tool, selected_functions, functions_cfg) for tool in all_tool_names
    }
    total_relevance = sum(r for r in tool_relevances.values() if r > 0.0)

    for tool_name in sorted(all_tool_names):
        rel = tool_relevances.get(tool_name, 0.0)
        curr_ver = current_tools.get(tool_name, "not-installed")
        cand_ver = candidate_tools.get(tool_name, "not-installed")
        t_mismatch = calculate_version_mismatch(curr_ver, cand_ver, mismatch_cfg)

        if total_relevance > 0.0 and rel > 0.0:
            tool_norm_weight = rel / total_relevance
            effective_weight = round(tools_share * tool_norm_weight, 6)
            ignored = False
            total_distance += effective_weight * t_mismatch
        else:
            effective_weight = 0.0
            ignored = True

        # Avoid duplicate python row: merge tool-share weight into existing python DiffItem
        if tool_name == "python":
            py_diff_item.weight = round(py_diff_item.weight + effective_weight, 6)
            continue

        diff_items.append(
            DiffItem(
                field=tool_name,
                current=curr_ver,
                known_good=cand_ver,
                mismatch=t_mismatch,
                weight=effective_weight,
                ignored=ignored,
                category="tool",
            )
        )

    # Sort diff items by weight * mismatch descending; unweighted/ignored items at the bottom
    diff_items.sort(
        key=lambda d: (
            -1.0 if d.ignored else round(d.weight * d.mismatch, 6),
            d.mismatch,
            d.field,
        ),
        reverse=True,
    )

    return min(round(total_distance, 6), 1.0), diff_items


def match_environment(
    current_manifest: dict[str, Any],
    registry: list[dict[str, Any]],
    selected_functions: Optional[Sequence[str]] = None,
    matching_cfg: Optional[dict[str, Any]] = None,
    settings_cfg: Optional[dict[str, Any]] = None,
    functions_cfg: Optional[dict[str, Any]] = None,
) -> MatchResult:
    """Perform nearest-neighbor matching against verified registry environments.

    Evaluation logic:
    1. Check for exact fingerprint match -> status='EXACT', distance=0.0, diff=[]
    2. Registry empty or closest distance > unknown_threshold -> status='UNKNOWN'
    3. Otherwise closest entry -> status='CLOSE'

    Deterministic tie-breaking: sorts candidates by (distance, short_id).

    Args:
        current_manifest: Environment manifest to match.
        registry: List of verified environment entries.
        selected_functions: Active functions to weigh tool impact.
        matching_cfg: Field weights and mismatch penalties.
        settings_cfg: Operational settings.
        functions_cfg: Functions definitions.

    Returns:
        MatchResult dataclass.
    """
    settings_cfg = settings_cfg or load_settings()
    matching_cfg = matching_cfg or load_matching_config()
    functions_cfg = functions_cfg or load_function_definitions()

    selected = resolve_selected_functions(
        cli_flag=selected_functions,
        functions_cfg=functions_cfg,
    )

    current_fp = generate_fingerprint(current_manifest)

    # 1. Exact match check
    for entry in registry:
        if entry.get("fingerprint", "").lower() == current_fp.full_hash.lower():
            logger.info("Found EXACT fingerprint match: %s", current_fp.short_id)
            return MatchResult(
                status="EXACT",
                distance=0.0,
                entry=entry,
                diff=[],
                note=HEALTH_CHECK_NOTE,
            )

    # If registry is completely empty
    if not registry:
        logger.info("Registry is empty; cannot find nearest match")
        return MatchResult(
            status="UNKNOWN",
            distance=1.0,
            entry=None,
            diff=[],
            note="Registry is empty. No verified environments yet.",
        )

    # 2. Evaluate distance for all candidate entries
    candidates: list[tuple[float, str, dict[str, Any], list[DiffItem]]] = []
    for entry in registry:
        cand_manifest = entry.get("manifest", {})
        short_id = entry.get("short_id", "")
        dist, diff_items = calculate_diff_and_distance(
            current=current_manifest,
            candidate=cand_manifest,
            selected_functions=selected,
            matching_cfg=matching_cfg,
            functions_cfg=functions_cfg,
        )
        candidates.append((dist, short_id, entry, diff_items))

    # Deterministic tie-breaking: sort by (distance, short_id)
    candidates.sort(key=lambda c: (c[0], c[1]))
    closest_dist, _, closest_entry, closest_diff = candidates[0]

    unknown_threshold = float(settings_cfg.get("unknown_threshold", DEFAULT_UNKNOWN_THRESHOLD))

    if closest_dist > unknown_threshold:
        status = "UNKNOWN"
    elif closest_dist == 0.0:
        # Distance is 0.0, but check if ignored tools differ
        has_ignored_diffs = any(d.ignored and d.mismatch > 0.0 for d in closest_diff)
        if has_ignored_diffs:
            status = "EXACT for selected functions (ignored differences only)"
        else:
            status = "EXACT"
    else:
        status = "CLOSE"

    logger.info("Matched environment: status=%s, distance=%.4f", status, closest_dist)
    return MatchResult(
        status=status,
        distance=round(closest_dist, 4),
        entry=closest_entry,
        diff=closest_diff,
        note=HEALTH_CHECK_NOTE,
    )
