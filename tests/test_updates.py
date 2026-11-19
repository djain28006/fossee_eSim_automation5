"""Tests for update checker: pre-flight compatibility, impact sorting, and throttling."""

from pathlib import Path
from typing import Any, Optional
import pytest

from esim_tm.adapters.base import CommandResult, PackageAdapter
from esim_tm.db import record_action, record_environment
from esim_tm.discovery import DiscoveryResult
from esim_tm.fingerprint import generate_fingerprint
from esim_tm.registry import add_verified
from esim_tm.updates import check_updates, render_update_box


class FakeAdapter(PackageAdapter):
    """Test fake for package manager adapter."""

    def __init__(
        self,
        installed: Optional[dict[str, str]] = None,
        candidates: Optional[dict[str, str]] = None,
    ) -> None:
        self._installed = installed or {}
        self._candidates = candidates or {}

    @property
    def name(self) -> str:
        return "apt"

    def is_available(self) -> bool:
        return True

    def installed_version(self, pkg: str) -> Optional[str]:
        return self._installed.get(pkg)

    def candidate_version(self, pkg: str) -> Optional[str]:
        return self._candidates.get(pkg)

    def available_versions(self, pkg: str) -> list[str]:
        c = self._candidates.get(pkg)
        return [c] if c else []

    def install(
        self, pkg: str, version: Optional[str] = None, dry_run: bool = False
    ) -> CommandResult:
        return CommandResult(True, 0, "fake install ok", ["fake", "install", pkg])

    def remove(self, pkg: str, dry_run: bool = False) -> CommandResult:
        return CommandResult(True, 0, "fake remove ok", ["fake", "remove", pkg])

    def hold(self, pkg: str, dry_run: bool = False) -> CommandResult:
        return CommandResult(True, 0, "fake hold ok", ["fake", "hold", pkg])

    def download(
        self, pkg: str, version: Optional[str] = None, dest_dir: Path | str = "."
    ) -> Optional[str]:
        return None

    def install_from_file(self, path: Path | str, dry_run: bool = False) -> CommandResult:
        return CommandResult(True, 0, "fake install-file ok", ["fake", "install-file", str(path)])

    def build_command(
        self, action: str, pkg: str, version: Optional[str] = None, **kwargs: Any
    ) -> list[str]:
        return ["apt-get", action, pkg]


@pytest.fixture
def mock_discovery(monkeypatch: pytest.MonkeyPatch) -> None:
    """Mock discovery_all_tools to return reproducible tools."""
    from esim_tm import updates

    tools = {
        "ngspice": DiscoveryResult("ngspice", "FOUND", "/usr/bin/ngspice", "36", "36", "which", []),
        "kicad": DiscoveryResult("kicad", "FOUND", "/usr/bin/kicad-cli", "8.0", "8.0", "which", []),
    }
    monkeypatch.setattr(updates, "discover_all_tools", lambda *args, **kwargs: tools)


def test_check_updates_flow_and_compatibility(
    mock_discovery: None, tmp_path: Path
) -> None:
    """Verify check_updates classifies compatibility into VERIFIED_COMPATIBLE, NOT_YET_VERIFIED, and PREVIOUSLY_FAILED_HERE."""
    db_file = tmp_path / "updates.db"
    reg_file = tmp_path / "compat.json"
    reg_file.write_text("[]", encoding="utf-8")

    # ngspice has upgrade 36 -> 42
    # kicad has upgrade 8.0 -> 8.1
    adapter = FakeAdapter(
        installed={"ngspice": "36", "kicad": "8.0"},
        candidates={"ngspice": "42", "kicad": "8.1"},
    )

    # 1. Initially without registry -> NOT_YET_VERIFIED
    res1 = check_updates(
        adapter=adapter,
        force=True,
        registry_path=reg_file,
        db_path=db_file,
        selected_functions=["analog_simulation"],
    )
    assert len(res1.updates) >= 1
    ng_up = next(u for u in res1.updates if u.tool == "ngspice")
    assert ng_up.compatibility == "NOT_YET_VERIFIED"
    assert ng_up.refuse is False

    # 2. Add verified entry matching the proposed ngspice 42 manifest
    proposed_manifest = ng_up.proposed_manifest
    add_verified(
        manifest=proposed_manifest,
        test_summary={"L1": "PASS", "L2": "PASS", "L3": "PASS", "status": "verified"},
        path=reg_file,
    )

    res2 = check_updates(
        adapter=adapter,
        force=True,
        registry_path=reg_file,
        db_path=db_file,
        selected_functions=["analog_simulation"],
    )
    ng_up2 = next(u for u in res2.updates if u.tool == "ngspice")
    assert ng_up2.compatibility == "VERIFIED_COMPATIBLE"

    # 3. Simulate failure in DB for proposed fingerprint -> PREVIOUSLY_FAILED_HERE
    record_action(
        action="update",
        tool="ngspice",
        outcome="FAILED",
        details={"failed_fingerprint": ng_up.proposed_fingerprint},
        db_path=db_file,
    )

    from esim_tm.db import set_meta
    set_meta("last_check_ts", "", db_path=db_file)

    res3 = check_updates(
        adapter=adapter,
        force=False,
        registry_path=reg_file,
        db_path=db_file,
        selected_functions=["analog_simulation"],
    )
    ng_up3 = next(u for u in res3.updates if u.tool == "ngspice")
    assert ng_up3.compatibility == "PREVIOUSLY_FAILED_HERE"
    assert ng_up3.refuse is True

    # With --force: refuse is False
    res3_force = check_updates(
        adapter=adapter,
        force=True,
        registry_path=reg_file,
        db_path=db_file,
        selected_functions=["analog_simulation"],
    )
    ng_up3_f = next(u for u in res3_force.updates if u.tool == "ngspice")
    assert ng_up3_f.refuse is False


def test_updates_throttling_and_impact_sorting(
    mock_discovery: None, tmp_path: Path
) -> None:
    """Verify throttling is respected unless force, and updates are sorted by highest impact."""
    db_file = tmp_path / "throttle.db"
    reg_file = tmp_path / "compat.json"
    reg_file.write_text("[]", encoding="utf-8")

    adapter = FakeAdapter(
        installed={"ngspice": "36", "kicad": "8.0"},
        candidates={"ngspice": "42", "kicad": "8.1"},
    )

    # First run without force: executes
    res1 = check_updates(
        adapter=adapter,
        force=False,
        registry_path=reg_file,
        db_path=db_file,
        selected_functions=["analog_simulation"],
    )
    assert res1.throttled is False
    assert len(res1.updates) == 2

    # In analog_simulation: ngspice weight is 0.5, kicad weight is 0.3
    # ngspice must be sorted first
    assert res1.updates[0].tool == "ngspice"
    assert res1.updates[1].tool == "kicad"

    # Second immediate run without force: throttled
    res2 = check_updates(
        adapter=adapter,
        force=False,
        registry_path=reg_file,
        db_path=db_file,
        selected_functions=["analog_simulation"],
    )
    assert res2.throttled is True
    assert len(res2.updates) == 0

    # With --force: runs immediately
    res3 = check_updates(
        adapter=adapter,
        force=True,
        registry_path=reg_file,
        db_path=db_file,
        selected_functions=["analog_simulation"],
    )
    assert res3.throttled is False
    assert len(res3.updates) == 2

    box_text = render_update_box(res3.updates[0])
    assert "UPDATE AVAILABLE" in box_text
    assert "ngspice: 36 -> 42" in box_text
