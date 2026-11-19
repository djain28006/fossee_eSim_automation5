"""Tests for configuration loading, user overrides, and validation."""

from pathlib import Path
import pytest

from esim_tm.config import (
    load_functions,
    load_settings,
    load_tools,
    validate_functions,
)


def test_load_default_configs() -> None:
    """Verify default configuration files load successfully."""
    tools = load_tools()
    assert "ngspice" in tools
    assert "kicad" in tools
    assert "ghdl" in tools
    assert "verilator" in tools
    assert "python" in tools

    settings = load_settings()
    assert settings.get("fingerprint_granularity") == "minor"
    assert settings.get("version_cmd_timeout_seconds") == 5
    assert isinstance(settings.get("discovery_search_dirs"), list)

    risk = settings.get("risk_thresholds", {})
    assert risk.get("low_max") == 0.29
    assert risk.get("medium_max") == 0.59
    assert risk.get("high_min") == 0.60

    functions = load_functions(tools_config=tools)
    assert "analog_simulation" in functions
    assert "digital_simulation" in functions
    assert "schematic_capture" in functions
    assert "pcb_design" in functions


def test_functions_validation_catches_invalid_weights() -> None:
    """Verify validation fails when weights for a function do not sum to 1.0."""
    tools = {"ngspice": {}, "kicad": {}, "python": {}}
    bad_functions = {
        "analog_simulation": {
            "ngspice": 0.5,
            "kicad": 0.3,
            "python": 0.4,  # Sum = 1.2
        }
    }
    with pytest.raises(ValueError, match="do not sum to 1.0"):
        validate_functions(bad_functions, tools)


def test_functions_validation_catches_missing_tool() -> None:
    """Verify validation fails when a function references a tool not in tools.toml."""
    tools = {"ngspice": {}, "python": {}}  # kicad missing
    bad_functions = {
        "analog_simulation": {
            "ngspice": 0.5,
            "kicad": 0.3,
            "python": 0.2,
        }
    }
    with pytest.raises(ValueError, match="not defined in tools.toml"):
        validate_functions(bad_functions, tools)


def test_user_override_merge(tmp_path: Path) -> None:
    """Verify user override file esim-tm.toml merges into tools configuration."""
    override_file = tmp_path / "esim-tm.toml"
    override_file.write_text(
        """
[tools.ngspice]
path = "/opt/custom/bin/ngspice"
required = false
""",
        encoding="utf-8",
    )

    tools = load_tools(override_path=override_file)
    assert tools["ngspice"]["path"] == "/opt/custom/bin/ngspice"
    assert tools["ngspice"]["required"] is False
    # Other tools remain unaffected
    assert tools["python"]["required"] is True
