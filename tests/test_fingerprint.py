"""Tests for environment manifest fingerprinting."""

from esim_tm.fingerprint import generate_fingerprint, to_canonical_json


def test_fingerprint_identical_different_key_order() -> None:
    """Verify fingerprint is identical for the same manifest regardless of key order."""
    manifest1 = {
        "schema_version": 1,
        "os": "linux",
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

    manifest2 = {
        "tools": {
            "verilator": "not-installed",
            "python": "3.10",
            "kicad": "8.0",
            "ghdl": "3.0",
            "ngspice": "36",
        },
        "esim": "2.4",
        "python": "3.10",
        "arch": "x86_64",
        "os_version": "22.04",
        "os": "linux",
        "schema_version": 1,
    }

    fp1 = generate_fingerprint(manifest1)
    fp2 = generate_fingerprint(manifest2)

    assert fp1.full_hash == fp2.full_hash
    assert fp1.short_id == fp2.short_id
    assert fp1.readable_id == fp2.readable_id
    assert fp1.canonical_json == fp2.canonical_json


def test_fingerprint_changes_on_tool_version_change() -> None:
    """Verify fingerprint changes when any tool version changes."""
    base_manifest = {
        "schema_version": 1,
        "os": "linux",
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

    modified_manifest = {
        "schema_version": 1,
        "os": "linux",
        "os_version": "22.04",
        "arch": "x86_64",
        "python": "3.10",
        "esim": "2.4",
        "tools": {
            "ngspice": "38",  # Changed from 36
            "kicad": "8.0",
            "ghdl": "3.0",
            "verilator": "not-installed",
            "python": "3.10",
        },
    }

    fp_base = generate_fingerprint(base_manifest)
    fp_mod = generate_fingerprint(modified_manifest)

    assert fp_base.full_hash != fp_mod.full_hash
    assert fp_base.short_id != fp_mod.short_id
    assert "ngspice36" in fp_base.readable_id
    assert "ngspice38" in fp_mod.readable_id


def test_fingerprint_unpacking_and_short_id() -> None:
    """Verify short_id is first 8 characters and result can be unpacked as 3-tuple."""
    manifest = {
        "schema_version": 1,
        "os": "windows",
        "os_version": "10",
        "arch": "amd64",
        "python": "3.10",
        "esim": "unknown",
        "tools": {
            "ngspice": "not-installed",
            "kicad": "not-installed",
        },
    }

    full_hash, short_id, readable_id = generate_fingerprint(manifest)

    assert len(full_hash) == 64
    assert len(short_id) == 8
    assert short_id == full_hash[:8]
    assert readable_id.startswith("esim-unknown")


def test_canonical_json_formatting() -> None:
    """Verify canonical JSON has no extra spaces and sorts keys."""
    data = {"b": 2, "a": 1}
    canonical = to_canonical_json(data)
    assert canonical == '{"a":1,"b":2}'
