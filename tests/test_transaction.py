"""Tests for TransactionManager: snapshot, apply, verify, commit, and rollback paths."""

from pathlib import Path
from typing import Any, Optional
import pytest

from esim_tm.adapters.base import CommandResult, PackageAdapter
from esim_tm.db import get_environment, list_history
from esim_tm.discovery import DiscoveryResult
from esim_tm.fingerprint import generate_fingerprint
from esim_tm.health import SystemHealthResult
from esim_tm.registry import load_registry
from esim_tm.smoke.base import LevelResult, ToolSmokeResult
from esim_tm.transaction import TransactionManager, TransactionState


class MockAdapter(PackageAdapter):
    """Controllable adapter for transaction testing."""

    def __init__(self, installed_version: Optional[str] = "36") -> None:
        self.curr_version = installed_version
        self.downloaded_path: Optional[str] = None
        self.install_calls: list[tuple[str, Optional[str]]] = []
        self.remove_calls: list[str] = []
        self.install_from_file_calls: list[str] = []
        self.can_restore_from_repo: bool = True
        self.can_restore_from_file: bool = True

    @property
    def name(self) -> str:
        return "apt"

    def is_available(self) -> bool:
        return True

    def installed_version(self, pkg: str) -> Optional[str]:
        return self.curr_version

    def candidate_version(self, pkg: str) -> Optional[str]:
        return "42"

    def available_versions(self, pkg: str) -> list[str]:
        return ["36", "42"] if self.can_restore_from_repo else ["42"]

    def install(
        self, pkg: str, version: Optional[str] = None, dry_run: bool = False
    ) -> CommandResult:
        self.install_calls.append((pkg, version))
        if not dry_run:
            if version == "36" and not self.can_restore_from_repo:
                return CommandResult(False, 1, "Package 36 not in repository", ["apt-get", "install", f"{pkg}=36"])
            self.curr_version = version or "42"
        return CommandResult(True, 0, "installed", ["apt-get", "install", "-y", f"{pkg}={version}"])

    def remove(self, pkg: str, dry_run: bool = False) -> CommandResult:
        self.remove_calls.append(pkg)
        if not dry_run:
            self.curr_version = None
        return CommandResult(True, 0, "removed", ["apt-get", "remove", "-y", pkg])

    def hold(self, pkg: str, dry_run: bool = False) -> CommandResult:
        return CommandResult(True, 0, "held", ["apt-mark", "hold", pkg])

    def download(
        self, pkg: str, version: Optional[str] = None, dest_dir: Path | str = "."
    ) -> Optional[str]:
        if self.curr_version:
            target_f = Path(dest_dir) / f"{pkg}_{version or self.curr_version}.deb"
            target_f.write_text("fake deb contents", encoding="utf-8")
            self.downloaded_path = str(target_f)
            return self.downloaded_path
        return None

    def install_from_file(self, path: Path | str, dry_run: bool = False) -> CommandResult:
        self.install_from_file_calls.append(str(path))
        if not dry_run:
            if not self.can_restore_from_file:
                return CommandResult(False, 1, "Corrupted deb package", ["dpkg", "-i", str(path)])
            self.curr_version = "36"
        return CommandResult(True, 0, "installed from file", ["dpkg", "-i", str(path)])

    def build_command(
        self, action: str, pkg: str, version: Optional[str] = None, **kwargs: Any
    ) -> list[str]:
        if action == "install":
            return ["apt-get", "install", "-y", f"{pkg}={version}" if version else pkg]
        elif action == "remove":
            return ["apt-get", "remove", "-y", pkg]
        elif action == "hold":
            return ["apt-mark", "hold", pkg]
        return ["apt-get", action, pkg]


