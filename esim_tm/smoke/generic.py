"""L3 functionality tests for Python, GHDL, Verilator, and KiCad."""

import logging
from pathlib import Path
import subprocess
import tempfile
from typing import Optional

logger = logging.getLogger(__name__)


def test_python_l3(python_bin: str, timeout: float = 20.0) -> tuple[str, str, Optional[str]]:
    """Execute L3 test for Python interpreter: verify core stdlib imports."""
    if not python_bin or not Path(python_bin).is_file():
        return "FAIL", f"Python executable not found at: {python_bin}", None

    cmd = [python_bin, "-c", "import json, sqlite3, hashlib; print('OK')"]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        output = f"{proc.stdout or ''}\n{proc.stderr or ''}"
        if proc.returncode == 0 and "OK" in (proc.stdout or ""):
            return "PASS", "Standard modules (json, sqlite3, hashlib) imported successfully", output
        return "FAIL", f"Python test failed with exit code {proc.returncode}: {output[:100]!r}", output
    except subprocess.TimeoutExpired:
        return "FAIL", f"Python test timed out after {timeout} seconds", None
    except Exception as exc:
        return "FAIL", f"Error executing Python interpreter: {exc}", None


def test_ghdl_l3(ghdl_bin: str, timeout: float = 20.0) -> tuple[str, str, Optional[str]]:
    """Execute L3 test for GHDL: analyse a minimal VHDL entity."""
    if not ghdl_bin or not Path(ghdl_bin).is_file():
        return "FAIL", f"GHDL executable not found at: {ghdl_bin}", None

    vhdl_code = "entity smoke_test is\nend entity smoke_test;\n"
    try:
        with tempfile.TemporaryDirectory(prefix="esim_ghdl_") as tmp_dir:
            file_path = Path(tmp_dir) / "smoke_test.vhd"
            file_path.write_text(vhdl_code, encoding="utf-8")

            cmd = [ghdl_bin, "-a", str(file_path.name)]
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
                cwd=tmp_dir,
            )
            output = f"{proc.stdout or ''}\n{proc.stderr or ''}"
            if proc.returncode == 0:
                return "PASS", "VHDL entity analysis (ghdl -a) succeeded", output
            return "FAIL", f"GHDL analysis failed with exit code {proc.returncode}: {output[:100]!r}", output
    except subprocess.TimeoutExpired:
        return "FAIL", f"GHDL execution timed out after {timeout} seconds", None
    except Exception as exc:
        return "FAIL", f"Error executing GHDL: {exc}", None


def test_verilator_l3(verilator_bin: str, timeout: float = 20.0) -> tuple[str, str, Optional[str]]:
    """Execute L3 test for Verilator: lint a minimal Verilog module."""
    if not verilator_bin or not Path(verilator_bin).is_file():
        return "FAIL", f"Verilator executable not found at: {verilator_bin}", None

    verilog_code = "module smoke_test;\nendmodule\n"
    try:
        with tempfile.TemporaryDirectory(prefix="esim_verilator_") as tmp_dir:
            file_path = Path(tmp_dir) / "smoke_test.v"
            file_path.write_text(verilog_code, encoding="utf-8")

            cmd = [verilator_bin, "--lint-only", str(file_path.name)]
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
                cwd=tmp_dir,
            )
            output = f"{proc.stdout or ''}\n{proc.stderr or ''}"
            if proc.returncode == 0:
                return "PASS", "Verilog lint check (verilator --lint-only) succeeded", output
            return "FAIL", f"Verilator lint failed with exit code {proc.returncode}: {output[:100]!r}", output
    except subprocess.TimeoutExpired:
        return "FAIL", f"Verilator execution timed out after {timeout} seconds", None
    except Exception as exc:
        return "FAIL", f"Error executing Verilator: {exc}", None


def test_kicad_l3(kicad_bin: str, timeout: float = 20.0) -> tuple[str, str, Optional[str]]:
    """Execute L3 test for KiCad CLI: test basic command invocation."""
    if not kicad_bin or not Path(kicad_bin).is_file():
        return "FAIL", f"KiCad executable not found at: {kicad_bin}", None

    cmd = [kicad_bin, "--help"]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        output = f"{proc.stdout or ''}\n{proc.stderr or ''}"
        if proc.returncode == 0:
            return (
                "PASS",
                "kicad-cli --help executed successfully (weak L3 check, deeper test is future work)",
                output,
            )
        return "FAIL", f"kicad-cli exited with non-zero exit code {proc.returncode}", output
    except subprocess.TimeoutExpired:
        return "FAIL", f"KiCad CLI execution timed out after {timeout} seconds", None
    except Exception as exc:
        return "FAIL", f"Error executing KiCad CLI: {exc}", None
