"""Tests for esim-tm command-line interface."""

import json
from io import StringIO
import pytest

from esim_tm.cli import main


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
