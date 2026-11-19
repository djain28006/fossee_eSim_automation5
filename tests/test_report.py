"""Tests for diagnostic report generation and doctor CLI integration."""

from io import StringIO
import json
from pathlib import Path
import pytest

from esim_tm.cli import main
from esim_tm.discovery import DiscoveryResult
from esim_tm.fingerprint import generate_fingerprint
from esim_tm.health import SystemHealthResult, evaluate_system_health
from esim_tm.matching import DiffItem, MatchResult
from esim_tm.registry import load_registry
from esim_tm.report import HISTORICAL_NOTE, build_report_data, render_json, render_text
from esim_tm.risk import ToolRisk
from esim_tm.smoke.base import LevelResult, ToolSmokeResult


def test_report_contains_resolved_by_and_historical_note() -> None:
    """Verify generated report includes 'Resolved by' source and the historical evidence note."""
    manifest = {
        "schema_version": 1,
        "os": "ubuntu",
        "os_version": "22.04",
        "arch": "x86_64",
        "python": "3.10",
        "esim": "2.4",
        "tools": {"ngspice": "36"},
    }
    fp = generate_fingerprint(manifest)

    discovery_results = {
        "ngspice": DiscoveryResult(
            tool="ngspice",
            status="FOUND",
            path="/usr/bin/ngspice",
            raw_version="36",
            normalised_version="36",
            source="shutil.which",
            trace=[],
        ),
        "kicad": DiscoveryResult(
            tool="kicad",
            status="NOT_INSTALLED",
            path=None,
            raw_version=None,
            normalised_version=None,
            source=None,
            trace=[],
        ),
    }

    smoke_results = {
        "ngspice": ToolSmokeResult("ngspice", [LevelResult("L1", "PASS", "ok")], "HEALTHY"),
        "kicad": ToolSmokeResult("kicad", [LevelResult("L1", "FAIL", "missing")], "NOT_INSTALLED"),
    }

    health_res = evaluate_system_health(
        smoke_results=smoke_results,
        selected_functions=["analog_simulation"],
        mandatory_cfg={"analog_simulation": ["ngspice"]},
        functions_cfg={"analog_simulation": {"ngspice": 1.0}},
    )

    diff = [
        DiffItem(
            field="kicad",
            current="not-installed",
            known_good="8.0",
            mismatch=1.0,
            weight=0.2,
            ignored=False,
        )
    ]
    match_res = MatchResult(status="CLOSE", distance=0.2, entry={"short_id": "ref12345"}, diff=diff)

    risks = [
        ToolRisk(
            tool="kicad",
            risk=1.0,
            level="HIGH",
            contributing_functions={},
            blocked=True,
            affected_functions=["pcb_design"],
        )
    ]

    tools_cfg = {
        "ngspice": {"apt_package": "ngspice"},
        "kicad": {"apt_package": "kicad", "choco_package": "kicad", "brew_package": "kicad"},
    }

    report = build_report_data(
        manifest=manifest,
        fingerprint_result=fp,
        match_result=match_res,
        discovery_results=discovery_results,
        smoke_results=smoke_results,
        health_result=health_res,
        risks=risks,
        tools_cfg=tools_cfg,
    )

    text = render_text(report)
    assert "--- [5] RESOLVED BY ---" in text
    assert "shutil.which" in text
    assert HISTORICAL_NOTE in text
    assert "install kicad via" in text

    json_str = render_json(report)
    json_data = json.loads(json_str)
    assert json_data["note"] == HISTORICAL_NOTE
    assert any(r["tool"] == "ngspice" and r["source"] == "shutil.which" for r in json_data["resolved_by"])


def test_doctor_cli_save_verified_refuses_when_not_verifiable(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Verify doctor --save-verified refuses and does not modify registry when mandatory tools fail."""
    reg_path = tmp_path / "compat.json"
    reg_path.write_text("[]", encoding="utf-8")

    stderr_capture = StringIO()
    monkeypatch.setattr("sys.stderr", stderr_capture)
    stdout_capture = StringIO()
    monkeypatch.setattr("sys.stdout", stdout_capture)

    # kicad is missing on this test machine, so pcb_design (mandatory kicad) will fail
    exit_code = main(["doctor", "--registry", str(reg_path), "--functions", "pcb_design", "--save-verified"])

    assert exit_code == 1
    assert "Refusing --save-verified" in stderr_capture.getvalue()
    # Registry must remain empty
    assert load_registry(reg_path) == []


def test_doctor_cli_json_flow(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Verify doctor --json runs the complete diagnosis flow and outputs valid JSON."""
    reg_path = tmp_path / "compat.json"
    reg_path.write_text("[]", encoding="utf-8")

    stdout_capture = StringIO()
    monkeypatch.setattr("sys.stdout", stdout_capture)

    exit_code = main(["doctor", "--registry", str(reg_path), "--json"])
    # May be 0 or 1 depending on whether installed tools satisfy all default functions
    assert exit_code in (0, 1)

    output = stdout_capture.getvalue()
    data = json.loads(output)
    assert "header" in data
    assert "smoke_tests" in data
    assert "health" in data
    assert "risk" in data
    assert "resolved_by" in data
    assert data["note"] == HISTORICAL_NOTE


def test_report_empty_registry_message() -> None:
    """Verify that when registry is empty, Section 1 prints 'Registry is empty. Match: UNKNOWN'."""
    manifest = {
        "schema_version": 1,
        "os": "ubuntu",
        "os_version": "22.04",
        "arch": "x86_64",
        "python": "3.10",
        "esim": "2.4",
        "tools": {"python": "3.10"},
    }
    fp = generate_fingerprint(manifest)
    discovery_results = {}
    smoke_results = {}
    health_res = SystemHealthResult(functions={}, verifiable=False, summary_status="BROKEN")
    tools_cfg = {}

    report = build_report_data(
        manifest=manifest,
        fingerprint_result=fp,
        match_result=None,
        discovery_results=discovery_results,
        smoke_results=smoke_results,
        health_result=health_res,
        risks=[],
        tools_cfg=tools_cfg,
    )

    text = render_text(report)
    assert "Registry is empty. Match: UNKNOWN" in text


def test_doctor_pcb_design_exits_1_when_kicad_missing(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Verify doctor --functions pcb_design exits with code 1 when kicad is missing."""
    reg_path = tmp_path / "compat.json"
    reg_path.write_text("[]", encoding="utf-8")

    from esim_tm import cli

    # Mock discovery to return kicad NOT_INSTALLED
    fake_discovery = {
        "kicad": DiscoveryResult(
            tool="kicad",
            status="NOT_INSTALLED",
            path=None,
            raw_version=None,
            normalised_version=None,
            source=None,
            trace=[],
        ),
        "python": DiscoveryResult(
            tool="python",
            status="FOUND",
            path="/usr/bin/python3",
            raw_version="3.10.0",
            normalised_version="3.10",
            source="which",
            trace=[],
        ),
    }

    monkeypatch.setattr(cli, "discover_all_tools", lambda *args, **kwargs: fake_discovery)
    stdout_capture = StringIO()
    monkeypatch.setattr("sys.stdout", stdout_capture)

    exit_code = cli.main(["doctor", "--registry", str(reg_path), "--functions", "pcb_design"])
    assert exit_code == 1
