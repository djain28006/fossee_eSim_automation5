"""Tests for thread-safe trace logging and serialization."""

import concurrent.futures
import json
from pathlib import Path
from esim_tm.trace import Trace, TraceRecord


def test_trace_basic_add_and_serialization() -> None:
    """Verify trace records steps and serializes to list and JSON."""
    trace = Trace()
    rec = trace.add(step="L1", tool="python", outcome="PASS", reason="Present", duration_ms=12.5)

    assert isinstance(rec, TraceRecord)
    assert rec.step == "L1"
    assert rec.tool == "python"
    assert rec.outcome == "PASS"
    assert rec.duration_ms == 12.5

    data_list = trace.to_list()
    assert len(data_list) == 1
    assert data_list[0]["step"] == "L1"
    assert data_list[0]["tool"] == "python"

    json_str = trace.to_json()
    parsed = json.loads(json_str)
    assert len(parsed) == 1
    assert parsed[0]["outcome"] == "PASS"


def test_trace_file_logging(tmp_path: Path) -> None:
    """Verify trace writes readable log lines to the log file."""
    log_file = tmp_path / "logs" / "test_trace.log"
    trace = Trace(log_file=log_file)

    trace.add(step="L1", tool="ngspice", outcome="PASS", reason="Discovered", duration_ms=5.0)
    trace.add(step="L2", tool="ngspice", outcome="FAIL", reason="Launch error", duration_ms=10.0)

    assert log_file.is_file()
    lines = log_file.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 2
    assert "tool=ngspice" in lines[0]
    assert "[PASS   ]" in lines[0]
    assert "[FAIL   ]" in lines[1]


def test_trace_thread_safety() -> None:
    """Verify trace handles concurrent multithreaded logging without losing records."""
    trace = Trace()
    num_threads = 10
    steps_per_thread = 50

    def worker(thread_idx: int) -> None:
        for i in range(steps_per_thread):
            trace.add(
                step=f"step_{i}",
                tool=f"tool_{thread_idx}",
                outcome="PASS",
                reason=f"worker {thread_idx}",
                duration_ms=float(i),
            )

    with concurrent.futures.ThreadPoolExecutor(max_workers=num_threads) as executor:
        futures = [executor.submit(worker, t) for t in range(num_threads)]
        concurrent.futures.wait(futures)

    expected_total = num_threads * steps_per_thread
    assert len(trace) == expected_total
    assert len(trace.to_list()) == expected_total
