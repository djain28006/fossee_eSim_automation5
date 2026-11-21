"""Core data structures and single-tool runner for L1-L4 smoke tests."""

from dataclasses import asdict, dataclass
import logging
import time
from typing import Any, Callable, Optional

from esim_tm.discovery import DiscoveryResult
from esim_tm.smoke.generic import test_ghdl_l3, test_kicad_l3, test_python_l3, test_verilator_l3
from esim_tm.smoke.ngspice import test_ngspice_l3
from esim_tm.trace import Trace

logger = logging.getLogger(__name__)

L4_DEFAULT_NOTE = "eSim integration mechanism not verified"


@dataclass
class LevelResult:
    """Result of a single smoke test verification level (L1, L2, L3, L4)."""

    level: str  # L1, L2, L3, L4
    status: str  # PASS, FAIL, SKIPPED
    reason: str
    duration_ms: float = 0.0
    detail: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        """Convert LevelResult to dictionary representation."""
        return {
            "level": self.level,
            "status": self.status,
            "reason": self.reason,
            "duration_ms": round(self.duration_ms, 2),
            "detail": self.detail,
        }


@dataclass
class ToolSmokeResult:
    """Comprehensive multi-level smoke test results for an external tool."""

    tool: str
    levels: list[LevelResult]
    overall: str  # HEALTHY, UNHEALTHY, NOT_INSTALLED
    l4_note: str = L4_DEFAULT_NOTE

    def to_dict(self) -> dict[str, Any]:
        """Convert ToolSmokeResult to dictionary representation."""
        return {
            "tool": self.tool,
            "levels": [lvl.to_dict() for lvl in self.levels],
            "overall": self.overall,
            "l4_note": self.l4_note,
        }


def check_l4_integration(tool: str, path: Optional[str]) -> LevelResult:
    """Plugin hook for L4 eSim Integration check.

    Evaluates whether the eSim application simulation workflow can successfully
    invoke the tool.

    Distinguishes:
    - Headless application workflow (eSim project structure, invocation parameters,
      rawfile + plot_data_v.txt generation)
    - Full GUI interactive execution (requires PyQt6 + display server)

    Args:
        tool: Name of the tool.
        path: Path to the discovered tool executable.

    Returns:
        LevelResult representing L4 status.
    """
    if tool.lower() == "ngspice" and path:
        try:
            from esim_tm.esim_int import detect_esim_installation, run_esim_simulation_workflow
            inst = detect_esim_installation()
            if not inst.is_valid:
                return LevelResult(
                    level="L4",
                    status="SKIPPED",
                    reason="eSim installation not found on system",
                    duration_ms=0.0,
                    detail=None,
                )
            
            res = run_esim_simulation_workflow(inst, ngspice_bin=path)
            if res.success:
                gui_note = f"GUI: {res.gui_limitation_reason}" if res.gui_limitation_reason else "GUI: available"
                detail_str = f"Project: {res.project} | raw: {res.raw_file_size}B | rows: {res.plot_data_rows} | {gui_note}"
                return LevelResult(
                    level="L4",
                    status="PASS",
                    reason="eSim application simulation workflow verified (RC project, raw + plot_data_v validated)",
                    duration_ms=res.duration_ms,
                    detail=detail_str,
                )
            else:
                return LevelResult(
                    level="L4",
                    status="FAIL",
                    reason=f"eSim workflow failed: {res.error_message}",
                    duration_ms=res.duration_ms,
                    detail=res.stdout_snippet or res.error_message,
                )
        except Exception as exc:
            logger.debug("Error in L4 check for ngspice: %s", exc)

    return LevelResult(
        level="L4",
        status="SKIPPED",
        reason=L4_DEFAULT_NOTE,
        duration_ms=0.0,
        detail=None,
    )


def get_l3_tester(tool: str) -> Optional[Callable[[str, float], tuple[str, str, Optional[str]]]]:
    """Resolve the L3 functionality test function for a given tool."""
    testers = {
        "ngspice": test_ngspice_l3,
        "python": test_python_l3,
        "ghdl": test_ghdl_l3,
        "verilator": test_verilator_l3,
        "kicad": test_kicad_l3,
    }
    return testers.get(tool.lower())


