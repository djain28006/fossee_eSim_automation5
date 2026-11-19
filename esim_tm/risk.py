"""Risk engine: per-tool functional risk assessment and threshold categorization.

Note:
    Risk prioritises attention, it does NOT decide health.
    Health validation (L1-L4 verification) arrives in a later prompt.
"""

from dataclasses import asdict, dataclass
import logging
from typing import Any, Optional, Sequence

from esim_tm.config import load_matching_config, load_settings
from esim_tm.functions import load_function_definitions, resolve_selected_functions, usage
from esim_tm.matching import calculate_version_mismatch

logger = logging.getLogger(__name__)


@dataclass
class ToolRisk:
    """Risk evaluation for an individual tool against a reference environment."""

    tool: str
    risk: Optional[float]
    level: str  # LOW, MEDIUM, HIGH, NOT_APPLICABLE, NO_REFERENCE, BLOCKED
    contributing_functions: dict[str, float]
    blocked: bool
    affected_functions: list[str]

    def to_dict(self) -> dict[str, Any]:
        """Convert ToolRisk to dictionary representation."""
        return {
            "tool": self.tool,
            "risk": round(self.risk, 4) if self.risk is not None else None,
            "level": self.level,
            "contributing_functions": self.contributing_functions,
            "blocked": self.blocked,
            "affected_functions": self.affected_functions,
        }


def classify_risk_level(risk: Optional[float], settings_cfg: dict[str, Any]) -> str:
    """Classify risk score into LOW, MEDIUM, HIGH, or NOT_APPLICABLE.

    Thresholds from config/settings.toml:
    - low_max = 0.29
    - medium_max = 0.59
    - high_min = 0.60

    Args:
        risk: Numeric risk score or None.
        settings_cfg: Settings configuration dictionary.

    Returns:
        Risk level string.
    """
    if risk is None:
        return "NOT_APPLICABLE"

    thresholds = settings_cfg.get("risk_thresholds", {})
    low_max = float(thresholds.get("low_max", 0.29))
    medium_max = float(thresholds.get("medium_max", 0.59))

    if risk <= low_max:
        return "LOW"
    if risk <= medium_max:
        return "MEDIUM"
    return "HIGH"


