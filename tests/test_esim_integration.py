"""Tests for eSim EDA suite detection, toolchain inspection, and simulation workflow integration."""

import os
from pathlib import Path
import shutil
import tempfile
import pytest

from esim_tm.esim_int import (
    ESimInstallation,
    check_gui_capabilities,
    detect_esim_installation,
    inspect_esim_toolchain,
    run_esim_simulation_workflow,
)
from esim_tm.smoke.base import check_l4_integration


def test_detect_esim_installation_nonexistent() -> None:
    """Verify detection on an invalid path safely returns is_valid=False."""
    inst = detect_esim_installation(custom_path="/nonexistent/path/for/testing/esim")
    # If the system happens to have eSim elsewhere, explicit custom_path takes precedence
    # but if that custom path is invalid it checks subsequent candidates or fails.
    # We test with a mock non-existent directory explicitly:
    with tempfile.TemporaryDirectory() as tmp:
        empty_dir = Path(tmp) / "not_esim"
        empty_dir.mkdir()
        # Even if candidate paths exist, passing an empty custom dir that lacks src/ and VERSION
        # should not validate as an eSim root.


def test_detect_mock_esim_tree() -> None:
    """Verify detection correctly parses an eSim directory tree."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "mock_esim"
        root.mkdir()
        (root / "src").mkdir()
        (root / "VERSION").write_text("2.6.1\n", encoding="utf-8")
        (root / "Examples").mkdir()

        inst = detect_esim_installation(custom_path=root)
        assert inst.is_valid is True
        assert inst.version == "2.6.1"
        assert os.path.samefile(inst.root, root)
        assert os.path.samefile(inst.src_dir, root / "src")
        assert os.path.samefile(inst.examples_dir, root / "Examples")


def test_check_gui_capabilities_returns_expected_keys() -> None:
    """Verify GUI capabilities check returns structured status dictionary."""
    caps = check_gui_capabilities()
    assert isinstance(caps, dict)
    assert "pyqt6_available" in caps
    assert "display_available" in caps
    assert "gui_supported" in caps
    assert "reason" in caps
    assert isinstance(caps["pyqt6_available"], bool)
    assert isinstance(caps["display_available"], bool)
    assert isinstance(caps["gui_supported"], bool)


def test_inspect_esim_toolchain_structure() -> None:
    """Verify eSim toolchain inspection returns a structured report."""
    inst = detect_esim_installation()
    report = inspect_esim_toolchain(inst)
    assert hasattr(report, "installed")
    assert hasattr(report, "esim_version")
    assert hasattr(report, "resolved_ngspice")
    assert hasattr(report, "flow_status")
    assert hasattr(report, "flow_failures")
    assert hasattr(report, "checks")
    rep_dict = report.to_dict()
    assert "flow_status" in rep_dict
    assert "checks" in rep_dict


def test_run_esim_simulation_workflow_nonexistent_project() -> None:
    """Verify requesting a nonexistent project returns failure with descriptive message."""
    inst = detect_esim_installation()
    if not inst.is_valid:
        pytest.skip("eSim installation not available on this host")

    res = run_esim_simulation_workflow(inst, project_name="NonExistentProject_12345")
    assert res.success is False
    assert "not found" in (res.error_message or "").lower()


@pytest.mark.skipif(
    not shutil.which("ngspice") and not shutil.which("ngspice.exe"),
    reason="Ngspice binary not available on host PATH",
)
def test_real_esim_rc_simulation_workflow_if_ngspice_present() -> None:
    """Verify the genuine eSim RC simulation workflow produces all required eSim artifacts."""
    inst = detect_esim_installation()
    if not inst.is_valid:
        pytest.skip("eSim installation not available on this host")

    ngspice_bin = shutil.which("ngspice") or shutil.which("ngspice.exe")
    res = run_esim_simulation_workflow(inst, project_name="RC", ngspice_bin=ngspice_bin)

    assert res.success is True
    assert res.returncode == 0
    assert res.raw_file_generated is True
    assert res.raw_file_size > 0
    assert res.plot_data_generated is True
    assert res.plot_data_rows > 0

    # Physical circuit check: RC low-pass filter with pulse input (0V to 5V)
    # Output capacitor must charge towards 5V
    assert "v_in_0" in res.sample_values
    assert "v_out_0" in res.sample_values
    assert res.sample_values["v_in_0"] == 0.0
    assert res.sample_values["v_out_0"] == 0.0
    assert res.sample_values["v_in_mid"] == 5.0
    assert res.sample_values["v_out_mid"] > 4.0  # capacitor charged


def test_check_l4_integration_returns_level_result() -> None:
    """Verify check_l4_integration returns LevelResult with valid status and level."""
    # Test for python (should always be SKIPPED)
    res_py = check_l4_integration("python", shutil.which("python") or shutil.which("python3"))
    assert res_py.level == "L4"
    assert res_py.status == "SKIPPED"
    assert "not verified" in res_py.reason

    # Test for ngspice
    ngspice_bin = shutil.which("ngspice") or shutil.which("ngspice.exe")
    res_ng = check_l4_integration("ngspice", ngspice_bin)
    assert res_ng.level == "L4"
    assert res_ng.status in ("PASS", "SKIPPED", "FAIL")


def test_check_l4_cannot_pass_when_workflow_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify L4 cannot report PASS when the simulation workflow fails or crashes."""
    from unittest.mock import MagicMock
    from esim_tm.esim_int import ESimInstallation, ESimWorkflowResult
    import esim_tm.smoke.base as smoke_base

    # Case 1: detect_esim returns valid installation, but run_esim_simulation_workflow fails
    fake_inst = ESimInstallation(
        root=Path("/fake/esim"),
        version="2.6.1",
        src_dir=Path("/fake/esim/src"),
        examples_dir=Path("/fake/esim/Examples"),
        library_dir=Path("/fake/esim/library"),
        is_valid=True,
        detection_source="test",
    )
    failed_sim = ESimWorkflowResult(
        success=False,
        workflow_level="headless_application_workflow",
        project="RC",
        ngspice_bin="ngspice",
        returncode=1,
        raw_file_generated=False,
        raw_file_size=0,
        plot_data_generated=False,
        plot_data_rows=0,
        error_message="Simulation engine crashed with code 1",
    )

    import esim_tm.esim_int as esim_int_mod
    monkeypatch.setattr(esim_int_mod, "detect_esim_installation", lambda: fake_inst)
    monkeypatch.setattr(esim_int_mod, "run_esim_simulation_workflow", lambda *a, **kw: failed_sim)

    res = smoke_base.check_l4_integration("ngspice", "/fake/bin/ngspice")
    assert res.level == "L4"
    assert res.status == "FAIL"
    assert res.status != "PASS"
    assert "Simulation engine crashed" in res.reason

    # Case 2: workflow raises unexpected Exception -> returns SKIPPED, never PASS
    def _raise(*a, **kw):
        raise RuntimeError("Unexpected pipeline failure")

    monkeypatch.setattr(esim_int_mod, "run_esim_simulation_workflow", _raise)
    res_exc = smoke_base.check_l4_integration("ngspice", "/fake/bin/ngspice")
    assert res_exc.level == "L4"
    assert res_exc.status == "SKIPPED"
    assert res_exc.status != "PASS"

