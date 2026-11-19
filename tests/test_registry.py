"""Tests for verified registry storage, lookup, and entry validation."""

from pathlib import Path
import pytest

from esim_tm.registry import add_verified, load_registry, lookup, save_registry


def get_sample_manifest() -> dict:
    """Return a clean sample environment manifest."""
    return {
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


def test_add_verified_refuses_empty_test_summary(tmp_path: Path) -> None:
    """Verify add_verified raises ValueError if test_summary is empty."""
    reg_path = tmp_path / "compat.json"
    manifest = get_sample_manifest()

    with pytest.raises(ValueError, match="test_summary cannot be empty"):
        add_verified(manifest=manifest, test_summary={}, path=reg_path)


def test_add_verified_refuses_failed_test_summary(tmp_path: Path) -> None:
    """Verify add_verified raises ValueError if any test level failed."""
    reg_path = tmp_path / "compat.json"
    manifest = get_sample_manifest()

    # Explicit failure status
    with pytest.raises(ValueError, match="Test failure detected"):
        add_verified(
            manifest=manifest,
            test_summary={"L1": "passed", "status": "failed"},
            path=reg_path,
        )

    # Boolean False failure
    with pytest.raises(ValueError, match="value is False"):
        add_verified(
            manifest=manifest,
            test_summary={"L1": True, "L2": False},
            path=reg_path,
        )

    # Failures count > 0
    with pytest.raises(ValueError, match="count is 1"):
        add_verified(
            manifest=manifest,
            test_summary={"passed": 5, "failures": 1},
            path=reg_path,
        )


def test_add_verified_refuses_manifest_with_paths(tmp_path: Path) -> None:
    """Verify add_verified refuses manifests containing filesystem paths."""
    reg_path = tmp_path / "compat.json"
    leaked_manifest = get_sample_manifest()
    leaked_manifest["tools"]["ngspice"] = "/usr/local/bin/ngspice"

    with pytest.raises(ValueError, match="appears to contain a filesystem path"):
        add_verified(
            manifest=leaked_manifest,
            test_summary={"status": "passed"},
            path=reg_path,
        )


def test_add_verified_success_and_lookup(tmp_path: Path) -> None:
    """Verify successful entry creation, atomic storage, and lookup by hash or short_id."""
    reg_path = tmp_path / "compat.json"
    manifest = get_sample_manifest()
    summary = {"L1": "passed", "L2": "passed", "status": "verified"}

    entry = add_verified(
        manifest=manifest,
        test_summary=summary,
        verified_by="maintainer",
        source="seed",
        path=reg_path,
    )

    assert entry["status"] == "verified"
    assert entry["verified_by"] == "maintainer"
    assert entry["source"] == "seed"
    assert len(entry["fingerprint"]) == 64
    assert len(entry["short_id"]) == 8

    # Lookup hit by full hash
    hit_full = lookup(entry["fingerprint"], registry_or_path=reg_path)
    assert hit_full is not None
    assert hit_full["fingerprint"] == entry["fingerprint"]

    # Lookup hit by short_id
    hit_short = lookup(entry["short_id"], registry_or_path=reg_path)
    assert hit_short is not None
    assert hit_short["short_id"] == entry["short_id"]

    # Lookup miss
    miss = lookup("nonexistent_hash", registry_or_path=reg_path)
    assert miss is None


def test_load_empty_or_missing_registry(tmp_path: Path) -> None:
    """Verify load_registry handles missing or empty file cleanly."""
    non_existent = tmp_path / "missing.json"
    assert load_registry(non_existent) == []

    empty_file = tmp_path / "empty.json"
    empty_file.write_text("   \n", encoding="utf-8")
    assert load_registry(empty_file) == []
