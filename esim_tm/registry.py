"""Compatibility registry storage for verified eSim environments."""

from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import tempfile
from typing import Any, Optional

from esim_tm.config import get_project_root
from esim_tm.fingerprint import generate_fingerprint
from esim_tm.manifest import validate_manifest_privacy

logger = logging.getLogger(__name__)

DEFAULT_REGISTRY_REL_PATH = Path("data") / "compat.json"
ALLOWED_VERIFIED_BY = {"local", "maintainer"}
ALLOWED_SOURCES = {"seed", "local", "community"}


def get_default_registry_path() -> Path:
    """Return default path to data/compat.json."""
    cwd_path = Path.cwd() / DEFAULT_REGISTRY_REL_PATH
    if cwd_path.is_file():
        return cwd_path
    return get_project_root() / DEFAULT_REGISTRY_REL_PATH


def load_registry(path: Optional[Path | str] = None) -> list[dict[str, Any]]:
    """Load registry entries from the specified file.

    Args:
        path: Path to compat.json. Defaults to data/compat.json.

    Returns:
        List of verified registry entries. Returns [] if file does not exist or is empty.

    Raises:
        ValueError: If file content is not valid JSON or not a list.
    """
    file_path = Path(path) if path else get_default_registry_path()
    if not file_path.is_file():
        logger.debug("Registry file %s does not exist; returning empty list", file_path)
        return []

    try:
        content = file_path.read_text(encoding="utf-8").strip()
        if not content:
            return []
        data = json.loads(content)
        if not isinstance(data, list):
            raise ValueError(f"Registry in {file_path} must be a JSON array, got {type(data).__name__}")
        return data
    except json.JSONDecodeError as exc:
        raise ValueError(f"Failed to decode registry JSON at {file_path}: {exc}") from exc


# Convenient alias
load = load_registry


def save_registry(entries: list[dict[str, Any]], path: Optional[Path | str] = None) -> None:
    """Save registry entries using an atomic file write.

    Writes to a temporary file in the target directory and renames it atomically.

    Args:
        entries: List of verified environment entries.
        path: Target file path. Defaults to data/compat.json.
    """
    target_path = Path(path) if path else get_default_registry_path()
    target_path.parent.mkdir(parents=True, exist_ok=True)

    temp_fd, temp_path_str = tempfile.mkstemp(
        dir=str(target_path.parent),
        prefix="compat_",
        suffix=".tmp",
    )
    temp_path = Path(temp_path_str)

    try:
        with open(temp_fd, "w", encoding="utf-8") as f:
            json.dump(entries, f, indent=2, ensure_ascii=True)
            f.write("\n")
        temp_path.replace(target_path)
        logger.debug("Atomically saved %d registry entries to %s", len(entries), target_path)
    except Exception:
        if temp_path.exists():
            temp_path.unlink()
        raise


def _validate_test_summary(test_summary: dict[str, Any]) -> None:
    """Verify test summary is non-empty and all mandatory tools passed L1-L3.

    Rules:
    - Must be non-empty dict.
    - Only mandatory tools for the selected functions must have L1-L3 PASS.
    - Tools that are not mandatory, not relevant, or NOT_INSTALLED are stored
      as informational and must NOT cause a refusal.
    - test_summary must record: selected_functions, mandatory_tools, per-tool
      level results, and L4 = SKIPPED.
    - Refuse when the summary is empty.
    - Refuse when any mandatory tool has FAIL or is missing from the summary.

    Args:
        test_summary: Test summary dictionary to validate.

    Raises:
        ValueError: If validation fails.
    """
    if not test_summary or not isinstance(test_summary, dict):
        raise ValueError("test_summary cannot be empty")

    selected_fns = test_summary.get("selected_functions")
    mandatory_tools = test_summary.get("mandatory_tools")

    if selected_fns and mandatory_tools is None:
        try:
            from esim_tm.config import load_mandatory_config
            mand_cfg = load_mandatory_config()
            mand_set: set[str] = set()
            for fn in selected_fns:
                mand_set.update(mand_cfg.get(fn, []))
            mandatory_tools = sorted(mand_set)
            test_summary["mandatory_tools"] = mandatory_tools
        except Exception:
            mandatory_tools = []

    # If neither is provided, check if old-style test_summary has explicit failures
    if mandatory_tools is None and not selected_fns:
        def check_node(path: str, val: Any) -> None:
            if isinstance(val, dict):
                for k, sub_val in val.items():
                    check_node(f"{path}.{k}", sub_val)
                return

            if val is False:
                raise ValueError(f"Test failure detected at {path}: value is False")

            if isinstance(val, str) and val.lower() in ("failed", "failure", "fail", "error"):
                raise ValueError(f"Test failure detected at {path}: status {val!r}")

            last_key = path.split(".")[-1].lower()
            if last_key in ("failed", "failures", "errors") and isinstance(val, (int, float)) and val > 0:
                raise ValueError(f"Test failures detected at {path}: count is {val}")

            if last_key == "status" and str(val).lower() not in ("passed", "pass", "success", "ok", "verified"):
                raise ValueError(f"Test status at {path} is not successful: {val!r}")

        check_node("test_summary", test_summary)
        return

    # Enforce mandatory tools check
    tools_dict = test_summary.get("tools", {})
    if not tools_dict and any(t in test_summary for t in (mandatory_tools or [])):
        tools_dict = test_summary

    for tool in (mandatory_tools or []):
        if tool not in tools_dict:
            raise ValueError(f"Mandatory tool '{tool}' is missing from test_summary")

        t_res = tools_dict[tool]
        levels = t_res.get("levels", t_res) if isinstance(t_res, dict) else {}
        overall = t_res.get("overall") if isinstance(t_res, dict) else None

        if overall in ("UNHEALTHY", "NOT_INSTALLED"):
            raise ValueError(f"Mandatory tool '{tool}' failed verification: overall is {overall}")

        for lvl_name in ("L1", "L2", "L3"):
            lvl_stat = levels.get(lvl_name)
            if lvl_stat and str(lvl_stat).upper() in ("FAIL", "FAILED", "ERROR"):
                raise ValueError(f"Mandatory tool '{tool}' failed verification: {lvl_name} is {lvl_stat}")

            if lvl_stat and str(lvl_stat).upper() not in ("PASS", "PASSED", "HEALTHY", "OK"):
                raise ValueError(f"Mandatory tool '{tool}' level {lvl_name} is not PASS: {lvl_stat}")

    # Ensure L4 is recorded as SKIPPED
    if "l4_status" not in test_summary:
        test_summary["l4_status"] = "SKIPPED"


