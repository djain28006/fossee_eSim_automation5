"""Comprehensive tests validating fixes for the 6 reported bugs in esim-tm.

Bugs covered:
1. transaction.py VERIFY: scope to relevant functions and non-regression check.
2. Rollback of fresh install: check adapter.remove returncode, log output, re-detect, report ROLLBACK_INCOMPLETE.
3. history: lists actions (install, commit, rollback, abort) with outcome from actions table.
4. matching diff: no duplicate python row.
5. matching status: distance 0 with ignored tool diffs returns 'EXACT for selected functions (ignored differences only)'.
6. logging handler: setup and teardown does not write to closed stream (no ValueError).
"""

from io import StringIO
import json
import logging
from pathlib import Path
import sys
from typing import Any, Optional
import pytest

from esim_tm.adapters.base import CommandResult, PackageAdapter
from esim_tm.cli import build_parser, cmd_history, main
from esim_tm.db import (
    get_default_db_path,
    init_db,
    list_actions,
    record_action,
    record_environment,
)
from esim_tm.discovery import DiscoveryResult
from esim_tm.fingerprint import generate_fingerprint
from esim_tm.health import FunctionHealth, SystemHealthResult, ToolFailure
from esim_tm.matching import calculate_diff_and_distance, match_environment
from esim_tm.smoke.base import LevelResult, ToolSmokeResult
from esim_tm.transaction import TransactionManager, TransactionState


class MockFailingRemoveAdapter(PackageAdapter):
    """Adapter where remove fails with a non-zero exit code."""

    def __init__(self, remove_ok: bool = True, remove_code: int = 0) -> None:
        self.remove_ok = remove_ok
        self.remove_code = remove_code
        self.installed = True
        self.remove_calls: list[str] = []

    @property
    def name(self) -> str:
        return "apt"

    def is_available(self) -> bool:
        return True

    def installed_version(self, pkg: str) -> Optional[str]:
        return "1.0" if self.installed else None

    def candidate_version(self, pkg: str) -> Optional[str]:
        return "1.0"

    def available_versions(self, pkg: str) -> list[str]:
        return ["1.0"]

    def install(self, pkg: str, version: Optional[str] = None, dry_run: bool = False) -> CommandResult:
        self.installed = True
        return CommandResult(True, 0, "installed", ["apt-get", "install", pkg])

    def remove(self, pkg: str, dry_run: bool = False) -> CommandResult:
        self.remove_calls.append(pkg)
        if self.remove_ok:
            self.installed = False
            return CommandResult(True, 0, "removed successfully", ["apt-get", "remove", pkg])
        else:
            return CommandResult(False, self.remove_code, "dpkg: error processing package", ["apt-get", "remove", pkg])

    def hold(self, pkg: str, dry_run: bool = False) -> CommandResult:
        return CommandResult(True, 0, "held", ["apt-mark", "hold", pkg])

    def download(self, pkg: str, version: Optional[str] = None, dest_dir: Path | str = ".") -> Optional[str]:
        return None

    def install_from_file(self, path: Path | str, dry_run: bool = False) -> CommandResult:
        return CommandResult(True, 0, "installed", ["dpkg", "-i", str(path)])

    def build_command(self, action: str, pkg: str, version: Optional[str] = None, **kwargs: Any) -> list[str]:
        return ["apt-get", action, pkg]


# ---------------------------------------------------------------------------
# Bug 1 Tests: Scoped verification & non-regression check
# ---------------------------------------------------------------------------

