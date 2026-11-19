"""Pytest configuration and fixtures for test isolation and data integrity."""

import hashlib
from pathlib import Path
import pytest


@pytest.fixture(scope="session", autouse=True)
def track_real_compat_json_integrity():
    """Session fixture that records data/compat.json hash before and after test suite."""
    compat_path = Path("data/compat.json")
    if compat_path.exists():
        initial_hash = hashlib.sha256(compat_path.read_bytes()).hexdigest()
    else:
        initial_hash = None

    yield initial_hash

    if compat_path.exists():
        final_hash = hashlib.sha256(compat_path.read_bytes()).hexdigest()
    else:
        final_hash = None

    assert initial_hash == final_hash, (
        f"data/compat.json was modified during the test suite! "
        f"Initial SHA-256: {initial_hash}, Final SHA-256: {final_hash}"
    )


@pytest.fixture(autouse=True)
def isolate_test_data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Autouse fixture ensuring no test reads or writes real data/compat.json, data/history.db, or data/cache."""
    # 1. Registry isolation
    tmp_reg = tmp_path / "compat.json"
    tmp_reg.write_text("[]", encoding="utf-8")
    monkeypatch.setattr("esim_tm.registry.DEFAULT_REGISTRY_REL_PATH", tmp_reg)
    monkeypatch.setattr("esim_tm.registry.get_default_registry_path", lambda: tmp_reg)

    # 2. History DB isolation
    tmp_db = tmp_path / "history.db"
    monkeypatch.setattr("esim_tm.db.get_default_db_path", lambda: tmp_db)

    # 3. Cache directory isolation
    tmp_cache = tmp_path / "cache"
    tmp_cache.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr("esim_tm.transaction.get_package_cache_dir", lambda settings=None: tmp_cache)

    # 4. Patch load_settings so any calls default to tmp locations
    from esim_tm import config

    orig_load_settings = config.load_settings

    def patched_load_settings(config_dir=None):
        s = orig_load_settings(config_dir)
        s["history_db"] = str(tmp_db)
        s["package_cache_dir"] = str(tmp_cache)
        return s

    monkeypatch.setattr("esim_tm.config.load_settings", patched_load_settings)