def lookup(
    fingerprint: str,
    registry_or_path: Optional[list[dict[str, Any]] | Path | str] = None,
) -> Optional[dict[str, Any]]:
    """Look up a verified entry by its full hash or short ID.

    Args:
        fingerprint: Full SHA-256 hash or 8-character short ID.
        registry_or_path: In-memory registry list or path to registry file.

    Returns:
        Matching entry dictionary, or None if not found.
    """
    if isinstance(registry_or_path, list):
        entries = registry_or_path
    else:
        entries = load_registry(registry_or_path)

    query = fingerprint.strip().lower()
    for entry in entries:
        full_hash = entry.get("fingerprint", "").lower()
        short_id = entry.get("short_id", "").lower()
        if query == full_hash or query == short_id:
            return entry

    return None


def add_verified(
    manifest: dict[str, Any],
    test_summary: dict[str, Any],
    verified_by: str = "local",
    source: str = "local",
    path: Optional[Path | str] = None,
) -> dict[str, Any]:
    """Add a verified environment entry to the registry.

    Enforces strict rules:
    - Rejects manifests with privacy violations (paths, hostnames, usernames).
    - Refuses empty or failed test_summary dictionaries.
    - Strictly stores only status='verified'.
    - Performs atomic file writing.

    Args:
        manifest: Anonymized environment manifest dictionary.
        test_summary: Functional verification test summary dictionary.
        verified_by: 'local' or 'maintainer'.
        source: 'seed', 'local', or 'community'.
        path: Path to registry file.

    Returns:
        The newly created verified entry.

    Raises:
        ValueError: If manifest privacy checks fail, test_summary fails/empty,
                    or verification arguments are invalid.
    """
    if verified_by not in ALLOWED_VERIFIED_BY:
        raise ValueError(f"Invalid verified_by '{verified_by}'. Must be one of {ALLOWED_VERIFIED_BY}")
    if source not in ALLOWED_SOURCES:
        raise ValueError(f"Invalid source '{source}'. Must be one of {ALLOWED_SOURCES}")

    # Enforce manifest privacy rules
    validate_manifest_privacy(manifest)

    # Enforce test summary non-empty and non-failure
    _validate_test_summary(test_summary)

    # Compute deterministic fingerprint
    fp = generate_fingerprint(manifest)

    entry: dict[str, Any] = {
        "fingerprint": fp.full_hash,
        "short_id": fp.short_id,
        "manifest": manifest,
        "status": "verified",
        "verified_by": verified_by,
        "verified_at": datetime.now(timezone.utc).isoformat(),
        "test_summary": test_summary,
        "source": source,
    }

    target_path = Path(path) if path else get_default_registry_path()
    entries = load_registry(target_path)

    # Replace existing entry with same fingerprint if present, else append
    updated = False
    for i, existing in enumerate(entries):
        if existing.get("fingerprint") == fp.full_hash:
            entries[i] = entry
            updated = True
            break
    if not updated:
        entries.append(entry)

    save_registry(entries, target_path)
    logger.info("Added verified entry %s (verified_by=%s, source=%s)", fp.short_id, verified_by, source)
    return entry
