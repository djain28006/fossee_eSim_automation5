"""Tests for SQLite database schema, history tracking, and failure detection."""

from pathlib import Path
import pytest

from esim_tm.db import (
    get_environment,
    get_last_good,
    get_meta,
    has_failed_fingerprint,
    init_db,
    list_history,
    record_action,
    record_environment,
    record_install,
    record_tests,
    set_meta,
)
from esim_tm.fingerprint import generate_fingerprint
from esim_tm.smoke.base import LevelResult, ToolSmokeResult


def get_clean_manifest() -> dict:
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
            "python": "3.10",
        },
    }


def test_init_db_creates_tables_and_schema_version(tmp_path: Path) -> None:
    """Verify init_db initializes the database with schema_version in meta."""
    db_file = tmp_path / "test_history.db"
    init_db(db_file)

    assert db_file.exists()
    ver = get_meta("schema_version", db_path=db_file)
    assert ver == "1"


def test_record_environment_and_privacy_validation(tmp_path: Path) -> None:
    """Verify manifest privacy is enforced when recording environments."""
    db_file = tmp_path / "test_history.db"
    manifest = get_clean_manifest()

    env_id = record_environment(manifest, readable_id="env-sample", label="good", db_path=db_file)
    assert env_id == 1

    rec = get_environment(env_id, db_path=db_file)
    assert rec is not None
    assert rec["readable_id"] == "env-sample"
    assert rec["manifest"]["tools"]["ngspice"] == "36"

    # Leak path in manifest -> must raise ValueError
    leaked = get_clean_manifest()
    leaked["tools"]["ngspice"] = "/usr/bin/ngspice"
    with pytest.raises(ValueError, match="appears to contain a filesystem path"):
        record_environment(leaked, readable_id="leaked", db_path=db_file)


def test_record_tests_and_has_failed_fingerprint(tmp_path: Path) -> None:
    """Verify failed test recordings mark a fingerprint as failed."""
    db_file = tmp_path / "test_history.db"
    manifest = get_clean_manifest()
    fp = generate_fingerprint(manifest)

    # Initially not failed
    assert has_failed_fingerprint(fp.full_hash, db_path=db_file) is False

    env_id = record_environment(manifest, readable_id="env-fail", db_path=db_file)

    failed_smoke = {
        "ngspice": ToolSmokeResult(
            tool="ngspice",
            levels=[LevelResult("L1", "FAIL", "Missing binary")],
            overall="UNHEALTHY",
        )
    }
    record_tests(env_id, failed_smoke, db_path=db_file)

    # Now fingerprint is detected as previously failed
    assert has_failed_fingerprint(fp.full_hash, db_path=db_file) is True
    assert has_failed_fingerprint(fp.short_id, db_path=db_file) is True


def test_actions_and_get_last_good(tmp_path: Path) -> None:
    """Verify operational action recording and retrieval of last known good environment."""
    db_file = tmp_path / "test_history.db"
    manifest1 = get_clean_manifest()
    env1 = record_environment(manifest1, readable_id="good-1", label="verified", db_path=db_file)

    manifest2 = get_clean_manifest()
    manifest2["tools"]["ngspice"] = "42"
    env2 = record_environment(manifest2, readable_id="bad-2", label="failed", db_path=db_file)
    record_tests(
        env2,
        {"ngspice": ToolSmokeResult("ngspice", [LevelResult("L1", "FAIL", "failed")], "UNHEALTHY")},
        db_path=db_file,
    )

    action_id = record_action(
        action="install",
        tool="ngspice",
        outcome="FAILED",
        from_env=env1,
        to_env=env2,
        details={"reason": "smoke test failed"},
        db_path=db_file,
    )
    assert action_id > 0

    # Last good should point to env1
    last_good = get_last_good(db_path=db_file)
    assert last_good is not None
    assert last_good["id"] == env1


def test_list_history(tmp_path: Path) -> None:
    """Verify list_history returns records in descending order with limit."""
    db_file = tmp_path / "test_history.db"
    for i in range(5):
        m = get_clean_manifest()
        m["tools"]["python"] = f"3.{i}"
        record_environment(m, readable_id=f"env-{i}", db_path=db_file)

    history = list_history(limit=3, db_path=db_file)
    assert len(history) == 3
    assert history[0]["id"] == 5
    assert history[1]["id"] == 4
    assert history[2]["id"] == 3
