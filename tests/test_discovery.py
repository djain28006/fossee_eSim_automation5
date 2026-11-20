"""Tests for external tool discovery chain."""

import os
from pathlib import Path
import re
import pytest

from esim_tm.config import load_tools
from esim_tm.discovery import (
    DiscoveryResult,
    discover_tool,
    validate_candidate,
)


def test_version_regex_sample_outputs() -> None:
    """Verify version regexes correctly parse sample outputs for ngspice and ghdl."""
    tools = load_tools()

    # ngspice sample
    ngspice_regex = tools["ngspice"]["version_regex"]
    sample_ngspice = "ngspice-36 : Circuit level simulation program"
    match_ngspice = re.search(ngspice_regex, sample_ngspice)
    assert match_ngspice is not None
    assert match_ngspice.group(1) == "36"

    # ghdl sample
    ghdl_regex = tools["ghdl"]["version_regex"]
    sample_ghdl = "GHDL 3.0.0 (Ubuntu 3.0.0+dfsg-1) [Dunoon edition]"
    match_ghdl = re.search(ghdl_regex, sample_ghdl)
    assert match_ghdl is not None
    assert match_ghdl.group(1) == "3.0.0"

    # kicad sample
    kicad_regex = tools["kicad"]["version_regex"]
    sample_kicad = "kicad-cli 8.0.4"
    match_kicad = re.search(kicad_regex, sample_kicad)
    assert match_kicad is not None
    assert match_kicad.group(1) == "8.0.4"

    # verilator sample
    verilator_regex = tools["verilator"]["version_regex"]
    sample_verilator = "Verilator 5.020 2024-01-01"
    match_verilator = re.search(verilator_regex, sample_verilator)
    assert match_verilator is not None
    assert match_verilator.group(1) == "5.020"


def test_discovery_fake_tool_returns_not_installed_without_raising() -> None:
    """Verify discovery returns NOT_INSTALLED without raising for an unknown fake tool."""
    fake_tool_cfg = {
        "version_cmd": ["completely_nonexistent_tool_12345", "--version"],
        "version_regex": r"(\d+(?:\.\d+)*)",
        "required": False,
        "apt_package": "nonexistent-pkg",
        "choco_package": "nonexistent-pkg",
        "brew_package": "nonexistent-pkg",
        "default_paths_linux": ["/tmp/nonexistent_tool"],
        "default_paths_windows": ["C:\\nonexistent\\tool.exe"],
        "default_paths_mac": ["/tmp/nonexistent_tool"],
    }

    settings = {
        "version_cmd_timeout_seconds": 1,
        "fingerprint_granularity": "minor",
        "discovery_search_dirs": [],
    }

    result = discover_tool("fake_tool", fake_tool_cfg, settings=settings)

    assert isinstance(result, DiscoveryResult)
    assert result.tool == "fake_tool"
    assert result.status == "NOT_INSTALLED"
    assert result.path is None
    assert result.raw_version is None
    assert result.normalised_version is None
    assert result.source is None
    assert len(result.trace) > 0


def test_validate_candidate_missing_file() -> None:
    """Verify validate_candidate handles missing file without raising."""
    is_valid, raw, norm, reason = validate_candidate(
        candidate_path="/nonexistent/path/tool",
        version_cmd=["tool", "--version"],
        version_regex=r"(\d+)",
        timeout=1,
    )
    assert is_valid is False
    assert raw is None
    assert norm is None
    assert "File not found" in reason


def test_validate_candidate_with_mock_script(tmp_path: Path) -> None:
    """Verify candidate validation with a real script."""
    script = tmp_path / "mock_tool.py"
    script.write_text('import sys\nsys.stdout.write("MockTool 2.1.0\\n")\n', encoding="utf-8")

    import sys
    is_valid, raw, norm, reason = validate_candidate(
        candidate_path=sys.executable,
        version_cmd=[sys.executable, str(script)],
        version_regex=r"MockTool\s+(\d+(?:\.\d+)*)",
        timeout=5,
        granularity="minor",
    )

    assert is_valid is True
    assert raw == "2.1.0"
    assert norm == "2.1"


def test_discovery_found_broken_when_executable_fails_regex(tmp_path: Path) -> None:
    """Verify discovery marks tool FOUND_BROKEN if a candidate exists but output does not match regex."""
    import sys
    # Use python interpreter as tool binary, but with a script that outputs garbage
    bad_script = tmp_path / "bad_tool.py"
    bad_script.write_text('import sys\nsys.stdout.write("Unexpected Output Nothing Matching\\n")\n', encoding="utf-8")

    tool_cfg = {
        "version_cmd": [sys.executable, str(bad_script)],
        "version_regex": r"ExpectedVersionPattern-(\d+)",
        "default_paths_windows": [sys.executable],
        "default_paths_linux": [sys.executable],
        "default_paths_mac": [sys.executable],
    }

    settings = {
        "version_cmd_timeout_seconds": 2,
        "fingerprint_granularity": "minor",
        "discovery_search_dirs": [],
    }

    result = discover_tool("broken_tool", tool_cfg, settings=settings)
    assert result.status == "FOUND_BROKEN"
    assert result.path == sys.executable
    assert result.normalised_version is None


def test_search_winreg_safe_execution() -> None:
    """Verify _search_winreg executes without error on any platform."""
    from esim_tm.discovery import _search_winreg

    # Even on non-Windows or Windows with no such keys, it must return a list safely
    results = _search_winreg("nonexistent_tool_xyz", "nonexistent_bin_xyz")
    assert isinstance(results, list)


def test_discovery_stage_registry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify that stage 5 (Windows registry) successfully resolves a tool."""
    import sys
    from esim_tm.discovery import discover_tool

    # Create a mock valid executable script
    mock_bin = tmp_path / "mock_reg_tool.py"
    mock_bin.write_text('import sys\nsys.stdout.write("RegTool 4.2.1\\n")\n', encoding="utf-8")

    # Force platform to win32 for the discovery logic
    monkeypatch.setattr(sys, "platform", "win32")

    # Mock _search_winreg to return sys.executable
    monkeypatch.setattr(
        "esim_tm.discovery._search_winreg",
        lambda tool_name, bin_name: [sys.executable],
    )

    tool_cfg = {
        "version_cmd": ["reg_tool_bin_not_in_path", str(mock_bin)],
        "version_regex": r"RegTool\s+(\d+(?:\.\d+)*)",
        "default_paths_windows": [],
        "default_paths_linux": [],
        "default_paths_mac": [],
    }
    settings = {
        "version_cmd_timeout_seconds": 2,
        "fingerprint_granularity": "minor",
        "discovery_search_dirs": [],
    }

    # which should fail since mock_reg_tool is not in PATH
    result = discover_tool("reg_tool", tool_cfg, settings=settings)
    assert result.status == "FOUND"
    assert result.source == "registry"
    assert result.raw_version == "4.2.1"
    assert result.normalised_version == "4.2"
    assert any(t.step == "registry" and t.outcome == "MATCH" for t in result.trace)
