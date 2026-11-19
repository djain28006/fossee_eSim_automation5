"""Tests for package manager adapters and OS factory selection."""

from pathlib import Path
import platform
import pytest

from esim_tm.adapters import select_adapter
from esim_tm.adapters.apt import AptAdapter
from esim_tm.adapters.brew import BrewAdapter
from esim_tm.adapters.choco import ChocoAdapter


def test_select_adapter_detects_platform(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify select_adapter returns appropriate adapter for each OS."""
    monkeypatch.setattr(platform, "system", lambda: "Linux")
    ad_linux = select_adapter()
    assert isinstance(ad_linux, AptAdapter)
    assert ad_linux.name == "apt"

    monkeypatch.setattr(platform, "system", lambda: "Windows")
    ad_win = select_adapter()
    assert isinstance(ad_win, ChocoAdapter)
    assert ad_win.name == "choco"

    monkeypatch.setattr(platform, "system", lambda: "Darwin")
    ad_mac = select_adapter()
    assert isinstance(ad_mac, BrewAdapter)
    assert ad_mac.name == "brew"


def test_apt_build_command() -> None:
    """Verify apt adapter command construction without executing."""
    apt = AptAdapter()

    # install command
    cmd_install = apt.build_command("install", "ngspice", version="36")
    assert "apt-get" in cmd_install
    assert "install" in cmd_install
    assert "-y" in cmd_install
    assert "ngspice=36" in cmd_install

    # remove command
    cmd_remove = apt.build_command("remove", "ngspice")
    assert "apt-get" in cmd_remove
    assert "remove" in cmd_remove
    assert "ngspice" in cmd_remove

    # hold command
    cmd_hold = apt.build_command("hold", "ngspice")
    assert "apt-mark" in cmd_hold
    assert "hold" in cmd_hold
    assert "ngspice" in cmd_hold

    # download command (no sudo even if not root)
    cmd_dl = apt.build_command("download", "ngspice", version="36")
    assert cmd_dl == ["apt-get", "download", "ngspice=36"]
    assert "sudo" not in cmd_dl

    # install_from_file
    cmd_file = apt.build_command("install_from_file", "", path="/tmp/ngspice.deb")
    assert "dpkg" in cmd_file
    assert "-i" in cmd_file
    assert "/tmp/ngspice.deb" in cmd_file


def test_apt_dry_run_executes_nothing() -> None:
    """Verify dry_run returns CommandResult with ok=True without running subprocess."""
    apt = AptAdapter()
    res = apt.install("ngspice", version="36", dry_run=True)
    assert res.ok is True
    assert res.returncode == 0
    assert "[dry-run]" in res.output
    assert "apt-get install -y ngspice=36" in res.output


def test_choco_and_brew_command_builders_and_dry_run() -> None:
    """Verify partial Choco and Brew adapters build commands and execute dry-run."""
    choco = ChocoAdapter()
    choco_cmd = choco.build_command("install", "kicad", version="8.0.0")
    assert choco_cmd == ["choco", "install", "kicad", "-y", "--version=8.0.0"]

    res_choco = choco.install("kicad", version="8.0.0", dry_run=True)
    assert res_choco.ok is True
    assert "[dry-run]" in res_choco.output

    # Real execution must report not implemented in prototype
    res_choco_real = choco.install("kicad", version="8.0.0", dry_run=False)
    assert res_choco_real.ok is False
    assert "not implemented" in res_choco_real.output

    brew = BrewAdapter()
    brew_cmd = brew.build_command("install", "ghdl")
    assert brew_cmd == ["brew", "install", "ghdl"]

    res_brew = brew.install("ghdl", dry_run=True)
    assert res_brew.ok is True
    assert "[dry-run]" in res_brew.output

    res_brew_real = brew.install("ghdl", dry_run=False)
    assert res_brew_real.ok is False
    assert "not implemented" in res_brew_real.output
