"""Database management: SQLite history, test results, actions, and audit logs."""

from contextlib import contextmanager
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import sqlite3
from typing import Any, Generator, Optional, Sequence

from esim_tm.config import load_settings
from esim_tm.fingerprint import generate_fingerprint
from esim_tm.manifest import validate_manifest_privacy

logger = logging.getLogger(__name__)

SCHEMA_VERSION = 1


def get_default_db_path() -> Path:
    """Resolve default SQLite database path from settings."""
    settings = load_settings()
    db_rel = settings.get("history_db", "data/history.db")
    return Path(db_rel)


@contextmanager
def get_connection(db_path: Optional[Path | str] = None) -> Generator[sqlite3.Connection, None, None]:
    """Context manager for SQLite connections with foreign keys enabled."""
    target_path = Path(db_path) if db_path else get_default_db_path()
    target_path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(target_path))
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Optional[Path | str] = None) -> Path:
    """Create all required tables if missing and initialize schema version."""
    target_path = Path(db_path) if db_path else get_default_db_path()

    with get_connection(target_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS environments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fingerprint TEXT NOT NULL,
                short_id TEXT NOT NULL,
                manifest_json TEXT NOT NULL,
                readable_id TEXT NOT NULL,
                created_at TEXT NOT NULL,
                label TEXT
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS test_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                env_id INTEGER NOT NULL,
                tool TEXT NOT NULL,
                level TEXT NOT NULL,
                status TEXT NOT NULL,
                reason TEXT,
                ts TEXT NOT NULL,
                FOREIGN KEY (env_id) REFERENCES environments(id)
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS installs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                env_id INTEGER NOT NULL,
                tool TEXT NOT NULL,
                version TEXT NOT NULL,
                method TEXT NOT NULL,
                package TEXT NOT NULL,
                pinned INTEGER NOT NULL DEFAULT 0,
                cached_path TEXT,
                FOREIGN KEY (env_id) REFERENCES environments(id)
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS actions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts TEXT NOT NULL,
                action TEXT NOT NULL,
                tool TEXT NOT NULL,
                from_env INTEGER,
                to_env INTEGER,
                outcome TEXT NOT NULL,
                details_json TEXT
            );
            """
        )

        cur = conn.execute("SELECT value FROM meta WHERE key = ?", ("schema_version",))
        row = cur.fetchone()
        if not row:
            conn.execute(
                "INSERT INTO meta (key, value) VALUES (?, ?)",
                ("schema_version", str(SCHEMA_VERSION)),
            )

    return target_path


def set_meta(key: str, value: str, db_path: Optional[Path | str] = None) -> None:
    """Set or update a key-value pair in the meta table."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO meta (key, value) VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value;
            """,
            (key, str(value)),
        )


def get_meta(key: str, default: Optional[str] = None, db_path: Optional[Path | str] = None) -> Optional[str]:
    """Retrieve a value from the meta table."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        cur = conn.execute("SELECT value FROM meta WHERE key = ?", (key,))
        row = cur.fetchone()
        return row["value"] if row else default


