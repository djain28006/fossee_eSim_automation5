"""Tests for L1-L4 smoke testing levels and parallel runner."""

from pathlib import Path
import shutil
import subprocess
from unittest.mock import MagicMock
import pytest

from esim_tm.discovery import DiscoveryResult
from esim_tm.smoke.base import run_tool_smoke_test
from esim_tm.smoke.ngspice import parse_ngspice_output, run_ngspice_l3
from esim_tm.smoke.runner import run_all_smoke_tests
from esim_tm.trace import Trace


def test_levels_stop_at_first_fail() -> None:
    """Verify tool execution halts at the first failing level and subsequent levels are SKIPPED."""
    # L1 failure (not installed)
    disc_missing = DiscoveryResult(
        tool="kicad",
        status="NOT_INSTALLED",
        path=None,
        raw_version=None,
        normalised_version=None,
        source=None,
        trace=[],
    )
    res_l1_fail = run_tool_smoke_test("kicad", disc_missing, is_relevant=True)
    assert res_l1_fail.overall == "NOT_INSTALLED"
    assert len(res_l1_fail.levels) == 4
    assert res_l1_fail.levels[0].level == "L1"
    assert res_l1_fail.levels[0].status == "FAIL"
    assert res_l1_fail.levels[1].status == "SKIPPED"
    assert "not run: L1 failed" in res_l1_fail.levels[1].reason
    assert res_l1_fail.levels[2].status == "SKIPPED"
    assert res_l1_fail.levels[3].status == "SKIPPED"

    # L2 failure (found but no normalised version)
    disc_l2_fail = DiscoveryResult(
        tool="kicad",
        status="FOUND",
        path="/bin/kicad-cli",
        raw_version=None,
        normalised_version=None,
        source="which",
        trace=[],
    )
    res_l2_fail = run_tool_smoke_test("kicad", disc_l2_fail, is_relevant=True)
    assert res_l2_fail.overall == "UNHEALTHY"
    assert res_l2_fail.levels[0].status == "PASS"
    assert res_l2_fail.levels[1].status == "FAIL"
    assert res_l2_fail.levels[2].status == "SKIPPED"
    assert "not run: L2 failed" in res_l2_fail.levels[2].reason
    assert res_l2_fail.levels[3].status == "SKIPPED"


def test_l4_is_always_skipped_and_never_pass() -> None:
    """Verify L4 is always SKIPPED and never counted as PASS."""
    disc_healthy = DiscoveryResult(
        tool="python",
        status="FOUND",
        path=shutil.which("python") or shutil.which("python3"),
        raw_version="3.10.0",
        normalised_version="3.10",
        source="which",
        trace=[],
    )
    if not disc_healthy.path:
        pytest.skip("Python executable not found")

    res = run_tool_smoke_test("python", disc_healthy, is_relevant=True)
    assert res.overall == "HEALTHY"  # L1-L3 PASS
    l4 = next(lvl for lvl in res.levels if lvl.level == "L4")
    assert l4.status == "SKIPPED"
    assert "not verified" in l4.reason
    assert l4.status != "PASS"


def test_irrelevant_tools_get_l1_only_with_not_relevant_reason() -> None:
    """Verify tools with 0 relevance get L1 only and L2-L4 marked SKIPPED."""
    disc = DiscoveryResult(
        tool="ghdl",
        status="FOUND",
        path="/usr/bin/ghdl",
        raw_version="3.0",
        normalised_version="3.0",
        source="which",
        trace=[],
    )
    res = run_tool_smoke_test("ghdl", disc, is_relevant=False)
    assert res.overall == "NOT_TESTED"
    assert res.levels[0].level == "L1"
    assert res.levels[0].status == "PASS"

    for lvl in res.levels[1:]:
        assert lvl.status == "SKIPPED"
        assert "not relevant to selected functions" in lvl.reason


