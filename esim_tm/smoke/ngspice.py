"""L3 functionality test for Ngspice simulation engine."""

import logging
from pathlib import Path
import re
import subprocess
import tempfile
from typing import Optional

logger = logging.getLogger(__name__)

NETLIST_CONTENT = """* Voltage Divider DC Operating Point Test
V1 in 0 DC 10
R1 in out 1k
R2 out 0 1k
.control
op
print v(out)
quit
.endc
.end
"""


def parse_ngspice_output(output: str) -> tuple[bool, Optional[float], str]:
    """Parse voltage divider output from ngspice batch execution.

    Args:
        output: Raw console output from ngspice.

    Returns:
        Tuple of (is_valid, parsed_value, message).
    """
    match = re.search(r"v\(out\)\s*=\s*([+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)", output, re.IGNORECASE)
    if not match:
        return False, None, f"Failed to parse 'v(out) = ...' from output: {output[:100]!r}"

    try:
        val = float(match.group(1))
    except (ValueError, TypeError) as exc:
        return False, None, f"Invalid numeric voltage value {match.group(1)!r}: {exc}"

    expected = 5.0
    tolerance = expected * 0.01  # 1% tolerance: 4.95V to 5.05V

    if abs(val - expected) <= tolerance:
        return True, val, f"DC operating point v(out) = {val:.4f}V (within 1% of 5.0V)"

    return False, val, f"v(out) = {val:.4f}V outside 1% tolerance of 5.0V (expected {expected}V +/- {tolerance}V)"


def run_ngspice_l3(ngspice_bin: str, timeout: float = 20.0) -> tuple[str, str, Optional[str]]:
    """Execute real L3 functionality test for ngspice using a voltage divider netlist.

    Args:
        ngspice_bin: Path to the discovered ngspice executable.
        timeout: Subprocess execution timeout in seconds.

    Returns:
        Tuple of (status: 'PASS' | 'FAIL', reason: str, detail: Optional[str]).
    """
    if not ngspice_bin or not Path(ngspice_bin).is_file():
        return "FAIL", f"Ngspice executable not found at: {ngspice_bin}", None

    try:
        with tempfile.TemporaryDirectory(prefix="esim_ngspice_") as tmp_dir:
            netlist_path = Path(tmp_dir) / "test_divider.cir"
            netlist_path.write_text(NETLIST_CONTENT, encoding="utf-8")

            cmd = [ngspice_bin, "-b", str(netlist_path)]
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
                cwd=tmp_dir,
            )

            output = f"{proc.stdout or ''}\n{proc.stderr or ''}"

            if proc.returncode != 0:
                return "FAIL", f"ngspice exited with non-zero exit code {proc.returncode}", output

            is_valid, val, msg = parse_ngspice_output(output)
            if is_valid:
                return "PASS", msg, output
            return "FAIL", msg, output

    except subprocess.TimeoutExpired:
        return "FAIL", f"ngspice simulation timed out after {timeout} seconds", None
    except PermissionError as exc:
        return "FAIL", f"Permission denied executing ngspice: {exc}", None
    except OSError as exc:
        return "FAIL", f"OS error executing ngspice: {exc}", None
    except Exception as exc:
        return "FAIL", f"Unexpected error during ngspice simulation: {exc}", None


test_ngspice_l3 = run_ngspice_l3