def record_environment(
    manifest: dict[str, Any],
    readable_id: str,
    label: Optional[str] = None,
    db_path: Optional[Path | str] = None,
) -> int:
    """Store an anonymized environment record in the database.

    Enforces strict privacy validation: no paths, hostnames, or usernames.

    Args:
        manifest: Environment manifest dictionary.
        readable_id: Human-readable ID.
        label: Optional user/state tag.
        db_path: Database path.

    Returns:
        New environment database ID (integer).
    """
    init_db(db_path)
    validate_manifest_privacy(manifest)

    fp = generate_fingerprint(manifest)
    now = datetime.now(timezone.utc).isoformat()
    manifest_str = json.dumps(manifest, sort_keys=True)

    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO environments (fingerprint, short_id, manifest_json, readable_id, created_at, label)
            VALUES (?, ?, ?, ?, ?, ?);
            """,
            (fp.full_hash, fp.short_id, manifest_str, readable_id, now, label),
        )
        env_id = int(cur.lastrowid)
        logger.debug("Recorded environment %d (%s)", env_id, fp.short_id)
        return env_id


def record_tests(
    env_id: int,
    smoke_results: Any,
    db_path: Optional[Path | str] = None,
) -> None:
    """Record multi-level test results associated with an environment.

    Args:
        env_id: Foreign key to environments.
        smoke_results: Dict of ToolSmokeResult or list of test result dicts.
        db_path: Database path.
    """
    init_db(db_path)
    now = datetime.now(timezone.utc).isoformat()

    records: list[tuple[int, str, str, str, Optional[str], str]] = []

    if isinstance(smoke_results, dict):
        for tool, res in smoke_results.items():
            levels = getattr(res, "levels", [])
            for lvl in levels:
                records.append(
                    (
                        env_id,
                        tool,
                        lvl.level,
                        lvl.status,
                        lvl.reason,
                        now,
                    )
                )
    elif isinstance(smoke_results, Sequence):
        for item in smoke_results:
            records.append(
                (
                    env_id,
                    item.get("tool", "unknown"),
                    item.get("level", "unknown"),
                    item.get("status", "unknown"),
                    item.get("reason"),
                    now,
                )
            )

    with get_connection(db_path) as conn:
        conn.executemany(
            """
            INSERT INTO test_results (env_id, tool, level, status, reason, ts)
            VALUES (?, ?, ?, ?, ?, ?);
            """,
            records,
        )


def record_install(
    env_id: int,
    tool: str,
    version: str,
    method: str,
    package: str,
    pinned: bool = False,
    cached_path: Optional[str] = None,
    db_path: Optional[Path | str] = None,
) -> int:
    """Record an installed package associated with an environment."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO installs (env_id, tool, version, method, package, pinned, cached_path)
            VALUES (?, ?, ?, ?, ?, ?, ?);
            """,
            (env_id, tool, version, method, package, 1 if pinned else 0, cached_path),
        )
        return int(cur.lastrowid)


def record_action(
    action: str,
    tool: str,
    outcome: str,
    from_env: Optional[int] = None,
    to_env: Optional[int] = None,
    details: Optional[dict[str, Any]] = None,
    db_path: Optional[Path | str] = None,
) -> int:
    """Record an operational lifecycle action."""
    init_db(db_path)
    now = datetime.now(timezone.utc).isoformat()
    details_str = json.dumps(details) if details is not None else None

    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO actions (ts, action, tool, from_env, to_env, outcome, details_json)
            VALUES (?, ?, ?, ?, ?, ?, ?);
            """,
            (now, action, tool, from_env, to_env, outcome, details_str),
        )
        return int(cur.lastrowid)


def get_environment(
    env_id_or_hash: int | str,
    db_path: Optional[Path | str] = None,
) -> Optional[dict[str, Any]]:
    """Retrieve an environment record by ID, full hash, or short ID."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        if isinstance(env_id_or_hash, int) or (isinstance(env_id_or_hash, str) and env_id_or_hash.isdigit()):
            cur = conn.execute("SELECT * FROM environments WHERE id = ?", (int(env_id_or_hash),))
        else:
            q = env_id_or_hash.strip().lower()
            cur = conn.execute(
                "SELECT * FROM environments WHERE lower(fingerprint) = ? OR lower(short_id) = ?",
                (q, q),
            )
        row = cur.fetchone()
        if not row:
            return None

        data = dict(row)
        data["manifest"] = json.loads(data["manifest_json"])
        return data


def list_history(
    limit: Optional[int] = None,
    db_path: Optional[Path | str] = None,
) -> list[dict[str, Any]]:
    """List historical environments and actions in reverse chronological order."""
    init_db(db_path)
    query = "SELECT * FROM environments ORDER BY id DESC"
    if limit is not None and limit > 0:
        query += f" LIMIT {int(limit)}"

    with get_connection(db_path) as conn:
        cur = conn.execute(query)
        rows = cur.fetchall()
        result = []
        for r in rows:
            item = dict(r)
            item["manifest"] = json.loads(item["manifest_json"])
            result.append(item)
        return result


def list_actions(
    limit: Optional[int] = None,
    db_path: Optional[Path | str] = None,
) -> list[dict[str, Any]]:
    """List operational audit actions in reverse chronological order."""
    init_db(db_path)
    query = "SELECT * FROM actions ORDER BY id DESC"
    if limit is not None and limit > 0:
        query += f" LIMIT {int(limit)}"

    with get_connection(db_path) as conn:
        cur = conn.execute(query)
        rows = cur.fetchall()
        result = []
        for r in rows:
            item = dict(r)
            if item.get("details_json"):
                try:
                    item["details"] = json.loads(item["details_json"])
                except Exception:
                    item["details"] = item["details_json"]
            result.append(item)
        return result


def get_last_good(
    env_id: Optional[int] = None,
    db_path: Optional[Path | str] = None,
) -> Optional[dict[str, Any]]:
    """Find the most recent known healthy environment prior to env_id (or latest healthy)."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        # A good environment is one without any FAIL in test_results, or with label 'good'/'verified'
        query = """
            SELECT e.* FROM environments e
            WHERE (e.label IN ('good', 'verified', 'healthy', 'snapshot') OR NOT EXISTS (
                SELECT 1 FROM test_results t WHERE t.env_id = e.id AND t.status = 'FAIL'
            ))
        """
        params: list[Any] = []
        if env_id is not None:
            query += " AND e.id < ?"
            params.append(env_id)

        query += " ORDER BY e.id DESC LIMIT 1"
        cur = conn.execute(query, params)
        row = cur.fetchone()
        if not row:
            return None
        data = dict(row)
        data["manifest"] = json.loads(data["manifest_json"])
        return data