def test_ngspice_l3_output_parsing() -> None:
    """Verify ngspice output parser handles within tolerance and outside tolerance values."""
    # Valid 5.0V output
    sample_pass = """
    Circuit: * voltage divider test
    Doing analysis at TEMP = 27.000000 and TNOM = 27.000000
    v(out) = 5.000000e+00
    ngspice-36 done
    """
    is_valid, val, msg = parse_ngspice_output(sample_pass)
    assert is_valid is True
    assert val == 5.0
    assert "within 1%" in msg

    # Bad value outside 1%
    sample_fail = """
    v(out) = 6.250000e+00
    """
    is_valid_bad, val_bad, msg_bad = parse_ngspice_output(sample_fail)
    assert is_valid_bad is False
    assert val_bad == 6.25
    assert "outside 1% tolerance" in msg_bad

    # Unparseable output
    sample_error = "Error: no such device found"
    is_valid_err, _, msg_err = parse_ngspice_output(sample_error)
    assert is_valid_err is False
    assert "Failed to parse" in msg_err


def test_subprocess_timeout_becomes_fail_without_raising(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Verify subprocess timeout converts into FAIL result without raising an unhandled exception."""
    dummy_exe = tmp_path / "dummy_ngspice.exe"
    dummy_exe.write_text("", encoding="utf-8")

    def mock_timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd=["ngspice"], timeout=5)

    monkeypatch.setattr("subprocess.run", mock_timeout)

    status, reason, detail = run_ngspice_l3(str(dummy_exe), timeout=5.0)
    assert status == "FAIL"
    assert "timed out after 5" in reason


@pytest.mark.skipif(not shutil.which("ngspice"), reason="ngspice not installed on system")
def test_real_ngspice_execution_if_present() -> None:
    """Real smoke test execution if ngspice is available on host."""
    bin_path = shutil.which("ngspice")
    status, reason, _ = run_ngspice_l3(bin_path, timeout=10.0)
    assert status == "PASS"


def test_parallel_runner_returns_deterministic_order() -> None:
    """Verify parallel runner returns results strictly matching tools_cfg order."""
    tools_cfg = {
        "python": {},
        "ngspice": {},
        "kicad": {},
        "ghdl": {},
        "verilator": {},
    }
    discovery_results = {
        t: DiscoveryResult(
            tool=t,
            status="NOT_INSTALLED",
            path=None,
            raw_version=None,
            normalised_version=None,
            source=None,
            trace=[],
        )
        for t in tools_cfg
    }
    functions_cfg = {
        "analog_simulation": {"ngspice": 0.5, "python": 0.5},
    }
    settings_cfg = {
        "smoke_parallel_workers": 4,
        "smoke_test_timeout_seconds": 2,
    }
    trace = Trace()

    results = run_all_smoke_tests(
        discovery_results=discovery_results,
        tools_cfg=tools_cfg,
        selected_functions=["analog_simulation"],
        functions_cfg=functions_cfg,
        settings_cfg=settings_cfg,
        trace=trace,
    )

    # Order must strictly match tools_cfg keys
    assert list(results.keys()) == list(tools_cfg.keys())
    assert len(trace) > 0


def test_l3_missing_binary_paths() -> None:
    """Verify L3 testers return clean FAIL without raising when binary path does not exist."""
    from esim_tm.smoke.generic import test_ghdl_l3, test_kicad_l3, test_python_l3, test_verilator_l3

    for tester in (test_ghdl_l3, test_kicad_l3, test_python_l3, test_verilator_l3):
        status, reason, _ = tester("/nonexistent/bin/path", timeout=1.0)
        assert status == "FAIL"
        assert "not found" in reason


def test_real_python_l3_execution() -> None:
    """Verify real Python L3 functional check imports core libraries."""
    import sys
    from esim_tm.smoke.generic import test_python_l3

    status, reason, _ = test_python_l3(sys.executable, timeout=5.0)
    assert status == "PASS"
    assert "imported successfully" in reason


@pytest.mark.skipif(not shutil.which("ghdl"), reason="ghdl not installed on system")
def test_real_ghdl_l3_simulation_if_present() -> None:
    """Verify real GHDL L3 test completes analysis and simulation if ghdl binary is present."""
    from esim_tm.smoke.generic import test_ghdl_l3

    bin_path = shutil.which("ghdl")
    status, reason, _ = test_ghdl_l3(bin_path, timeout=10.0)
    assert status == "PASS"

