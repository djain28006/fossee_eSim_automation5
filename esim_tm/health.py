"""Per-function health evaluation and verification eligibility."""

from dataclasses import asdict, dataclass
import logging
from typing import Any, Optional, Sequence

from esim_tm.config import load_functions, load_mandatory_config
from esim_tm.smoke.base import ToolSmokeResult

logger = logging.getLogger(__name__)

L4_HEALTH_NOTE = "L4 Integration is SKIPPED (not verified)"


@dataclass
class ToolFailure:
    """Details of a tool failure within a specific function."""

    tool: str
    overall: str  # NOT_INSTALLED, UNHEALTHY
    failed_level: Optional[str]  # L1, L2, L3
    reason: str
    is_mandatory: bool

    def to_dict(self) -> dict[str, Any]:
        """Convert failure details to dictionary."""
        return {
            "tool": self.tool,
            "overall": self.overall,
            "failed_level": self.failed_level,
            "reason": self.reason,
            "is_mandatory": self.is_mandatory,
        }


@dataclass
class FunctionHealth:
    """Operational health status of a specific eSim workflow function."""

    function: str
    status: str  # WORKING, DEGRADED, BROKEN
    mandatory_tools: list[str]
    failing_tools: list[ToolFailure]
    l4_note: str = L4_HEALTH_NOTE

    def to_dict(self) -> dict[str, Any]:
        """Convert FunctionHealth to dictionary."""
        return {
            "function": self.function,
            "status": self.status,
            "mandatory_tools": self.mandatory_tools,
            "failing_tools": [f.to_dict() for f in self.failing_tools],
            "l4_note": self.l4_note,
        }


@dataclass
class SystemHealthResult:
    """Overall system health evaluation across all selected functions."""

    functions: dict[str, FunctionHealth]
    verifiable: bool
    summary_status: str  # WORKING, DEGRADED, BROKEN

    def to_dict(self) -> dict[str, Any]:
        """Convert SystemHealthResult to dictionary."""
        return {
            "functions": {k: v.to_dict() for k, v in self.functions.items()},
            "verifiable": self.verifiable,
            "summary_status": self.summary_status,
        }


def evaluate_function_health(
    function: str,
    mandatory_tools: list[str],
    weighted_tools: dict[str, float],
    smoke_results: dict[str, ToolSmokeResult],
) -> FunctionHealth:
    """Evaluate health status for an individual eSim workflow function.

    Classification:
    - BROKEN: any mandatory tool is NOT_INSTALLED or UNHEALTHY
    - DEGRADED: mandatory tools are healthy, but a non-mandatory tool with
                weight > 0 is NOT_INSTALLED or UNHEALTHY
    - WORKING: all tools with weight > 0 (and mandatory tools) are HEALTHY
               (NOT_TESTED tools are treated as neither failing nor healthy)

    Note:
    - Relevance-0 tools can never be mandatory.
    - NOT_TESTED is treated as neither failing nor healthy.

    Args:
        function: Function name.
        mandatory_tools: Mandatory tools list for this function.
        weighted_tools: Dictionary of tool weights for this function.
        smoke_results: Multi-level smoke test results per tool.

    Returns:
        FunctionHealth dataclass.
    """
    # Relevance-0 tools can never be mandatory
    effective_mandatory = [t for t in mandatory_tools if float(weighted_tools.get(t, 0.0)) > 0.0]
    relevant_tools = {t for t, w in weighted_tools.items() if float(w) > 0.0}

    failing_tools: list[ToolFailure] = []
    has_mandatory_fail = False

    for tool in sorted(relevant_tools):
        smoke_res = smoke_results.get(tool)
        overall = smoke_res.overall if smoke_res else "NOT_INSTALLED"

        # Treat NOT_TESTED as neither failing nor healthy
        if overall in ("UNHEALTHY", "NOT_INSTALLED"):
            is_mand = tool in effective_mandatory
            if is_mand:
                has_mandatory_fail = True

            failed_lvl = None
            reason = "Tool not tested or not found"
            if smoke_res:
                for lvl in smoke_res.levels:
                    if lvl.status == "FAIL":
                        failed_lvl = lvl.level
                        reason = lvl.reason
                        break
                if not failed_lvl and smoke_res.levels:
                    failed_lvl = smoke_res.levels[0].level
                    reason = smoke_res.levels[0].reason

            failing_tools.append(
                ToolFailure(
                    tool=tool,
                    overall=overall,
                    failed_level=failed_lvl,
                    reason=reason,
                    is_mandatory=is_mand,
                )
            )

    if has_mandatory_fail:
        status = "BROKEN"
    elif failing_tools:
        status = "DEGRADED"
    else:
        status = "WORKING"

    return FunctionHealth(
        function=function,
        status=status,
        mandatory_tools=effective_mandatory,
        failing_tools=failing_tools,
        l4_note=L4_HEALTH_NOTE,
    )


def evaluate_system_health(
    smoke_results: dict[str, ToolSmokeResult],
    selected_functions: Sequence[str],
    mandatory_cfg: Optional[dict[str, list[str]]] = None,
    functions_cfg: Optional[dict[str, dict[str, float]]] = None,
) -> SystemHealthResult:
    """Evaluate health across all selected workflow functions.

    Verifiable rule:
    'verifiable' = True only if every mandatory tool for the selected functions
    passed L1-L3 (HEALTHY).

    Args:
        smoke_results: Smoke test results for all inspected tools.
        selected_functions: Active functions.
        mandatory_cfg: Mandatory tools mapping from mandatory.toml.
        functions_cfg: Functions definitions from functions.toml.

    Returns:
        SystemHealthResult dataclass.
    """
    mandatory_cfg = mandatory_cfg or load_mandatory_config()
    functions_cfg = functions_cfg or load_functions()

    function_health_map: dict[str, FunctionHealth] = {}
    any_broken = False
    any_degraded = False

    all_mandatory_tools: set[str] = set()

    for fn_name in selected_functions:
        raw_mand = mandatory_cfg.get(fn_name, [])
        w_tools = functions_cfg.get(fn_name, {})
        # Relevance-0 tools can never be mandatory
        mand_tools = [t for t in raw_mand if float(w_tools.get(t, 0.0)) > 0.0]
        all_mandatory_tools.update(mand_tools)

        fn_health = evaluate_function_health(
            function=fn_name,
            mandatory_tools=mand_tools,
            weighted_tools=w_tools,
            smoke_results=smoke_results,
        )
        function_health_map[fn_name] = fn_health

        if fn_health.status == "BROKEN":
            any_broken = True
        elif fn_health.status == "DEGRADED":
            any_degraded = True

    # Verifiable check: every mandatory tool for selected functions passed L1-L3
    if not all_mandatory_tools:
        verifiable = True
    else:
        verifiable = all(
            smoke_results.get(t) is not None and smoke_results[t].overall == "HEALTHY"
            for t in all_mandatory_tools
        )

    if any_broken:
        summary_status = "BROKEN"
    elif any_degraded:
        summary_status = "DEGRADED"
    else:
        summary_status = "WORKING"

    return SystemHealthResult(
        functions=function_health_map,
        verifiable=verifiable,
        summary_status=summary_status,
    )