def test_bug1_pre_existing_broken_function_is_not_regression(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Verify that installing a healthy tool commits when another function was ALREADY broken before."""
    from esim_tm import transaction

    db_file = tmp_path / "bug1.db"
    adapter = MockFailingRemoveAdapter(remove_ok=True)
    adapter.installed = False  # fresh install of ngspice

    # Discovery: ngspice starts uninstalled, then becomes installed; ghdl is never installed
    def dynamic_discover(*args, **kwargs):
        stat = "FOUND" if adapter.installed else "NOT_INSTALLED"
        v = "36" if adapter.installed else "not-installed"
        p = "/usr/bin/ngspice" if adapter.installed else None
        return {
            "ngspice": DiscoveryResult("ngspice", stat, p, v, v, "which", []),
            "python": DiscoveryResult("python", "FOUND", "/usr/bin/python3", "3.10", "3.10", "which", []),
            "ghdl": DiscoveryResult("ghdl", "NOT_INSTALLED", None, "not-installed", "not-installed", "which", []),
            "kicad": DiscoveryResult("kicad", "FOUND", "/usr/bin/kicad", "8.0", "8.0", "which", []),
            "verilator": DiscoveryResult("verilator", "NOT_INSTALLED", None, "not-installed", "not-installed", "which", []),
        }

    monkeypatch.setattr(transaction, "discover_all_tools", dynamic_discover)

    # Smoke: ngspice is HEALTHY when installed, ghdl is NOT_INSTALLED, others HEALTHY
    def dynamic_smoke(*args, **kwargs):
        ng_stat = "HEALTHY" if adapter.installed else "NOT_INSTALLED"
        return {
            "ngspice": ToolSmokeResult("ngspice", [LevelResult("L1", "PASS", "ok")], ng_stat),
            "python": ToolSmokeResult("python", [LevelResult("L1", "PASS", "ok")], "HEALTHY"),
            "ghdl": ToolSmokeResult("ghdl", [LevelResult("L1", "FAIL", "not found")], "NOT_INSTALLED"),
            "kicad": ToolSmokeResult("kicad", [LevelResult("L1", "PASS", "ok")], "HEALTHY"),
            "verilator": ToolSmokeResult("verilator", [LevelResult("L1", "FAIL", "not found")], "NOT_INSTALLED"),
        }

    monkeypatch.setattr(transaction, "run_all_smoke_tests", dynamic_smoke)

    mgr = TransactionManager(
        adapter=adapter,
        db_path=db_file,
    )

    # Install ngspice with both analog_simulation and digital_simulation selected.
    # digital_simulation was already broken before because ghdl is missing.
    res = mgr.install_or_update(
        tool="ngspice",
        target_version="36",
        action_name="install",
        selected_functions=["analog_simulation", "digital_simulation"],
        yes=True,
    )

    # Should succeed and commit because ngspice is healthy and digital_simulation did not regress
    assert res.success is True
    assert res.state == TransactionState.COMMIT
    assert res.committed_env_id is not None


def test_bug1_tool_failing_l3_triggers_rollback(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Verify that if the changed tool fails L1-L3, verification fails and rollback occurs."""
    from esim_tm import transaction

    db_file = tmp_path / "bug1_fail.db"
    adapter = MockFailingRemoveAdapter(remove_ok=True)
    adapter.installed = False

    def dynamic_discover(*args, **kwargs):
        stat = "FOUND" if adapter.installed else "NOT_INSTALLED"
        v = "36" if adapter.installed else "not-installed"
        return {
            "ngspice": DiscoveryResult("ngspice", stat, "/bin/ngspice", v, v, "which", []),
            "python": DiscoveryResult("python", "FOUND", "/usr/bin/python3", "3.10", "3.10", "which", []),
        }

    monkeypatch.setattr(transaction, "discover_all_tools", dynamic_discover)

    # Smoke: ngspice fails L3 functionality
    def dynamic_smoke(*args, **kwargs):
        return {
            "ngspice": ToolSmokeResult(
                "ngspice",
                [LevelResult("L1", "PASS", "ok"), LevelResult("L3", "FAIL", "syntax error in simulation")],
                "UNHEALTHY",
            ),
            "python": ToolSmokeResult("python", [LevelResult("L1", "PASS", "ok")], "HEALTHY"),
        }

    monkeypatch.setattr(transaction, "run_all_smoke_tests", dynamic_smoke)

    mgr = TransactionManager(adapter=adapter, db_path=db_file)
    res = mgr.install_or_update(
        tool="ngspice",
        target_version="36",
        action_name="install",
        selected_functions=["analog_simulation"],
        yes=True,
    )

    assert res.success is False
    assert res.state == TransactionState.ROLLBACK
    assert res.rollback_status == "RESTORED"


# ---------------------------------------------------------------------------
# Bug 2 Tests: Rollback of fresh install & honest reporting
# ---------------------------------------------------------------------------

def test_bug2_fresh_install_rollback_remove_failed_reports_incomplete(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Verify that if adapter.remove fails (non-zero exit code), ROLLBACK_INCOMPLETE is reported honestly."""
    from esim_tm import transaction

    db_file = tmp_path / "bug2_fail.db"
    # Adapter remove fails with code 1
    adapter = MockFailingRemoveAdapter(remove_ok=False, remove_code=1)
    adapter.installed = False

    def dynamic_discover(*args, **kwargs):
        stat = "FOUND" if adapter.installed else "NOT_INSTALLED"
        v = "36" if adapter.installed else "not-installed"
        return {
            "ngspice": DiscoveryResult("ngspice", stat, "/bin/ngspice" if adapter.installed else None, v, v, "which", []),
            "python": DiscoveryResult("python", "FOUND", "/usr/bin/python3", "3.10", "3.10", "which", []),
        }

    monkeypatch.setattr(transaction, "discover_all_tools", dynamic_discover)

    mgr = TransactionManager(adapter=adapter, db_path=db_file)
    res = mgr.install_or_update(
        tool="ngspice",
        target_version="36",
        action_name="install",
        selected_functions=["analog_simulation"],
        yes=True,
        simulate_failure=True,  # trigger rollback
    )

    assert res.success is False
    assert res.state == TransactionState.ROLLBACK
    assert res.rollback_status == "ROLLBACK_INCOMPLETE"
    assert "could not be removed" in res.message or "environment fingerprint differs" in res.message
    assert len(adapter.remove_calls) == 1


def test_bug2_fresh_install_rollback_tool_still_present_reports_incomplete(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Verify that if remove returns 0 but re-detection finds tool still present, ROLLBACK_INCOMPLETE is reported."""
    from esim_tm import transaction

    db_file = tmp_path / "bug2_present.db"
    adapter = MockFailingRemoveAdapter(remove_ok=True)
    adapter.installed = False

    # Simulate a stuck executable in PATH: even after remove, discovery finds it FOUND
    discovery_count = 0

    def stuck_discover(*args, **kwargs):
        nonlocal discovery_count
        discovery_count += 1
        # 1st call (snapshot): not installed
        if discovery_count == 1:
            stat = "NOT_INSTALLED"
            p = None
        else:
            # 2nd call (post-apply) and 3rd call (post-rollback): still found!
            stat = "FOUND"
            p = "/usr/bin/ngspice"
        return {
            "ngspice": DiscoveryResult("ngspice", stat, p, "36", "36", "which", []),
            "python": DiscoveryResult("python", "FOUND", "/usr/bin/python3", "3.10", "3.10", "which", []),
        }

    monkeypatch.setattr(transaction, "discover_all_tools", stuck_discover)

    mgr = TransactionManager(adapter=adapter, db_path=db_file)
    res = mgr.install_or_update(
        tool="ngspice",
        target_version="36",
        action_name="install",
        selected_functions=["analog_simulation"],
        yes=True,
        simulate_failure=True,
    )

    assert res.success is False
    assert res.rollback_status == "ROLLBACK_INCOMPLETE"
    assert "could not be removed" in res.message or "fingerprint differs" in res.message


# ---------------------------------------------------------------------------
# Bug 3 Tests: history command lists actions table with outcome
# ---------------------------------------------------------------------------

def test_bug3_history_lists_actions_table_with_outcome(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Verify history lists actions (install, commit, rollback, abort) and outcomes."""
    db_file = tmp_path / "bug3.db"
    init_db(db_file)

    # Record environments
    m = {
        "schema_version": 1,
        "os": "linux",
        "os_version": "22.04",
        "arch": "x86_64",
        "python": "3.10",
        "esim": "2.4",
        "tools": {"ngspice": "36"},
    }
    env1 = record_environment(m, readable_id="env-1", label="good", db_path=db_file)

    # Record actions: install, commit, rollback, abort
    record_action(action="install", tool="ngspice", outcome="FAILED", from_env=env1, db_path=db_file)
    record_action(action="commit", tool="ngspice", outcome="SUCCESS", from_env=env1, to_env=env1, db_path=db_file)
    record_action(action="rollback", tool="ngspice", outcome="RESTORED", from_env=env1, db_path=db_file)
    record_action(action="abort", tool="kicad", outcome="ABORTED", db_path=db_file)

    # Test list_actions function
    actions = list_actions(db_path=db_file)
    assert len(actions) == 4
    action_types = {a["action"] for a in actions}
    assert action_types == {"install", "commit", "rollback", "abort"}
    outcomes = {a["outcome"] for a in actions}
    assert outcomes == {"FAILED", "SUCCESS", "RESTORED", "ABORTED"}

    # Test cmd_history with --json
    monkeypatch.setattr("esim_tm.cli.list_history", lambda limit=None: [{"id": env1, "short_id": "env1", "created_at": "2026-01-01", "label": "good", "readable_id": "env-1"}])
    monkeypatch.setattr("esim_tm.cli.list_actions", lambda limit=None: actions)

    stdout_json = StringIO()
    monkeypatch.setattr("sys.stdout", stdout_json)

    parser = build_parser()
    args_json = parser.parse_args(["history", "--json"])
    rc = cmd_history(args_json)
    assert rc == 0
    history_payload = json.loads(stdout_json.getvalue())
    assert "environments" in history_payload
    assert "actions" in history_payload
    assert len(history_payload["actions"]) == 4

    # Test cmd_history text table output
    stdout_text = StringIO()
    monkeypatch.setattr("sys.stdout", stdout_text)

    args_text = parser.parse_args(["history"])
    rc = cmd_history(args_text)
    assert rc == 0
    text_out = stdout_text.getvalue()
    assert "Operational Audit Actions:" in text_out
    assert "ACTION" in text_out
    assert "OUTCOME" in text_out
    assert "install" in text_out
    assert "commit" in text_out
    assert "rollback" in text_out
    assert "abort" in text_out
    assert "ABORTED" in text_out


# ---------------------------------------------------------------------------
# Bug 4 Tests: Matching diff has no duplicate python row
# ---------------------------------------------------------------------------

def test_bug4_matching_diff_no_duplicate_python_row() -> None:
    """Verify that calculate_diff_and_distance produces exactly one DiffItem for python."""
    current = {
        "schema_version": 1,
        "os": "linux",
        "os_version": "22.04",
        "arch": "x86_64",
        "python": "3.10",
        "esim": "2.4",
        "tools": {
            "ngspice": "36",
            "kicad": "8.0",
            "python": "3.10",
        },
    }
    candidate = {
        "schema_version": 1,
        "os": "linux",
        "os_version": "22.04",
        "arch": "x86_64",
        "python": "3.10",
        "esim": "2.4",
        "tools": {
            "ngspice": "36",
            "kicad": "8.0",
            "python": "3.10",
        },
    }
    matching_cfg = {
        "field_weights": {"os": 0.20, "arch": 0.15, "python": 0.10, "esim": 0.15, "tools": 0.40},
        "mismatch": {"same": 0.0, "minor_diff": 0.5, "major_diff": 1.0, "missing": 1.0},
    }
    functions_cfg = {
        "analog_simulation": {"ngspice": 0.5, "kicad": 0.3, "python": 0.2},
    }

    dist, diff = calculate_diff_and_distance(
        current=current,
        candidate=candidate,
        selected_functions=["analog_simulation"],
        matching_cfg=matching_cfg,
        functions_cfg=functions_cfg,
    )

    py_rows = [d for d in diff if d.field == "python"]
    assert len(py_rows) == 1, f"Expected exactly 1 python row, found {len(py_rows)}"
    # Python weight should have merged environment (0.10) and tool share
    assert py_rows[0].weight > 0.10


# ---------------------------------------------------------------------------
# Bug 5 Tests: EXACT for selected functions (ignored differences only)
# ---------------------------------------------------------------------------

def test_bug5_exact_for_selected_functions_ignored_differences_only() -> None:
    """Verify match status when distance is 0.0 but ignored tools differ."""
    current = {
        "schema_version": 1,
        "os": "linux",
        "os_version": "22.04",
        "arch": "x86_64",
        "python": "3.10",
        "esim": "2.4",
        "tools": {
            "kicad": "8.0",
            "python": "3.10",
            "ghdl": "not-installed",  # Not installed in current
        },
    }
    candidate = {
        "schema_version": 1,
        "os": "linux",
        "os_version": "22.04",
        "arch": "x86_64",
        "python": "3.10",
        "esim": "2.4",
        "tools": {
            "kicad": "8.0",
            "python": "3.10",
            "ghdl": "3.0",  # Differs in candidate, but ghdl is ignored in pcb_design
        },
    }
    registry = [
        {
            "fingerprint": "a" * 64,
            "short_id": "cand01",
            "manifest": candidate,
            "status": "verified",
        }
    ]
    matching_cfg = {
        "field_weights": {"os": 0.20, "arch": 0.15, "python": 0.10, "esim": 0.15, "tools": 0.40},
        "mismatch": {"same": 0.0, "minor_diff": 0.5, "major_diff": 1.0, "missing": 1.0},
    }
    functions_cfg = {
        "pcb_design": {"kicad": 0.9, "python": 0.1},  # ghdl has weight 0.0 (ignored)
    }

    res = match_environment(
        current_manifest=current,
        registry=registry,
        selected_functions=["pcb_design"],
        matching_cfg=matching_cfg,
        functions_cfg=functions_cfg,
    )

    assert res.distance == 0.0
    assert res.status == "EXACT for selected functions (ignored differences only)"


# ---------------------------------------------------------------------------
# Bug 6 Tests: Logging handler cleanup and no closed stream traceback
# ---------------------------------------------------------------------------

def test_bug6_logging_handler_teardown_with_closed_stream(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify that main() cleans up root logger handlers without ValueError on closed stream."""
    captured_stderr = StringIO()
    monkeypatch.setattr("sys.stderr", captured_stderr)
    monkeypatch.setattr("sys.stdout", StringIO())

    # Execute main()
    rc = main(["discover", "--json"])
    assert rc == 0

    # Explicitly close the captured stream (simulating pytest or shell closing stderr)
    captured_stderr.close()

    # Now verify that logging does NOT raise ValueError: I/O operation on closed file
    root = logging.getLogger()
    for h in root.handlers:
        assert getattr(h, "stream", None) is not captured_stderr

    # Triggering logging must not raise
    try:
        logging.getLogger("esim_tm").warning("Post-teardown message")
        logging.shutdown()
    except ValueError as exc:
        pytest.fail(f"Logging raised ValueError on closed stream: {exc}")