@pytest.fixture
def mock_transaction_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fixture providing synchronized environment discovery and smoke passes."""
    from esim_tm import transaction

    def fake_discover(*args, **kwargs):
        # Dynamically discover version from active adapter if available
        # Default mock discovers ngspice and python
        return {
            "ngspice": DiscoveryResult("ngspice", "FOUND", "/usr/bin/ngspice", "36", "36", "which", []),
            "python": DiscoveryResult("python", "FOUND", "/usr/bin/python3", "3.10.0", "3.10", "which", []),
        }

    monkeypatch.setattr(transaction, "discover_all_tools", fake_discover)

    # Smoke tests always pass
    def fake_smoke(*args, **kwargs):
        return {
            "ngspice": ToolSmokeResult("ngspice", [LevelResult("L1", "PASS", "ok")], "HEALTHY"),
            "python": ToolSmokeResult("python", [LevelResult("L1", "PASS", "ok")], "HEALTHY"),
        }

    monkeypatch.setattr(transaction, "run_all_smoke_tests", fake_smoke)


def test_transaction_happy_path_commit(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Verify happy path: snapshot -> apply -> verify -> COMMIT, recording rows in DB."""
    from esim_tm import transaction

    db_file = tmp_path / "trans.db"
    reg_file = tmp_path / "compat.json"
    reg_file.write_text("[]", encoding="utf-8")

    adapter = MockAdapter(installed_version="36")

    # Dynamic discovery reflecting adapter state
    def dynamic_discover(*args, **kwargs):
        v = adapter.curr_version or "not-installed"
        stat = "FOUND" if adapter.curr_version else "NOT_INSTALLED"
        path = "/usr/bin/ngspice" if adapter.curr_version else None
        return {
            "ngspice": DiscoveryResult("ngspice", stat, path, v, v, "which", []),
            "python": DiscoveryResult("python", "FOUND", "/usr/bin/python3", "3.10", "3.10", "which", []),
        }

    monkeypatch.setattr(transaction, "discover_all_tools", dynamic_discover)
    monkeypatch.setattr(
        transaction,
        "run_all_smoke_tests",
        lambda *args, **kwargs: {
            "ngspice": ToolSmokeResult("ngspice", [LevelResult("L1", "PASS", "ok")], "HEALTHY"),
            "python": ToolSmokeResult("python", [LevelResult("L1", "PASS", "ok")], "HEALTHY"),
        },
    )

    mgr = TransactionManager(
        adapter=adapter,
        db_path=db_file,
        registry_path=reg_file,
    )

    res = mgr.install_or_update(
        tool="ngspice",
        target_version="42",
        action_name="install",
        selected_functions=["analog_simulation"],
        yes=True,
    )

    assert res.success is True
    assert res.state == TransactionState.COMMIT
    assert res.committed_env_id is not None
    assert "committed successfully" in res.message

    # History contains both snapshot and committed environments
    history = list_history(db_path=db_file)
    assert len(history) == 2
    assert history[0]["label"] == "good"
    assert history[1]["label"] == "snapshot"

    # Registry file is untouched
    assert load_registry(reg_file) == []


