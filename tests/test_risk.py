"""Tests for risk calculation, threshold categorization, and blocking behavior."""

import pytest

from esim_tm.config import load_functions, load_settings
from esim_tm.risk import assess_environment_risks, calculate_tool_risk


def test_worked_example_pcb_design_and_analog_simulation() -> None:
    """Verify worked example from the docs:

    User selects pcb_design + analog_simulation.
    KiCad weights: pcb_design = 0.9, analog_simulation = 0.3.
    KiCad mismatch = 0.5 (e.g. 8.0 vs 8.1).
    Formula:
        risk = (0.9 * 0.5 + 0.3 * 0.5) / (0.9 + 0.3) = 0.60 / 1.2 = 0.50.
    Level: MEDIUM (since 0.29 < 0.50 <= 0.59).
    """
    functions_cfg = load_functions()
    settings_cfg = load_settings()
    selected_functions = ["pcb_design", "analog_simulation"]

    # Current KiCad: 8.0, Reference KiCad: 8.1 (same major, different minor -> mismatch 0.5)
    risk_result = calculate_tool_risk(
        tool="kicad",
        current_version="8.0",
        reference_version="8.1",
        selected_functions=selected_functions,
        functions_cfg=functions_cfg,
        settings_cfg=settings_cfg,
    )

    assert risk_result.tool == "kicad"
    assert risk_result.risk == 0.50
    assert risk_result.level == "MEDIUM"
    assert risk_result.blocked is False
    assert risk_result.affected_functions == []

    # Check contributing functions breakdown
    # pcb_design contribution: (0.9 * 0.5) / 1.2 = 0.375
    # analog_simulation contribution: (0.3 * 0.5) / 1.2 = 0.125
    assert risk_result.contributing_functions["pcb_design"] == 0.375
    assert risk_result.contributing_functions["analog_simulation"] == 0.125
    assert sum(risk_result.contributing_functions.values()) == pytest.approx(0.50)


def test_tool_irrelevant_gives_not_applicable() -> None:
    """Verify tool irrelevant to selected functions receives NOT_APPLICABLE."""
    functions_cfg = load_functions()
    settings_cfg = load_settings()

    # ghdl has weight 0 in pcb_design
    risk_ghdl = calculate_tool_risk(
        tool="ghdl",
        current_version="3.0",
        reference_version="2.0",
        selected_functions=["pcb_design"],
        functions_cfg=functions_cfg,
        settings_cfg=settings_cfg,
    )

    assert risk_ghdl.tool == "ghdl"
    assert risk_ghdl.risk is None
    assert risk_ghdl.level == "NOT_APPLICABLE"
    assert risk_ghdl.blocked is False
    assert risk_ghdl.contributing_functions == {}


def test_missing_tool_sets_blocked_and_affected_functions() -> None:
    """Verify missing required tool gets mismatch 1.0, blocked=True, and lists affected functions."""
    functions_cfg = load_functions()
    settings_cfg = load_settings()
    selected_functions = ["pcb_design", "analog_simulation"]

    # KiCad is missing / not-installed
    risk_kicad = calculate_tool_risk(
        tool="kicad",
        current_version="not-installed",
        reference_version="8.0",
        selected_functions=selected_functions,
        functions_cfg=functions_cfg,
        settings_cfg=settings_cfg,
    )

    assert risk_kicad.risk == 1.0
    assert risk_kicad.level == "BLOCKED"
    assert risk_kicad.blocked is True
    assert set(risk_kicad.affected_functions) == {"pcb_design", "analog_simulation"}


def test_no_reference_environment_gives_no_reference_or_blocked() -> None:
    """Verify that when reference_manifest is None, relevant installed tools get NO_REFERENCE,

    blocked tools get BLOCKED, and irrelevant tools get NOT_APPLICABLE.
    """
    functions_cfg = load_functions()
    settings_cfg = load_settings()
    selected_functions = ["pcb_design"]

    # Manifest with python installed, kicad missing, verilator irrelevant
    manifest = {
        "tools": {
            "python": "3.10",
            "kicad": "not-installed",
            "verilator": "not-installed",
        }
    }

    risks = assess_environment_risks(
        current_manifest=manifest,
        reference_manifest=None,
        selected_functions=selected_functions,
        functions_cfg=functions_cfg,
        settings_cfg=settings_cfg,
    )
    risk_map = {r.tool: r for r in risks}

    # Python is relevant to pcb_design (weight 0.1), installed -> NO_REFERENCE and risk is None
    assert risk_map["python"].level == "NO_REFERENCE"
    assert risk_map["python"].risk is None
    assert risk_map["python"].blocked is False

    # KiCad is relevant to pcb_design (weight 0.9), not installed -> BLOCKED and risk is None
    assert risk_map["kicad"].level == "BLOCKED"
    assert risk_map["kicad"].risk is None
    assert risk_map["kicad"].blocked is True

    # Verilator is irrelevant to pcb_design (weight 0.0) -> NOT_APPLICABLE
    assert risk_map["verilator"].level == "NOT_APPLICABLE"
    assert risk_map["verilator"].risk is None
    assert risk_map["verilator"].blocked is False


def test_assess_environment_risks_full() -> None:
    """Verify full environment risk assessment across all tools."""
    current_manifest = {
        "tools": {
            "ngspice": "36",
            "kicad": "8.0",
            "ghdl": "not-installed",
            "verilator": "not-installed",
            "python": "3.10",
        }
    }

    reference_manifest = {
        "tools": {
            "ngspice": "36",
            "kicad": "8.0",
            "ghdl": "3.0",
            "verilator": "5.0",
            "python": "3.10",
        }
    }

    risks = assess_environment_risks(
        current_manifest=current_manifest,
        reference_manifest=reference_manifest,
        selected_functions=["analog_simulation"],
    )

    risk_map = {r.tool: r for r in risks}
    assert "ngspice" in risk_map
    assert "kicad" in risk_map
    assert "python" in risk_map

    # ngspice, kicad, python versions match exactly -> risk 0.0, LOW
    assert risk_map["ngspice"].risk == 0.0
    assert risk_map["ngspice"].level == "LOW"

    # ghdl has weight 0.0 in analog_simulation -> NOT_APPLICABLE
    assert risk_map["ghdl"].level == "NOT_APPLICABLE"
