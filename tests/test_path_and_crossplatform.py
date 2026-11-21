"""Tests for safe PATH management, configuration validation, and cross-platform adapters."""

import json
import os
from pathlib import Path
import sys
import tempfile
import pytest

from esim_tm.adapters.brew import BrewAdapter
from esim_tm.adapters.choco import ChocoAdapter
from esim_tm.cli import main
from esim_tm.path_mgr import (
    PathEntry,
    add_path_entry,
    backup_path,
    generate_export_snippet,
    get_current_path_entries,
    inspect_path,
    is_critical_directory,
    remove_path_entry,
    restore_path,
    validate_override_config,
)


def test_get_current_path_entries(monkeypatch: pytest.MonkeyPatch) -> None:
    sep = os.pathsep
    test_path = f"/bin{sep}/usr/bin{sep}/usr/local/bin"
    monkeypatch.setenv("PATH", test_path)
    entries = get_current_path_entries()
    assert len(entries) == 3
    assert entries[0] == "/bin"
    assert entries[1] == "/usr/bin"
    assert entries[2] == "/usr/local/bin"


def test_is_critical_directory() -> None:
    if sys.platform == "win32":
        assert is_critical_directory("C:\\Windows") is True
        assert is_critical_directory("C:\\Windows\\System32") is True
        assert is_critical_directory("C:\\CustomEDA\\bin") is False
    else:
        assert is_critical_directory("/usr/bin") is True
        assert is_critical_directory("/bin") is True
        assert is_critical_directory("/home/user/eda/bin") is False


def test_add_path_entry_prepend_and_append(monkeypatch: pytest.MonkeyPatch) -> None:
    with tempfile.TemporaryDirectory() as tmp1, tempfile.TemporaryDirectory() as tmp2:
        monkeypatch.setenv("PATH", tmp1)

        # Prepend tmp2
        ok, msg, resulting = add_path_entry(tmp2, prepend=True, dry_run=False, session_only=True)
        assert ok is True
        assert "Successfully" in msg
        assert resulting[0] == tmp2
        assert resulting[1] == tmp1
        assert os.environ["PATH"] == os.pathsep.join([tmp2, tmp1])

        # Duplicate check
        ok_dup, msg_dup, _ = add_path_entry(tmp2, prepend=True, dry_run=False, session_only=True)
        assert ok_dup is False
        assert "already present" in msg_dup


def test_add_path_entry_rejects_nonexistent_dir() -> None:
    ok, msg, _ = add_path_entry("/nonexistent/directory/12345", dry_run=True)
    assert ok is False
    assert "does not exist" in msg


def test_add_path_entry_dry_run_does_not_mutate(monkeypatch: pytest.MonkeyPatch) -> None:
    with tempfile.TemporaryDirectory() as tmp1, tempfile.TemporaryDirectory() as tmp2:
        monkeypatch.setenv("PATH", tmp1)
        ok, msg, resulting = add_path_entry(tmp2, dry_run=True)
        assert ok is True
        assert "[dry-run]" in msg
        assert os.environ["PATH"] == tmp1  # Unchanged


def test_remove_path_entry(monkeypatch: pytest.MonkeyPatch) -> None:
    with tempfile.TemporaryDirectory() as tmp1, tempfile.TemporaryDirectory() as tmp2:
        monkeypatch.setenv("PATH", os.pathsep.join([tmp1, tmp2]))

        # Remove tmp1
        ok, msg, resulting = remove_path_entry(tmp1, dry_run=False, session_only=True)
        assert ok is True
        assert "Successfully removed" in msg
        assert resulting == [tmp2]
        assert os.environ["PATH"] == tmp2

        # Remove non-existent
        ok_no, msg_no, _ = remove_path_entry("/not/in/path")
        assert ok_no is False
        assert "not found in PATH" in msg_no


def test_remove_critical_directory_protection(monkeypatch: pytest.MonkeyPatch) -> None:
    crit = "C:\\Windows\\System32" if sys.platform == "win32" else "/usr/bin"
    monkeypatch.setenv("PATH", crit)
    ok, msg, _ = remove_path_entry(crit, dry_run=False)
    assert ok is False
    assert "critical system directory" in msg


