"""Thread-safe trace logger for tracking operation steps and smoke test executions."""

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import threading
from typing import Any, Optional

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TraceRecord:
    """Individual record of an executed operation or test step."""

    timestamp: str
    step: str
    tool: str
    outcome: str  # PASS, FAIL, SKIPPED, INFO
    reason: str
    duration_ms: float

    def to_dict(self) -> dict[str, Any]:
        """Convert record to dictionary."""
        return {
            "timestamp": self.timestamp,
            "step": self.step,
            "tool": self.tool,
            "outcome": self.outcome,
            "reason": self.reason,
            "duration_ms": round(self.duration_ms, 2),
        }


class Trace:
    """Thread-safe collector for trace records across parallel test executions."""

    def __init__(self, log_file: Optional[Path | str] = None) -> None:
        """Initialize trace collector.

        Args:
            log_file: Optional file path to append human-readable log lines.
        """
        self._lock = threading.Lock()
        self._records: list[TraceRecord] = []
        self._log_path = Path(log_file) if log_file else None

    def add(
        self,
        step: str,
        tool: str,
        outcome: str,
        reason: str = "",
        duration_ms: float = 0.0,
    ) -> TraceRecord:
        """Record an execution step in a thread-safe manner.

        Args:
            step: Name of step or level (e.g. 'L1', 'L2', 'L3', 'discovery').
            tool: Associated tool name (e.g. 'ngspice', 'system').
            outcome: Outcome status ('PASS', 'FAIL', 'SKIPPED', 'INFO').
            reason: Optional explanation or error details.
            duration_ms: Execution duration in milliseconds.

        Returns:
            The created TraceRecord.
        """
        now_iso = datetime.now(timezone.utc).isoformat()
        record = TraceRecord(
            timestamp=now_iso,
            step=step,
            tool=tool,
            outcome=outcome.upper(),
            reason=reason,
            duration_ms=round(duration_ms, 2),
        )

        with self._lock:
            self._records.append(record)

            if self._log_path:
                try:
                    self._log_path.parent.mkdir(parents=True, exist_ok=True)
                    line = (
                        f"{now_iso} [{record.outcome:<7}] ({record.duration_ms:>7.2f}ms) "
                        f"tool={record.tool:<12} step={record.step:<8} reason={record.reason}\n"
                    )
                    with self._log_path.open("a", encoding="utf-8") as f:
                        f.write(line)
                except Exception as exc:
                    logger.debug("Failed writing trace record to %s: %s", self._log_path, exc)

        return record

    def to_list(self) -> list[dict[str, Any]]:
        """Return a snapshot of all trace records as dictionaries.

        Returns:
            List of dictionary representations of all records.
        """
        with self._lock:
            return [r.to_dict() for r in self._records]

    def to_json(self, indent: int = 2) -> str:
        """Serialize collected trace records to JSON string.

        Args:
            indent: JSON indentation.

        Returns:
            JSON formatted string.
        """
        return json.dumps(self.to_list(), indent=indent)

    def __bool__(self) -> bool:
        """Trace objects are always truthy."""
        return True

    def __len__(self) -> int:
        with self._lock:
            return len(self._records)

    def __iter__(self):
        with self._lock:
            return iter(list(self._records))
