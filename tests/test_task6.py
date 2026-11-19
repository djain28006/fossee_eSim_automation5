"""Tests for Task 6 enhancements:
1. --force flag on install and update subcommands.
2. history --clear-failures command and database cleanups.
3. AptAdapter.remove removing pulled-in packages and non-blanket autoremove.
4. Test isolation fixtures and data/compat.json integrity test.
"""

import hashlib
from io import StringIO
import json
from pathlib import Path
import sys
from typing import Any, Optional
import pytest

from esim_tm.adapters.apt import AptAdapter
from esim_tm.adapters.base import CommandResult, PackageAdapter
from esim_tm.cli import build_parser, cmd_history, cmd_install, cmd_update, main
from esim_tm.db import (
    clear_failures,
    get_default_db_path,
    has_failed_fingerprint,
    init_db,
    list_actions,
    record_action,
    record_environment,
    record_tests,
)
from esim_tm.discovery import DiscoveryResult
from esim_tm.fingerprint import generate_fingerprint
from esim_tm.smoke.base import LevelResult, ToolSmokeResult
from esim_tm.transaction import TransactionManager, TransactionState


class MockDependencyAdapter(PackageAdapter):
    """Adapter that simulates pulling in dependencies and removing them."""

    def __init__(self, installed: bool = False) -> None:
        self._installed = installed
        self._packages: set[str] = {"base-system"}
        self._pulled_packages: dict[str, list[str]] = {}
        self.remove_calls: list[list[str]] = []
        self.install_calls: list[str] = []

    @property
    def name(self) -> str:
        return "apt"

    def is_available(self) -> bool:
        return True

    def installed_version(self, pkg: str) -> Optional[str]:
        return "1.0" if pkg in self._packages else None

    def candidate_version(self, pkg: str) -> Optional[str]:
        return "1.0"

    def available_versions(self, pkg: str) -> list[str]:
        return ["1.0"]

    def get_installed_packages(self) -> set[str]:
        return set(self._packages)

    def install(self, pkg: str, version: Optional[str] = None, dry_run: bool = False) -> CommandResult:
        self.install_calls.append(pkg)
        if not dry_run:
            self._packages.add(pkg)
            # Simulate pulling in dependencies
            deps = [f"{pkg}-dep1", f"{pkg}-dep2"]
            for d in deps:
                self._packages.add(d)
            self._pulled_packages[pkg] = deps
        return CommandResult(True, 0, "installed with deps", ["apt-get", "install", "-y", pkg])

    def remove(
        self, pkg: str, dry_run: bool = False, extra_packages: Optional[Any] = None, **kwargs: Any
    ) -> CommandResult:
        to_remove = [pkg]
        if extra_packages:
            to_remove.extend(extra_packages)
        elif pkg in self._pulled_packages:
            to_remove.extend(self._pulled_packages[pkg])

        self.remove_calls.append(to_remove)
        if not dry_run:
            for p in to_remove:
                self._packages.discard(p)
        cmd = ["apt-get", "remove", "-y"] + to_remove
        return CommandResult(True, 0, f"removed {', '.join(to_remove)}", cmd)

    def hold(self, pkg: str, dry_run: bool = False) -> CommandResult:
        return CommandResult(True, 0, "held", ["apt-mark", "hold", pkg])

    def download(self, pkg: str, version: Optional[str] = None, dest_dir: Path | str = ".") -> Optional[str]:
        return None

    def install_from_file(self, path: Path | str, dry_run: bool = False) -> CommandResult:
        return CommandResult(True, 0, "installed", ["dpkg", "-i", str(path)])

    def build_command(self, action: str, pkg: str, version: Optional[str] = None, **kwargs: Any) -> list[str]:
        if action == "remove":
            pkgs = [pkg]
            if "extra_packages" in kwargs and kwargs["extra_packages"]:
                pkgs.extend(kwargs["extra_packages"])
            return ["apt-get", "remove", "-y"] + pkgs
        return ["apt-get", action, pkg]