def test_transaction_failed_verify_triggers_rollback_restored(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Verify failed verification triggers rollback to snapshot; fingerprint check yields RESTORED."""
    from esim_tm import transaction

    db_file = tmp_path / "rollback.db"
    reg_file = tmp_path / "compat.json"
    reg_file.write_text("[]", encoding="utf-8")

    adapter = MockAdapter(installed_version="36")

    def dynamic_discover(*args, **kwargs):
        v = adapter.curr_version or "not-installed"
        stat = "FOUND" if adapter.curr_version else "NOT_INSTALLED"
        path = "/usr/bin/ngspice" if adapter.curr_version else None
        return {
            "ngspice": DiscoveryResult("ngspice", stat, path, v, v, "which", []),
            "python": DiscoveryResult("python", "FOUND", "/usr/bin/python3", "3.10", "3.10", "which", []),
        }

    monkeypatch.setattr(transaction, "discover_all_tools", dynamic_discover)

    mgr = TransactionManager(
        adapter=adapter,
        db_path=db_file,
        registry_path=reg_file,
    )

    # Use --simulate-failure
    res = mgr.install_or_update(
        tool="ngspice",
        target_version="42",
        action_name="update",
        selected_functions=["analog_simulation"],
        yes=True,
        simulate_failure=True,
    )

    assert res.success is False
    assert res.state == TransactionState.ROLLBACK
    assert res.rollback_status == "RESTORED"
    assert "System rolled back successfully: RESTORED" in res.message
    # ngspice version was restored back to 36
    assert adapter.curr_version == "36"


def test_rollback_fresh_install_removes_tool(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Verify that rolling back a newly installed tool (previously uninstalled) removes it."""
    from esim_tm import transaction

    db_file = tmp_path / "fresh_rb.db"
    reg_file = tmp_path / "compat.json"
    reg_file.write_text("[]", encoding="utf-8")

    # Initial state: ngspice is not installed (None)
    adapter = MockAdapter(installed_version=None)

    def dynamic_discover(*args, **kwargs):
        v = adapter.curr_version or "not-installed"
        stat = "FOUND" if adapter.curr_version else "NOT_INSTALLED"
        path = "/usr/bin/ngspice" if adapter.curr_version else None
        return {
            "ngspice": DiscoveryResult("ngspice", stat, path, v, v, "which", []),
            "python": DiscoveryResult("python", "FOUND", "/usr/bin/python3", "3.10", "3.10", "which", []),
        }

    monkeypatch.setattr(transaction, "discover_all_tools", dynamic_discover)

    mgr = TransactionManager(
        adapter=adapter,
        db_path=db_file,
        registry_path=reg_file,
    )

    res = mgr.install_or_update(
        tool="ngspice",
        target_version="42",
        action_name="install",
        selected_functions=["analog_simulation"],
        yes=True,
        simulate_failure=True,
    )

    assert res.success is False
    assert res.state == TransactionState.ROLLBACK
    assert res.rollback_status == "RESTORED"
    # Tool was removed
    assert len(adapter.remove_calls) == 1
    assert adapter.curr_version is None


def test_rollback_incomplete_when_tool_unavailable(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Verify that when old version is unavailable everywhere, ROLLBACK_INCOMPLETE is reported honestly."""
    from esim_tm import transaction

    db_file = tmp_path / "rb_incomplete.db"
    reg_file = tmp_path / "compat.json"
    reg_file.write_text("[]", encoding="utf-8")

    adapter = MockAdapter(installed_version="36")
    adapter.can_restore_from_file = False
    adapter.can_restore_from_repo = False

    def dynamic_discover(*args, **kwargs):
        v = adapter.curr_version or "not-installed"
        stat = "FOUND" if adapter.curr_version else "NOT_INSTALLED"
        path = "/usr/bin/ngspice" if adapter.curr_version else None
        return {
            "ngspice": DiscoveryResult("ngspice", stat, path, v, v, "which", []),
            "python": DiscoveryResult("python", "FOUND", "/usr/bin/python3", "3.10", "3.10", "which", []),
        }

    monkeypatch.setattr(transaction, "discover_all_tools", dynamic_discover)

    mgr = TransactionManager(
        adapter=adapter,
        db_path=db_file,
        registry_path=reg_file,
    )

    res = mgr.install_or_update(
        tool="ngspice",
        target_version="42",
        action_name="update",
        selected_functions=["analog_simulation"],
        yes=True,
        simulate_failure=True,
    )

    assert res.success is False
    assert res.rollback_status == "ROLLBACK_INCOMPLETE"
    assert "Rollback incomplete" in res.message


def test_dry_run_changes_nothing(tmp_path: Path) -> None:
    """Verify --dry-run prints planned commands and creates no DB records or installations."""
    db_file = tmp_path / "dry.db"
    reg_file = tmp_path / "compat.json"
    reg_file.write_text("[]", encoding="utf-8")

    adapter = MockAdapter(installed_version="36")
    mgr = TransactionManager(
        adapter=adapter,
        db_path=db_file,
        registry_path=reg_file,
    )

    res = mgr.install_or_update(
        tool="ngspice",
        target_version="42",
        action_name="install",
        dry_run=True,
    )

    assert res.success is True
    assert res.dry_run is True
    assert len(adapter.install_calls) == 0
    assert not db_file.exists() or len(list_history(db_path=db_file)) == 0


def test_confirmation_refused_aborts_transaction(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Verify refusing confirmation aborts transaction without modifying system."""
    db_file = tmp_path / "abort.db"
    reg_file = tmp_path / "compat.json"
    reg_file.write_text("[]", encoding="utf-8")

    adapter = MockAdapter(installed_version="36")
    mgr = TransactionManager(
        adapter=adapter,
        db_path=db_file,
        registry_path=reg_file,
    )

    # User answers 'n'
    monkeypatch.setattr("builtins.input", lambda: "n")

    res = mgr.install_or_update(
        tool="ngspice",
        target_version="42",
        action_name="install",
        yes=False,
    )

    assert res.success is False
    assert "aborted" in res.message
    assert len(adapter.install_calls) == 0
