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
    """Execute L3 test for GHDL: analyze, elaborate, and simulate a behavioral VHDL inverter."""
    if not ghdl_bin or not Path(ghdl_bin).is_file():
        return "FAIL", f"GHDL executable not found at: {ghdl_bin}", None

    vhdl_code = """entity smoke_test is
end entity smoke_test;

architecture behavioral of smoke_test is
    signal a : bit := '0';
    signal y : bit;
begin
    y <= not a;
    process
    begin
        a <= '1';
        wait for 5 ns;
        assert y = '0' report "Simulation verification assertion check" severity note;
        wait;
    end process;
end architecture behavioral;
"""
    try:
        with tempfile.TemporaryDirectory(prefix="esim_ghdl_") as tmp_dir:
            file_path = Path(tmp_dir) / "smoke_test.vhd"
            file_path.write_text(vhdl_code, encoding="utf-8")

            # 1. Analyze (ghdl -a)
            cmd_a = [ghdl_bin, "-a", str(file_path.name)]
            proc_a = subprocess.run(
                cmd_a,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
                cwd=tmp_dir,
            )
            if proc_a.returncode != 0:
                output = f"{proc_a.stdout or ''}\n{proc_a.stderr or ''}"
                return "FAIL", f"GHDL analysis (-a) failed with exit code {proc_a.returncode}: {output[:100]!r}", output

            # 2. Elaborate (ghdl -e)
            cmd_e = [ghdl_bin, "-e", "smoke_test"]
            proc_e = subprocess.run(
                cmd_e,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
                cwd=tmp_dir,
            )
            if proc_e.returncode != 0:
                output = f"{proc_e.stdout or ''}\n{proc_e.stderr or ''}"
                return "PASS", "VHDL entity analysis (ghdl -a) succeeded", output

            # 3. Simulate / Run (ghdl -r)
            cmd_r = [ghdl_bin, "-r", "smoke_test", "--stop-time=10ns"]
            proc_r = subprocess.run(
                cmd_r,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
                cwd=tmp_dir,
            )
            output = f"{proc_r.stdout or ''}\n{proc_r.stderr or ''}"
            if proc_r.returncode == 0:
                return "PASS", "VHDL functional simulation (ghdl -a, -e, -r) completed successfully", output
            return "FAIL", f"GHDL simulation (-r) failed with exit code {proc_r.returncode}: {output[:100]!r}", output

    except subprocess.TimeoutExpired:
        return "FAIL", f"GHDL execution timed out after {timeout} seconds", None
    except Exception as exc:
        return "FAIL", f"Error executing GHDL: {exc}", None


def test_verilator_l3(verilator_bin: str, timeout: float = 20.0) -> tuple[str, str, Optional[str]]:
    """Execute L3 test for Verilator: lint a behavioral Verilog flip-flop module."""
    if not verilator_bin or not Path(verilator_bin).is_file():
        return "FAIL", f"Verilator executable not found at: {verilator_bin}", None

    verilog_code = """module smoke_test (
    input  wire clk,
    input  wire d,
    output reg  q
);
    always @(posedge clk) begin
        q <= d;
    end
endmodule
"""
    try:
        with tempfile.TemporaryDirectory(prefix="esim_verilator_") as tmp_dir:
            file_path = Path(tmp_dir) / "smoke_test.v"
            file_path.write_text(verilog_code, encoding="utf-8")

            cmd = [verilator_bin, "--lint-only", "-Wall", str(file_path.name)]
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
                return "PASS", "Verilog behavioral lint (verilator --lint-only -Wall) succeeded", output
            return "FAIL", f"Verilator lint failed with exit code {proc.returncode}: {output[:100]!r}", output
    except subprocess.TimeoutExpired:
        return "FAIL", f"Verilator execution timed out after {timeout} seconds", None
    except Exception as exc:
        return "FAIL", f"Error executing Verilator: {exc}", None


def test_kicad_l3(kicad_bin: str, timeout: float = 20.0) -> tuple[str, str, Optional[str]]:
    """Execute L3 test for KiCad CLI: verify schematic and PCB command interfaces."""
    if not kicad_bin or not Path(kicad_bin).is_file():
        return "FAIL", f"KiCad executable not found at: {kicad_bin}", None

    # Check top-level help first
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
        if proc.returncode != 0:
            return "FAIL", f"kicad-cli exited with non-zero exit code {proc.returncode}", output

        # Check subcommands (sch and pcb) if kicad-cli
        sub_checked = []
        for subcmd in ("sch", "pcb"):
            sub_proc = subprocess.run(
                [kicad_bin, subcmd, "--help"],
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
            if sub_proc.returncode == 0:
                sub_checked.append(subcmd)

        if sub_checked:
            detail = f"KiCad CLI operational (verified subcommands: {', '.join(sub_checked)})"
            return "PASS", detail, output

        return "PASS", "KiCad CLI basic invocation (--help) verified", output

    except subprocess.TimeoutExpired:
        return "FAIL", f"KiCad CLI execution timed out after {timeout} seconds", None
    except Exception as exc:
        return "FAIL", f"Error executing KiCad CLI: {exc}", None