def calculate_tool_risk(
    tool: str,
    current_version: Optional[str],
    reference_version: Optional[str],
    selected_functions: Sequence[str],
    functions_cfg: dict[str, dict[str, float]],
    settings_cfg: dict[str, Any],
    mismatch_cfg: Optional[dict[str, float]] = None,
    has_reference: Optional[bool] = None,
) -> ToolRisk:
    """Calculate the functional risk score for a single tool.

    Formula:
        risk(tool) = sum_f (usage(f) * weight(f, tool) * mismatch(tool)) / sum_f (usage(f) * weight(f, tool))

    Args:
        tool: Tool name.
        current_version: Version of tool in current environment.
        reference_version: Version of tool in closest verified environment.
        selected_functions: Active functions.
        functions_cfg: Functions configuration mapping function names to tool weights.
        settings_cfg: Operational settings including risk thresholds.
        mismatch_cfg: Mismatch penalty scores.
        has_reference: Whether a reference environment exists. If None, derived from reference_version.

    Returns:
        ToolRisk dataclass.
    """
    curr_v = str(current_version or "not-installed").strip()

    denominator = 0.0
    for fn in selected_functions:
        if fn in functions_cfg:
            w = float(functions_cfg[fn].get(tool, 0.0))
            u = usage(fn, selected_functions)
            denominator += u * w

    is_uninstalled = curr_v.lower() in ("not-installed", "none", "unknown", "")

    # Tool is blocked if it is not installed but has positive relevance to selected functions
    if is_uninstalled and denominator > 0.0:
        blocked = True
        affected_functions = [
            fn for fn in selected_functions
            if fn in functions_cfg and float(functions_cfg[fn].get(tool, 0.0)) > 0.0
        ]
    else:
        blocked = False
        affected_functions = []

    # Irrelevant tool
    if denominator <= 0.0:
        return ToolRisk(
            tool=tool,
            risk=None,
            level="NOT_APPLICABLE",
            contributing_functions={},
            blocked=blocked,
            affected_functions=affected_functions,
        )

    # Determine reference existence
    ref_exists = has_reference if has_reference is not None else (reference_version is not None)

    # If no reference environment exists
    if not ref_exists:
        if blocked:
            return ToolRisk(
                tool=tool,
                risk=None,
                level="BLOCKED",
                contributing_functions={},
                blocked=True,
                affected_functions=affected_functions,
            )
        return ToolRisk(
            tool=tool,
            risk=None,
            level="NO_REFERENCE",
            contributing_functions={},
            blocked=False,
            affected_functions=[],
        )

    # Reference exists: check if blocked
    ref_v = str(reference_version or "not-installed").strip()
    mismatch = calculate_version_mismatch(curr_v, ref_v, mismatch_cfg)

    if blocked:
        return ToolRisk(
            tool=tool,
            risk=round(mismatch, 4),
            level="BLOCKED",
            contributing_functions={},
            blocked=True,
            affected_functions=affected_functions,
        )

    # Compute risk and per-function contributions
    contributions: dict[str, float] = {}
    for fn in selected_functions:
        if fn in functions_cfg:
            w = float(functions_cfg[fn].get(tool, 0.0))
            u = usage(fn, selected_functions)
            if u * w > 0.0:
                fn_contrib = (u * w * mismatch) / denominator
                contributions[fn] = round(fn_contrib, 4)

    risk_score = round(mismatch, 4)
    level = classify_risk_level(risk_score, settings_cfg)

    return ToolRisk(
        tool=tool,
        risk=risk_score,
        level=level,
        contributing_functions=contributions,
        blocked=blocked,
        affected_functions=affected_functions,
    )


def assess_environment_risks(
    current_manifest: dict[str, Any],
    reference_manifest: Optional[dict[str, Any]],
    selected_functions: Optional[Sequence[str]] = None,
    functions_cfg: Optional[dict[str, Any]] = None,
    settings_cfg: Optional[dict[str, Any]] = None,
    matching_cfg: Optional[dict[str, Any]] = None,
) -> list[ToolRisk]:
    """Calculate risk for all known tools compared to reference environment.

    Args:
        current_manifest: Current environment manifest.
        reference_manifest: Closest verified environment manifest (or None).
        selected_functions: Active functions.
        functions_cfg: Functions definitions.
        settings_cfg: Operational settings.
        matching_cfg: Matching configuration.

    Returns:
        List of ToolRisk objects for each inspected tool.
    """
    functions_cfg = functions_cfg or load_function_definitions()
    settings_cfg = settings_cfg or load_settings()
    matching_cfg = matching_cfg or load_matching_config()

    selected = resolve_selected_functions(
        cli_flag=selected_functions,
        functions_cfg=functions_cfg,
    )

    current_tools = current_manifest.get("tools", {})
    reference_tools = reference_manifest.get("tools", {}) if reference_manifest else {}

    # Collect all tools to inspect
    all_tools = set(current_tools.keys()) | set(reference_tools.keys())
    for fn in selected:
        if fn in functions_cfg:
            all_tools.update(functions_cfg[fn].keys())

    has_ref = reference_manifest is not None
    mismatch_cfg = matching_cfg.get("mismatch", {})

    risks: list[ToolRisk] = []
    for tool_name in sorted(all_tools):
        curr_ver = current_tools.get(tool_name)
        ref_ver = reference_tools.get(tool_name)
        risk_result = calculate_tool_risk(
            tool=tool_name,
            current_version=curr_ver,
            reference_version=ref_ver,
            selected_functions=selected,
            functions_cfg=functions_cfg,
            settings_cfg=settings_cfg,
            mismatch_cfg=mismatch_cfg,
            has_reference=has_ref,
        )
        risks.append(risk_result)

    return risks