# ---------------------------------------------------------------------------
# 1. Tests for --force flag on install and update
# ---------------------------------------------------------------------------

def test_force_flag_bypasses_failed_fingerprint_but_not_confirmation(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Verify --force bypasses previously-failed fingerprint refusal, but never bypasses confirmation."""
    from esim_tm import transaction

    db_file = tmp_path / "force.db"
    init_db(db_file)

    adapter = MockDependencyAdapter(installed=False)

    def dynamic_discover(*args, **kwargs):
        v = "36" if "ngspice" in adapter._packages else "not-installed"
        stat = "FOUND" if "ngspice" in adapter._packages else "NOT_INSTALLED"
        return {
            "ngspice": DiscoveryResult("ngspice", stat, "/bin/ngspice" if stat == "FOUND" else None, v, v, "which", []),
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

    mgr = TransactionManager(adapter=adapter, db_path=db_file)

    # 1. Simulate a previous failure that marks the target fingerprint as failed
    current_disc = dynamic_discover()
    manifest = transaction.build_manifest(current_disc)
    manifest.setdefault("tools", {})["ngspice"] = "36"
    fp = generate_fingerprint(manifest)

    record_action(
        action="install",
        tool="ngspice",
        outcome="FAILED",
        details={"failed_fingerprint": fp.full_hash},
        db_path=db_file,
    )
    assert has_failed_fingerprint(fp.full_hash, db_path=db_file) is True

    # 2. Attempt install WITHOUT --force -> Must be refused!
    res_no_force = mgr.install_or_update(
        tool="ngspice",
        target_version="36",
        action_name="install",
        selected_functions=["analog_simulation"],
        yes=True,
        force=False,
    )
    assert res_no_force.success is False
    assert "previously failed verification on this machine" in res_no_force.message
    assert "Use --force to override" in res_no_force.message

    # 3. Attempt install with --yes but force=False -> --yes does NOT imply force!
    res_yes_no_force = mgr.install_or_update(
        tool="ngspice",
        target_version="36",
        action_name="install",
        selected_functions=["analog_simulation"],
        yes=True,
        force=False,
    )
    assert res_yes_no_force.success is False
    assert "Use --force to override" in res_yes_no_force.message

    # 4. Attempt install with force=True, but confirmation refused (yes=False, user enters 'n')
    monkeypatch.setattr("builtins.input", lambda: "n")
    res_force_no_confirm = mgr.install_or_update(
        tool="ngspice",
        target_version="36",
        action_name="install",
        selected_functions=["analog_simulation"],
        yes=False,
        force=True,
    )
    assert res_force_no_confirm.success is False
    assert "Transaction aborted by user" in res_force_no_confirm.message

    # 5. Attempt install with force=True and yes=True -> Bypasses fingerprint block and commits!
    res_force_ok = mgr.install_or_update(
        tool="ngspice",
        target_version="36",
        action_name="install",
        selected_functions=["analog_simulation"],
        yes=True,
        force=True,
    )
    assert res_force_ok.success is True
    assert res_force_ok.state == TransactionState.COMMIT


def test_cli_parser_has_force_for_install_and_update() -> None:
    """Verify CLI parser accepts --force for install and update."""
    parser = build_parser()

    # install --force
    args_inst = parser.parse_args(["install", "ngspice", "--force"])
    assert args_inst.force is True

    # update --force
    args_upd = parser.parse_args(["update", "ngspice", "--force"])
    assert args_upd.force is True

    # update --all --force
    args_upd_all = parser.parse_args(["update", "--all", "--force"])
    assert args_upd_all.force is True


# ---------------------------------------------------------------------------
# 2. Tests for history --clear-failures
# ---------------------------------------------------------------------------

def test_clear_failures_db_operation(tmp_path: Path) -> None:
    """Verify clear_failures removes failed tests, failed envs, and failed actions."""
    db_file = tmp_path / "clear.db"
    init_db(db_file)

    # 1. Record an environment and failing test
    m = {
        "schema_version": 1,
        "os": "linux",
        "os_version": "22.04",
        "arch": "x86_64",
        "python": "3.10",
        "esim": "2.4",
        "tools": {"ngspice": "36"},
    }
    fp = generate_fingerprint(m)
    env_id = record_environment(m, readable_id="fail-env", label="failed", db_path=db_file)
    record_tests(
        env_id,
        {"ngspice": ToolSmokeResult("ngspice", [LevelResult("L1", "FAIL", "broken")], "UNHEALTHY")},
        db_path=db_file,
    )

    # 2. Record a failed action referencing the fingerprint
    record_action(
        action="install",
        tool="ngspice",
        outcome="FAILED",
        from_env=env_id,
        details={"failed_fingerprint": fp.full_hash},
        db_path=db_file,
    )

    assert has_failed_fingerprint(fp.full_hash, db_path=db_file) is True

    # 3. Clear failures
    deleted = clear_failures(db_path=db_file)
    assert deleted > 0

    # Fingerprint is no longer considered failed!
    assert has_failed_fingerprint(fp.full_hash, db_path=db_file) is False

    # Action table has the 'clear-failures' log
    actions = list_actions(db_path=db_file)
    assert len(actions) == 1
    assert actions[0]["action"] == "clear-failures"
    assert actions[0]["outcome"] == "SUCCESS"


def test_cli_history_clear_failures_interactive_and_yes(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Verify 'history --clear-failures' prompts unless --yes, and logs action."""
    db_file = tmp_path / "cli_clear.db"
    init_db(db_file)

    monkeypatch.setattr("esim_tm.db.get_default_db_path", lambda: db_file)
    monkeypatch.setattr("esim_tm.cli.clear_failures", lambda: clear_failures(db_path=db_file))

    # User enters 'n' -> cancelled
    monkeypatch.setattr("builtins.input", lambda: "n")
    stdout_cancel = StringIO()
    monkeypatch.setattr("sys.stdout", stdout_cancel)

    parser = build_parser()
    args_cancel = parser.parse_args(["history", "--clear-failures"])
    rc = cmd_history(args_cancel)
    assert rc == 0
    assert "Operation cancelled" in stdout_cancel.getvalue()

    # With --yes -> executes without prompt
    stdout_yes = StringIO()
    monkeypatch.setattr("sys.stdout", stdout_yes)

    args_yes = parser.parse_args(["history", "--clear-failures", "--yes"])
    rc_yes = cmd_history(args_yes)
    assert rc_yes == 0
    assert "Cleared" in stdout_yes.getvalue()


# ---------------------------------------------------------------------------
# 3. Tests for AptAdapter.remove and dependency tracking
# ---------------------------------------------------------------------------

def test_apt_adapter_remove_includes_pulled_dependencies() -> None:
    """Verify AptAdapter.remove removes both the package and pulled dependencies, never autoremove."""
    adapter = AptAdapter()

    # Test build_command with extra_packages
    cmd = adapter.build_command("remove", "ngspice", extra_packages=["libngspice0", "ngspice-doc"])
    assert "autoremove" not in cmd
    assert "remove" in cmd
    assert "ngspice" in cmd
    assert "libngspice0" in cmd
    assert "ngspice-doc" in cmd

    # Test simulate_install parser
    fake_sim_output = (
        "Reading package lists... Done\n"
        "Building dependency tree... Done\n"
        "The following NEW packages will be installed:\n"
        "  libngspice0 ngspice-doc tcl8.6\n"
        "0 upgraded, 3 newly installed, 0 to remove.\n"
    )
    # Monkeypatch _run_safe to return simulation output
    adapter._run_safe = lambda cmd, **kw: CommandResult(True, 0, fake_sim_output, cmd)  # type: ignore[method-assign]
    pulled = adapter.simulate_install("ngspice")
    assert pulled == ["libngspice0", "ngspice-doc", "tcl8.6"]

    # Test remove with tracked pulled packages in dry_run
    adapter._pulled_packages = {"ngspice": ["libngspice0", "ngspice-doc"]}
    res = adapter.remove("ngspice", dry_run=True)
    assert res.ok is True
    assert "ngspice libngspice0 ngspice-doc" in res.output
    assert "autoremove" not in " ".join(res.command)


def test_fresh_install_rollback_removes_whole_dependency_list(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Verify that rollback of fresh install removes the exact list of pulled packages."""
    from esim_tm import transaction

    db_file = tmp_path / "dep_rollback.db"
    adapter = MockDependencyAdapter(installed=False)

    def dynamic_discover(*args, **kwargs):
        v = "36" if "ngspice" in adapter._packages else "not-installed"
        stat = "FOUND" if "ngspice" in adapter._packages else "NOT_INSTALLED"
        p = "/bin/ngspice" if stat == "FOUND" else None
        return {
            "ngspice": DiscoveryResult("ngspice", stat, p, v, v, "which", []),
            "python": DiscoveryResult("python", "FOUND", "/usr/bin/python3", "3.10", "3.10", "which", []),
        }

    monkeypatch.setattr(transaction, "discover_all_tools", dynamic_discover)

    mgr = TransactionManager(adapter=adapter, db_path=db_file)

    # Fresh install of ngspice with simulated verification failure to trigger rollback
    res = mgr.install_or_update(
        tool="ngspice",
        target_version="36",
        action_name="install",
        selected_functions=["analog_simulation"],
        yes=True,
        simulate_failure=True,
    )

    assert res.success is False
    assert res.state == TransactionState.ROLLBACK
    assert res.rollback_status == "RESTORED"

    # Verify adapter removed the package AND all its pulled dependencies
    assert len(adapter.remove_calls) > 0
    last_remove = adapter.remove_calls[-1]
    assert "ngspice" in last_remove
    assert "ngspice-dep1" in last_remove
    assert "ngspice-dep2" in last_remove
    # ngspice and all its dependencies are gone from adapter
    assert "ngspice" not in adapter._packages
    assert "ngspice-dep1" not in adapter._packages
    assert "ngspice-dep2" not in adapter._packages


# ---------------------------------------------------------------------------
# 4. Tests for test isolation and data/compat.json integrity
# ---------------------------------------------------------------------------

def test_data_compat_json_untouched_during_suite(track_real_compat_json_integrity: Optional[str]) -> None:
    """Verify that the real data/compat.json has not been modified."""
    compat_path = Path("data/compat.json")
    assert compat_path.exists(), "data/compat.json must exist"
    current_hash = hashlib.sha256(compat_path.read_bytes()).hexdigest()
    assert current_hash == track_real_compat_json_integrity, (
        f"data/compat.json changed! Initial: {track_real_compat_json_integrity}, Current: {current_hash}"
    )


def test_autouse_fixture_prevents_writing_to_real_data_files() -> None:
    """Verify that calling default get_default_db_path, etc. points to isolated tmp_path."""
    from esim_tm.db import get_default_db_path
    from esim_tm.registry import get_default_registry_path
    from esim_tm.transaction import get_package_cache_dir

    db_p = get_default_db_path()
    reg_p = get_default_registry_path()
    cache_p = get_package_cache_dir({})

    # Ensure none of them point to the repo's real data/ directory
    assert "data" not in str(db_p) or "pytest" in str(db_p) or str(db_p).startswith(str(Path.cwd() / "data")) is False
    assert Path("data/compat.json").resolve() != reg_p.resolve()
    assert Path("data/history.db").resolve() != db_p.resolve()
    assert Path("data/cache").resolve() != cache_p.resolve()
