"""Tests for function-level health assessment and verifiable criteria."""

import pytest

from esim_tm.health import evaluate_function_health, evaluate_system_health
from esim_tm.smoke.base import LevelResult, ToolSmokeResult


def make_smoke_result(tool: str, overall: str) -> ToolSmokeResult:
    """Helper to create dummy smoke results."""
    levels = [
        LevelResult("L1", "PASS" if overall == "HEALTHY" else "FAIL", "reason"),
        LevelResult("L2", "PASS" if overall == "HEALTHY" else "FAIL", "reason"),
        LevelResult("L3", "PASS" if overall == "HEALTHY" else "FAIL", "reason"),
        LevelResult("L4", "SKIPPED", "eSim integration mechanism not verified"),
    ]
    return ToolSmokeResult(tool=tool, levels=levels, overall=overall)


def test_function_health_statuses() -> None:
    """Verify WORKING, DEGRADED, and BROKEN classifications."""
    # Mandatory: ngspice, python. Optional weighted: kicad
    mandatory = ["ngspice", "python"]
    weighted = {"ngspice": 0.5, "python": 0.3, "kicad": 0.2}

    # Case 1: All tools healthy -> WORKING
    smoke_all_good = {
        "ngspice": make_smoke_result("ngspice", "HEALTHY"),
        "python": make_smoke_result("python", "HEALTHY"),
        "kicad": make_smoke_result("kicad", "HEALTHY"),
    }
    h1 = evaluate_function_health("analog_sim", mandatory, weighted, smoke_all_good)
    assert h1.status == "WORKING"
    assert len(h1.failing_tools) == 0

    # Case 2: Optional tool (kicad) unhealthy -> DEGRADED
    smoke_kicad_bad = {
        "ngspice": make_smoke_result("ngspice", "HEALTHY"),
        "python": make_smoke_result("python", "HEALTHY"),
        "kicad": make_smoke_result("kicad", "UNHEALTHY"),
    }
    h2 = evaluate_function_health("analog_sim", mandatory, weighted, smoke_kicad_bad)
    assert h2.status == "DEGRADED"
    assert len(h2.failing_tools) == 1
    assert h2.failing_tools[0].tool == "kicad"
    assert h2.failing_tools[0].is_mandatory is False

    # Case 3: Mandatory tool (ngspice) missing/unhealthy -> BROKEN
    smoke_ngspice_bad = {
        "ngspice": make_smoke_result("ngspice", "NOT_INSTALLED"),
        "python": make_smoke_result("python", "HEALTHY"),
        "kicad": make_smoke_result("kicad", "HEALTHY"),
    }
    h3 = evaluate_function_health("analog_sim", mandatory, weighted, smoke_ngspice_bad)
    assert h3.status == "BROKEN"
    assert any(f.tool == "ngspice" and f.is_mandatory for f in h3.failing_tools)


def test_broken_overrides_low_risk() -> None:
    """Verify that a hard failure on a mandatory tool always means BROKEN regardless of low risk."""
    smoke_results = {
        "ngspice": make_smoke_result("ngspice", "NOT_INSTALLED"),
        "python": make_smoke_result("python", "HEALTHY"),
    }
    mandatory_cfg = {"analog_simulation": ["ngspice", "python"]}
    functions_cfg = {"analog_simulation": {"ngspice": 0.5, "python": 0.5}}

    system_health = evaluate_system_health(
        smoke_results=smoke_results,
        selected_functions=["analog_simulation"],
        mandatory_cfg=mandatory_cfg,
        functions_cfg=functions_cfg,
    )

    assert system_health.functions["analog_simulation"].status == "BROKEN"
    assert system_health.summary_status == "BROKEN"
    # Verifiable must be False because mandatory tool failed
    assert system_health.verifiable is False


def test_verifiable_flag_requires_all_selected_mandatory_healthy() -> None:
    """Verify verifiable is True only if every mandatory tool for selected functions passed."""
    smoke_results = {
        "ngspice": make_smoke_result("ngspice", "HEALTHY"),
        "python": make_smoke_result("python", "HEALTHY"),
        "kicad": make_smoke_result("kicad", "NOT_INSTALLED"),
    }
    # analog_simulation only requires ngspice and python
    mandatory_cfg = {
        "analog_simulation": ["ngspice", "python"],
        "pcb_design": ["kicad"],
    }
    functions_cfg = {
        "analog_simulation": {"ngspice": 0.5, "python": 0.5},
        "pcb_design": {"kicad": 1.0},
    }

    # For analog_simulation only: ngspice & python are HEALTHY -> verifiable is True
    res_analog = evaluate_system_health(
        smoke_results=smoke_results,
        selected_functions=["analog_simulation"],
        mandatory_cfg=mandatory_cfg,
        functions_cfg=functions_cfg,
    )
    assert res_analog.verifiable is True

    # When pcb_design is added: kicad is NOT_INSTALLED -> verifiable is False
    res_both = evaluate_system_health(
        smoke_results=smoke_results,
        selected_functions=["analog_simulation", "pcb_design"],
        mandatory_cfg=mandatory_cfg,
        functions_cfg=functions_cfg,
    )
    assert res_both.verifiable is False


def test_not_tested_is_neither_failing_nor_healthy() -> None:
    """Verify NOT_TESTED tools are treated as neither failing nor healthy."""
    mandatory = ["ngspice", "python"]
    weighted = {"ngspice": 0.5, "python": 0.5, "ghdl": 0.0}

    smoke_results = {
        "ngspice": make_smoke_result("ngspice", "HEALTHY"),
        "python": make_smoke_result("python", "HEALTHY"),
        "ghdl": make_smoke_result("ghdl", "NOT_TESTED"),
    }

    h = evaluate_function_health("analog_sim", mandatory, weighted, smoke_results)
    assert h.status == "WORKING"
    assert len(h.failing_tools) == 0


def test_relevance_zero_tool_cannot_be_mandatory() -> None:
    """Verify a tool with 0 weight in a function cannot be considered mandatory."""
    # Suppose config erroneously listed ghdl as mandatory for pcb_design where weight is 0.0
    mandatory = ["kicad", "ghdl"]
    weighted = {"kicad": 1.0, "ghdl": 0.0}

    smoke_results = {
        "kicad": make_smoke_result("kicad", "HEALTHY"),
        "ghdl": make_smoke_result("ghdl", "NOT_INSTALLED"),
    }

    h = evaluate_function_health("pcb_design", mandatory, weighted, smoke_results)
    # ghdl cannot be mandatory because its weight is 0.0, and since it is weight 0, it is not relevant
    assert h.status == "WORKING"
    assert "ghdl" not in h.mandatory_tools