def test_generate_export_snippet() -> None:
    entries = ["/usr/bin", "/opt/eda/bin"]
    snip_sh = generate_export_snippet(entries, shell="sh")
    assert snip_sh.startswith('export PATH="')
    assert "/usr/bin" in snip_sh

    snip_ps1 = generate_export_snippet(entries, shell="ps1")
    assert snip_ps1.startswith('$env:PATH = "')

    snip_cmd = generate_export_snippet(entries, shell="cmd")
    assert snip_cmd.startswith("set PATH=")


def test_backup_and_restore_path(monkeypatch: pytest.MonkeyPatch) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        b_file = Path(tmp) / "backup.json"
        monkeypatch.setenv("PATH", "/initial/test/path")

        # Backup
        ok, msg = backup_path(b_file)
        assert ok is True
        assert b_file.is_file()

        # Mutate
        monkeypatch.setenv("PATH", "/mutated/path")
        assert os.environ["PATH"] == "/mutated/path"

        # Restore dry-run
        ok_dr, msg_dr = restore_path(b_file, dry_run=True)
        assert ok_dr is True
        assert "[dry-run]" in msg_dr
        assert os.environ["PATH"] == "/mutated/path"

        # Real restore
        ok_res, msg_res = restore_path(b_file, dry_run=False)
        assert ok_res is True
        assert os.environ["PATH"] == "/initial/test/path"


def test_validate_override_config_missing_file() -> None:
    res = validate_override_config("/nonexistent/file/esim-tm.toml")
    assert res.is_valid is True
    assert res.exists is False
    assert len(res.warnings) >= 1


def test_validate_override_config_valid_and_invalid(monkeypatch: pytest.MonkeyPatch) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        f_valid = Path(tmp) / "valid.toml"
        f_valid.write_text('[tools.ngspice]\npath = "C:/Windows/System32/cmd.exe"\n', encoding="utf-8")
        res_v = validate_override_config(f_valid)
        assert res_v.is_valid is True
        assert "ngspice" in res_v.tools_checked

        f_invalid_path = Path(tmp) / "invalid_path.toml"
        f_invalid_path.write_text('[tools.kicad]\npath = "/missing/dir/kicad.exe"\n', encoding="utf-8")
        res_inv = validate_override_config(f_invalid_path)
        assert res_inv.is_valid is True
        assert any("does not exist" in w for w in res_inv.warnings)


def test_choco_adapter_enhanced_commands() -> None:
    choco = ChocoAdapter()
    assert choco.name == "choco"

    # search command
    cmd_s = choco.build_command("search", "kicad")
    assert cmd_s == ["choco", "search", "kicad", "--exact"]

    # info command
    cmd_i = choco.build_command("info", "kicad")
    assert cmd_i == ["choco", "info", "kicad", "--exact"]

    # upgrade command
    cmd_u = choco.build_command("upgrade", "ngspice", version="38")
    assert cmd_u == ["choco", "upgrade", "ngspice", "-y", "--version=38"]


def test_brew_adapter_enhanced_commands() -> None:
    brew = BrewAdapter()
    assert brew.name == "brew"

    # search command
    cmd_s = brew.build_command("search", "ghdl")
    assert cmd_s == ["brew", "search", "ghdl"]

    # info command
    cmd_i = brew.build_command("info", "ghdl")
    assert cmd_i == ["brew", "info", "ghdl"]

    # upgrade command
    cmd_u = brew.build_command("upgrade", "verilator", version="4.228")
    assert cmd_u == ["brew", "upgrade", "verilator@4.228"]


def test_cli_path_and_config_subcommands(capsys: pytest.CaptureFixture) -> None:
    # Test path list
    rc = main(["path", "list"])
    assert rc == 0
    captured = capsys.readouterr()
    assert "PATH ENTRY" in captured.out

    # Test path export JSON
    rc = main(["path", "export", "--shell", "sh", "--json"])
    assert rc == 0
    out_json = json.loads(capsys.readouterr().out)
    assert out_json["shell"] == "sh"
    assert "export PATH=" in out_json["snippet"]

    # Test config validate JSON
    rc = main(["config", "validate", "--json"])
    assert rc == 0
    cfg_json = json.loads(capsys.readouterr().out)
    assert "is_valid" in cfg_json
