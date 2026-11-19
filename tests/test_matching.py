"""Tests for weighted nearest-match and diff calculation."""

import copy
import pytest

from esim_tm.matching import (
    calculate_diff_and_distance,
    calculate_version_mismatch,
    match_environment,
)


def get_base_manifest() -> dict:
    """Return base manifest for matching tests."""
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


def test_version_mismatch_rules() -> None:
    """Verify version mismatch scoring rules."""
    # Same version
    assert calculate_version_mismatch("36", "36") == 0.0
    assert calculate_version_mismatch("8.0", "8.0.4") == 0.0  # normalized minor match
    assert calculate_version_mismatch("not-installed", "not-installed") == 0.0

    # Same major, different minor -> 0.5
    assert calculate_version_mismatch("8.0", "8.1") == 0.5
    assert calculate_version_mismatch("3.0.0", "3.1.2") == 0.5

    # Different major -> 1.0
    assert calculate_version_mismatch("7.0", "8.0") == 1.0
    assert calculate_version_mismatch("35", "36") == 1.0

    # One side not-installed -> 1.0
    assert calculate_version_mismatch("not-installed", "8.0") == 1.0
    assert calculate_version_mismatch("8.0", "not-installed") == 1.0

    # Odd / unparseable unequal strings -> 1.0
    assert calculate_version_mismatch("odd_a", "odd_b") == 1.0


def test_empty_registry_gives_unknown_without_error() -> None:
    """Verify matching against empty registry returns UNKNOWN with distance 1.0."""
    manifest = get_base_manifest()
    result = match_environment(current_manifest=manifest, registry=[])

    assert result.status == "UNKNOWN"
    assert result.distance == 1.0
    assert result.entry is None
    assert result.diff == []
    assert "empty" in result.note.lower()


def test_exact_match_returns_zero_distance_and_no_diff() -> None:
    """Verify exact match returns status EXACT, distance 0.0, and empty diff list."""
    manifest = get_base_manifest()
    from esim_tm.fingerprint import generate_fingerprint

    fp = generate_fingerprint(manifest)
    entry = {
        "fingerprint": fp.full_hash,
        "short_id": fp.short_id,
        "manifest": manifest,
        "status": "verified",
    }

    result = match_environment(current_manifest=manifest, registry=[entry])
    assert result.status == "EXACT"
    assert result.distance == 0.0
    assert result.diff == []
    assert result.entry is not None


def test_tool_irrelevant_to_selected_functions_is_ignored() -> None:
    """Verify tools with 0 relevance to selected functions are marked ignored and do not affect distance."""
    current = get_base_manifest()
    candidate = copy.deepcopy(current)
    # ghdl has relevance 0 in pcb_design (pcb_design only uses kicad 0.9 and python 0.1)
    candidate["tools"]["ghdl"] = "2.0"  # Different major!

    dist, diff_items = calculate_diff_and_distance(
        current=current,
        candidate=candidate,
        selected_functions=["pcb_design"],
    )

    ghdl_diff = next(d for d in diff_items if d.field == "ghdl")
    assert ghdl_diff.ignored is True
    assert ghdl_diff.weight == 0.0
    # Since only ghdl changed and ghdl is ignored, total distance must be 0.0
    assert dist == 0.0


def test_function_aware_matching_picks_different_closest_entry() -> None:
    """Verify nearest-match picks a different closest entry when selected functions change."""
    current = get_base_manifest()

    # Candidate A: KiCad is identical (8.0), but GHDL is completely missing (mismatch 1.0)
    cand_a_manifest = copy.deepcopy(current)
    cand_a_manifest["tools"]["ghdl"] = "not-installed"
    entry_a = {
        "fingerprint": "hash_a" * 16,
        "short_id": "short_a1",
        "manifest": cand_a_manifest,
        "status": "verified",
    }

    # Candidate B: GHDL is identical (3.0), but KiCad is completely missing (mismatch 1.0)
    cand_b_manifest = copy.deepcopy(current)
    cand_b_manifest["tools"]["kicad"] = "not-installed"
    entry_b = {
        "fingerprint": "hash_b" * 16,
        "short_id": "short_b2",
        "manifest": cand_b_manifest,
        "status": "verified",
    }

    registry = [entry_a, entry_b]

    # When user selects 'pcb_design' (KiCad heavy 0.9, GHDL irrelevant 0.0):
    # Candidate A has exact KiCad -> distance should be 0.0. Candidate A must win!
    match_pcb = match_environment(
        current_manifest=current,
        registry=registry,
        selected_functions=["pcb_design"],
    )
    assert match_pcb.entry["short_id"] == "short_a1"
    assert match_pcb.distance == 0.0

    # When user selects 'digital_simulation' (GHDL heavy 0.4, KiCad irrelevant 0.0):
    # Candidate B has exact GHDL -> Candidate B must win!
    match_digital = match_environment(
        current_manifest=current,
        registry=registry,
        selected_functions=["digital_simulation"],
    )
    assert match_digital.entry["short_id"] == "short_b2"
    assert match_digital.distance == 0.0


def test_tie_breaking_deterministic() -> None:
    """Verify tie-breaking is deterministic using (distance, short_id)."""
    current = get_base_manifest()

    # Two candidates with identical distance
    cand1 = copy.deepcopy(current)
    cand1["os_version"] = "20.04"  # different minor/major
    entry_z = {
        "fingerprint": "z" * 64,
        "short_id": "z_id_999",
        "manifest": cand1,
        "status": "verified",
    }

    entry_a = {
        "fingerprint": "a" * 64,
        "short_id": "a_id_111",
        "manifest": cand1,
        "status": "verified",
    }

    # Order entry_z first
    registry = [entry_z, entry_a]
    match1 = match_environment(current_manifest=current, registry=registry)
    # Tie-breaking by short_id: 'a_id_111' < 'z_id_999'
    assert match1.entry["short_id"] == "a_id_111"

    # Order entry_a first, result must be identical
    registry = [entry_a, entry_z]
    match2 = match_environment(current_manifest=current, registry=registry)
    assert match2.entry["short_id"] == "a_id_111"
