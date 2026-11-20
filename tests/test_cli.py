"""Tests for esim-tm command-line interface."""

from io import StringIO
import json
from pathlib import Path
import pytest

from esim_tm.cli import main
from esim_tm.registry import add_verified


def test_cli_discover_json(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify 'discover --json' outputs valid JSON with expected tool keys."""
    stdout_capture = StringIO()
    monkeypatch.setattr("sys.stdout", stdout_capture)

    exit_code = main(["discover", "--json"])
    assert exit_code == 0

    output = stdout_capture.getvalue()
    data = json.loads(output)
    assert isinstance(data, list)
    tools = {item["tool"]: item for item in data}
    assert "ngspice" in tools
    assert "python" in tools
    assert tools["python"]["status"] == "FOUND"


def test_cli_discover_table(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify 'discover' without --json outputs human-readable table."""
    stdout_capture = StringIO()
    monkeypatch.setattr("sys.stdout", stdout_capture)

    exit_code = main(["discover"])
    assert exit_code == 0

    output = stdout_capture.getvalue()
    assert "TOOL" in output
    assert "STATUS" in output
    assert "python" in output
    assert "FOUND" in output


def test_cli_fingerprint_json(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify 'fingerprint --json' outputs manifest, readable_id, short_id, and full_hash."""
    stdout_capture = StringIO()
    monkeypatch.setattr("sys.stdout", stdout_capture)

    exit_code = main(["fingerprint", "--json"])
    assert exit_code == 0

    output = stdout_capture.getvalue()
    data = json.loads(output)
    assert "manifest" in data
    assert "readable_id" in data
    assert "short_id" in data
    assert "full_hash" in data
    assert len(data["short_id"]) == 8
    assert len(data["full_hash"]) == 64
    assert data["manifest"]["schema_version"] == 1


def test_cli_fingerprint_text(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify 'fingerprint' text output contains IDs and Manifest."""
    stdout_capture = StringIO()
    monkeypatch.setattr("sys.stdout", stdout_capture)

    exit_code = main(["fingerprint"])
    assert exit_code == 0

    output = stdout_capture.getvalue()
    assert "Readable ID:" in output
    assert "Short ID:" in output
    assert "Full Hash:" in output
    assert "Manifest:" in output


def test_cli_commands_with_empty_registry(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Verify lookup, match, and risk print friendly line and exit 0 when registry is empty."""
    empty_reg = tmp_path / "empty_compat.json"
    empty_reg.write_text("[]", encoding="utf-8")

    for cmd in ("lookup", "match", "risk"):
        stdout_capture = StringIO()
        monkeypatch.setattr("sys.stdout", stdout_capture)

        exit_code = main([cmd, "--registry", str(empty_reg)])
        assert exit_code == 0
        assert "Registry is empty. No verified environments yet." in stdout_capture.getvalue()


def test_cli_match_and_risk_with_registry(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Verify match and risk CLI commands work with populated registry and --json flag."""
    reg_path = tmp_path / "compat.json"
    manifest = {
        "schema_version": 1,
        "os": "ubuntu",
        "os_version": "22.04",
        "arch": "x86_64",
        "python": "3.10",
        "esim": "2.4",
        "tools": {
            "ngspice": "36",
            "kicad": "8.0",
            "ghdl": "3.0",
            "verilator": "not-installed",
            "python": "3.10",
        },
    }
    add_verified(
        manifest=manifest,
        test_summary={"status": "verified"},
        path=reg_path,
    )

    # Test match --json
    stdout_match = StringIO()
    monkeypatch.setattr("sys.stdout", stdout_match)
    exit_code_match = main(["match", "--registry", str(reg_path), "--json", "--functions", "analog_simulation"])
    assert exit_code_match == 0
    match_data = json.loads(stdout_match.getvalue())
    assert "status" in match_data
    assert "distance" in match_data

    # Test risk --json
    stdout_risk = StringIO()
    monkeypatch.setattr("sys.stdout", stdout_risk)
    exit_code_risk = main(["risk", "--registry", str(reg_path), "--json", "--functions", "pcb_design"])
    assert exit_code_risk == 0
    risk_data = json.loads(stdout_risk.getvalue())
    assert isinstance(risk_data, list)
    tools = {r["tool"]: r for r in risk_data}
    assert "kicad" in tools


def test_cli_ui_command(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Verify 'ui --no-browser' executes cleanly and supports --json output."""
    dummy_html = tmp_path / "index.html"
    dummy_html.write_text("<html><body>Watch</body></html>", encoding="utf-8")

    # 1. Test ui --no-browser --json with custom out path
    stdout_capture = StringIO()
    monkeypatch.setattr("sys.stdout", stdout_capture)
    exit_code = main(["ui", "--no-browser", "--json", "--no-live", "--out", str(dummy_html)])
    assert exit_code == 0
    data = json.loads(stdout_capture.getvalue())
    assert data["status"] == "ok"
    assert "url" in data
    assert dummy_html.name in data["file"]

    # 2. Test ui text output
    stdout_capture_text = StringIO()
    monkeypatch.setattr("sys.stdout", stdout_capture_text)
    exit_code_text = main(["ui", "--no-browser", "--no-live", "--out", str(dummy_html)])
    assert exit_code_text == 0
    out_text = stdout_capture_text.getvalue()
    assert "Precision Mechanical Watch UI" in out_text
    assert "Dashboard File:" in out_text