def has_failed_fingerprint(
    fingerprint: str,
    db_path: Optional[Path | str] = None,
) -> bool:
    """Check if the given environment fingerprint previously failed locally.

    A fingerprint is considered previously failed if:
    1. An action with outcome in ('FAILED', 'ROLLBACK', 'ROLLBACK_INCOMPLETE')
       references this fingerprint in details_json.
    2. Or an environment with this fingerprint has any FAIL status in test_results.
    """
    init_db(db_path)
    fp_q = fingerprint.strip().lower()

    with get_connection(db_path) as conn:
        # 1. Check environments with failed tests
        cur = conn.execute(
            """
            SELECT 1 FROM environments e
            JOIN test_results t ON t.env_id = e.id
            WHERE (lower(e.fingerprint) = ? OR lower(e.short_id) = ?)
              AND t.status = 'FAIL'
            LIMIT 1;
            """,
            (fp_q, fp_q),
        )
        if cur.fetchone():
            return True

        # 2. Check actions with failed outcomes referencing the fingerprint
        cur = conn.execute(
            """
            SELECT details_json FROM actions
            WHERE outcome IN ('FAILED', 'FAIL', 'ROLLBACK', 'ROLLBACK_INCOMPLETE');
            """
        )
        for row in cur.fetchall():
            dj = row["details_json"]
            if dj and (fp_q in dj.lower()):
                return True

    return False


def clear_failures(db_path: Optional[Path | str] = None) -> int:
    """Delete all failed-fingerprint records from the local database.

    Removes:
    1. Failed test results (status = 'FAIL') and associated failed environments (label = 'failed').
    2. Actions with failure outcomes ('FAILED', 'FAIL', 'ROLLBACK', 'ROLLBACK_INCOMPLETE').

    Logs the 'clear-failures' action in the actions table.

    Returns:
        The total count of deleted records.
    """
    init_db(db_path)
    total_deleted = 0
    with get_connection(db_path) as conn:
        # Delete failing test results
        cur1 = conn.execute("DELETE FROM test_results WHERE status = 'FAIL'")
        total_deleted += cur1.rowcount

        # Delete failing environments
        cur2 = conn.execute("DELETE FROM environments WHERE label = 'failed'")
        total_deleted += cur2.rowcount

        # Delete actions with failure outcomes
        cur3 = conn.execute(
            "DELETE FROM actions WHERE outcome IN ('FAILED', 'FAIL', 'ROLLBACK', 'ROLLBACK_INCOMPLETE')"
        )
        total_deleted += cur3.rowcount

    # Log action in the actions table
    record_action(
        action="clear-failures",
        tool="all",
        outcome="SUCCESS",
        details={"cleared_records": total_deleted},
        db_path=db_path,
    )
    return total_deleted