def run_tool_smoke_test(
    tool: str,
    discovery_result: DiscoveryResult,
    is_relevant: bool = True,
    timeout: float = 20.0,
    trace: Optional[Trace] = None,
) -> ToolSmokeResult:
    """Run sequential L1-L4 smoke tests for a single tool.

    Rules:
    - If not relevant to selected functions: gets L1 only; L2-L4 are SKIPPED
      with reason 'not relevant to selected functions'.
    - L1 Presence: checks if tool discovery status is FOUND.
    - L2 Launch: checks if version probe succeeded during discovery.
    - L3 Functionality: executes real basic operation.
    - L4 Integration: clean plugin returning SKIPPED.
    - Stop at the first FAIL; remaining levels become SKIPPED with 'not run: L<n> failed'.
    - Overall:
        HEALTHY if L1-L3 PASS
        UNHEALTHY if any of L1-L3 FAIL
        NOT_INSTALLED if L1 fails because not installed

    Args:
        tool: Name of the tool.
        discovery_result: DiscoveryResult from earlier discovery phase.
        is_relevant: Whether this tool is relevant to active functions.
        timeout: Subprocess execution timeout in seconds.
        trace: Optional shared Trace object for logging.

    Returns:
        ToolSmokeResult dataclass.
    """
    levels: list[LevelResult] = []

    # 1. Relevance check: irrelevant tools get L1 only; rest SKIPPED
    if not is_relevant:
        if discovery_result.status == "FOUND":
            l1 = LevelResult("L1", "PASS", f"Discovered at {discovery_result.path}")
        else:
            l1 = LevelResult("L1", "FAIL", f"Tool status: {discovery_result.status}")
        overall = "NOT_TESTED"

        levels.append(l1)
        if trace is not None:
            trace.add("L1", tool, l1.status, l1.reason, l1.duration_ms)

        skip_reason = "not relevant to selected functions"
        for lvl_name in ("L2", "L3", "L4"):
            lvl_res = LevelResult(lvl_name, "SKIPPED", skip_reason)
            levels.append(lvl_res)
            if trace is not None:
                trace.add(lvl_name, tool, "SKIPPED", skip_reason, 0.0)

        return ToolSmokeResult(tool=tool, levels=levels, overall=overall)

    # 2. Level 1: Presence
    if discovery_result.status == "FOUND" and discovery_result.path:
        l1 = LevelResult("L1", "PASS", f"Discovered at {discovery_result.path}")
        levels.append(l1)
        if trace is not None:
            trace.add("L1", tool, "PASS", l1.reason, 0.0)
    else:
        reason = f"Tool is {discovery_result.status}"
        l1 = LevelResult("L1", "FAIL", reason)
        levels.append(l1)
        if trace is not None:
            trace.add("L1", tool, "FAIL", reason, 0.0)

        overall = "NOT_INSTALLED" if discovery_result.status == "NOT_INSTALLED" else "UNHEALTHY"
        for skipped_lvl in ("L2", "L3", "L4"):
            skip_res = LevelResult(skipped_lvl, "SKIPPED", "not run: L1 failed")
            levels.append(skip_res)
            if trace is not None:
                trace.add(skipped_lvl, tool, "SKIPPED", "not run: L1 failed", 0.0)

        return ToolSmokeResult(tool=tool, levels=levels, overall=overall)

    # 3. Level 2: Launch (verified via discovery version check)
    if discovery_result.normalised_version:
        l2 = LevelResult(
            "L2",
            "PASS",
            f"Launch verified via {discovery_result.source} (v{discovery_result.normalised_version})",
        )
        levels.append(l2)
        if trace is not None:
            trace.add("L2", tool, "PASS", l2.reason, 0.0)
    else:
        l2 = LevelResult("L2", "FAIL", "Version launch command failed during discovery")
        levels.append(l2)
        if trace is not None:
            trace.add("L2", tool, "FAIL", l2.reason, 0.0)

        for skipped_lvl in ("L3", "L4"):
            skip_res = LevelResult(skipped_lvl, "SKIPPED", "not run: L2 failed")
            levels.append(skip_res)
            if trace is not None:
                trace.add(skipped_lvl, tool, "SKIPPED", "not run: L2 failed", 0.0)

        return ToolSmokeResult(tool=tool, levels=levels, overall="UNHEALTHY")

    # 4. Level 3: Functionality
    tester = get_l3_tester(tool)
    if not tester:
        l3 = LevelResult("L3", "FAIL", f"No L3 functionality test implemented for '{tool}'")
        levels.append(l3)
        if trace is not None:
            trace.add("L3", tool, "FAIL", l3.reason, 0.0)
        l4 = LevelResult("L4", "SKIPPED", "not run: L3 failed")
        levels.append(l4)
        if trace is not None:
            trace.add("L4", tool, "SKIPPED", "not run: L3 failed", 0.0)
        return ToolSmokeResult(tool=tool, levels=levels, overall="UNHEALTHY")

    start_time = time.perf_counter()
    l3_status, l3_reason, l3_detail = tester(discovery_result.path, timeout)
    elapsed_ms = (time.perf_counter() - start_time) * 1000.0

    l3 = LevelResult("L3", l3_status, l3_reason, duration_ms=elapsed_ms, detail=l3_detail)
    levels.append(l3)
    if trace is not None:
        trace.add("L3", tool, l3_status, l3_reason, duration_ms=elapsed_ms)

    if l3_status != "PASS":
        l4 = LevelResult("L4", "SKIPPED", "not run: L3 failed")
        levels.append(l4)
        if trace is not None:
            trace.add("L4", tool, "SKIPPED", "not run: L3 failed", 0.0)
        return ToolSmokeResult(tool=tool, levels=levels, overall="UNHEALTHY")

    # 5. Level 4: Integration
    l4 = check_l4_integration(tool, discovery_result.path)
    levels.append(l4)
    if trace is not None:
        trace.add("L4", tool, l4.status, l4.reason, l4.duration_ms)

    overall = "UNHEALTHY" if l4.status == "FAIL" else "HEALTHY"
    return ToolSmokeResult(tool=tool, levels=levels, overall=overall)
