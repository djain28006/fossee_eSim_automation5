"""Safe eSim EDA suite detection, toolchain configuration inspection, and application workflow validation."""

from dataclasses import dataclass, field
import importlib
import logging
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Any, Optional

logger = logging.getLogger(__name__)

# Standard candidate locations to search for eSim installation
CANDIDATE_SEARCH_PATHS = [
    # Windows paths
    Path(r"C:\Users\DANISH JAIN\Downloads\eSim-master\eSim-master"),
    Path(r"C:\Users\DANISH JAIN\Downloads\eSim-master"),
    Path(r"C:\eSim-master\eSim-master"),
    Path(r"C:\FOSSEE\eSim"),
    Path(r"C:\eSim"),
    # Linux / Docker paths
    Path("/opt/eSim-master/eSim-master"),
    Path("/opt/eSim-master"),
    Path("/opt/eSim"),
    Path("/usr/share/esim"),
    Path("/usr/local/esim"),
]


@dataclass
class ESimInstallation:
    """Represents a discovered eSim installation."""

    root: Optional[Path]
    version: str
    src_dir: Optional[Path]
    examples_dir: Optional[Path]
    library_dir: Optional[Path]
    is_valid: bool
    detection_source: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "root": str(self.root) if self.root else None,
            "version": self.version,
            "src_dir": str(self.src_dir) if self.src_dir else None,
            "examples_dir": str(self.examples_dir) if self.examples_dir else None,
            "library_dir": str(self.library_dir) if self.library_dir else None,
            "is_valid": self.is_valid,
            "detection_source": self.detection_source,
        }


@dataclass
class ESimToolchainReport:
    """Report on eSim's own internal toolchain configuration and flow status."""

    installed: bool
    esim_version: str
    resolved_ngspice: Optional[str]
    codemodel_dir: Optional[str]
    flow_status: dict[str, bool] = field(default_factory=dict)
    flow_failures: dict[str, list[dict[str, str]]] = field(default_factory=dict)
    checks: list[dict[str, Any]] = field(default_factory=list)
    raw_report: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "installed": self.installed,
            "esim_version": self.esim_version,
            "resolved_ngspice": self.resolved_ngspice,
            "codemodel_dir": self.codemodel_dir,
            "flow_status": self.flow_status,
            "flow_failures": self.flow_failures,
            "checks": self.checks,
        }


@dataclass
class ESimWorkflowResult:
    """Result of running an eSim application simulation workflow."""

    success: bool
    workflow_level: str  # "headless_application_workflow" or "gui_interactive_workflow"
    project: str
    ngspice_bin: str
    returncode: int
    raw_file_generated: bool
    raw_file_size: int
    plot_data_generated: bool
    plot_data_rows: int
    sample_values: dict[str, float] = field(default_factory=dict)
    duration_ms: float = 0.0
    error_message: Optional[str] = None
    gui_verified: bool = False
    gui_limitation_reason: Optional[str] = None
    stdout_snippet: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "success": self.success,
            "workflow_level": self.workflow_level,
            "project": self.project,
            "ngspice_bin": self.ngspice_bin,
            "returncode": self.returncode,
            "raw_file_generated": self.raw_file_generated,
            "raw_file_size": self.raw_file_size,
            "plot_data_generated": self.plot_data_generated,
            "plot_data_rows": self.plot_data_rows,
            "sample_values": self.sample_values,
            "duration_ms": round(self.duration_ms, 2),
            "error_message": self.error_message,
            "gui_verified": self.gui_verified,
            "gui_limitation_reason": self.gui_limitation_reason,
        }


def detect_esim_installation(custom_path: Optional[str | Path] = None) -> ESimInstallation:
    """Detect and validate an eSim installation on the system.

    Checks explicit path, environment variables (ESIM_HOME, ESIM_ROOT),
    sibling directories, and standard system locations.
    """
    candidates: list[tuple[Path, str]] = []

    # 1. Custom path if provided
    if custom_path:
        p = Path(custom_path).expanduser().resolve()
        candidates.append((p, "explicit_argument"))

    # 2. Environment variables
    for env_var in ("ESIM_HOME", "ESIM_ROOT", "ESIM_DIR"):
        val = os.environ.get(env_var)
        if val:
            candidates.append((Path(val).expanduser().resolve(), f"env:{env_var}"))

    # 3. Sibling relative paths
    cwd = Path.cwd().resolve()
    for rel in ("../eSim-master/eSim-master", "../eSim-master", "eSim-master", "../eSim"):
        candidates.append(((cwd / rel).resolve(), "sibling_path"))

    # 4. Standard search paths
    for p in CANDIDATE_SEARCH_PATHS:
        candidates.append((p.resolve(), "standard_path"))

    # Evaluate candidates
    for cand_path, source in candidates:
        if not cand_path.is_dir():
            continue

        src_dir = cand_path / "src"
        ver_file = cand_path / "VERSION"

        # eSim root must have src/ and VERSION file
        if src_dir.is_dir() and ver_file.is_file():
            version_str = "unknown"
            try:
                version_str = ver_file.read_text(encoding="utf-8", errors="replace").strip()
            except Exception:
                pass

            ex_dir = cand_path / "Examples"
            examples_dir = ex_dir if ex_dir.is_dir() else None

            lib_dir = cand_path / "library"
            library_dir = lib_dir if lib_dir.is_dir() else None

            return ESimInstallation(
                root=cand_path,
                version=version_str,
                src_dir=src_dir,
                examples_dir=examples_dir,
                library_dir=library_dir,
                is_valid=True,
                detection_source=source,
            )

    return ESimInstallation(
        root=None,
        version="unknown",
        src_dir=None,
        examples_dir=None,
        library_dir=None,
        is_valid=False,
        detection_source="none",
    )


def inspect_esim_toolchain(esim_install: Optional[ESimInstallation] = None) -> ESimToolchainReport:
    """Safely inspect eSim's own toolchain configuration and flow status.

    Integrates with eSim's `maker.CosimConfig` and `maker.ToolchainCheck`
    mechanisms without modifying eSim source code.
    """
    if esim_install is None or not esim_install.is_valid:
        esim_install = detect_esim_installation()

    if not esim_install.is_valid or not esim_install.src_dir:
        return ESimToolchainReport(
            installed=False,
            esim_version="unknown",
            resolved_ngspice=None,
            codemodel_dir=None,
            raw_report="eSim installation not detected on system.",
        )

    src_path_str = str(esim_install.src_dir)
    added_to_path = False
    if src_path_str not in sys.path:
        sys.path.insert(0, src_path_str)
        added_to_path = True

    try:
        cosim_cfg = None
        toolchain_check = None

        try:
            cosim_cfg = importlib.import_module("maker.CosimConfig")
            toolchain_check = importlib.import_module("maker.ToolchainCheck")
        except Exception as exc:
            logger.debug("Could not import eSim maker modules: %s", exc)

        resolved_ngspice = None
        codemodel_dir = None
        flow_status: dict[str, bool] = {}
        flow_failures: dict[str, list[dict[str, str]]] = {}
        checks_list: list[dict[str, Any]] = []
        raw_report = ""

        if cosim_cfg:
            try:
                resolved_ngspice = cosim_cfg.ngspice_binary()
                codemodel_dir = cosim_cfg.ngspice_codemodel_dir()
            except Exception as exc:
                logger.debug("Error querying CosimConfig: %s", exc)

        if toolchain_check:
            try:
                raw_report = toolchain_check.report()
                checks = toolchain_check.run_checks()
                for c in checks:
                    checks_list.append(
                        {
                            "key": c.key,
                            "label": c.label,
                            "ok": c.ok,
                            "path": c.path,
                            "detail": getattr(c, "detail", ""),
                            "hint": getattr(c, "hint", ""),
                        }
                    )

                for flow in ("simulation", "verifier", "dcosim", "ngveri", "nghdl"):
                    flow_status[flow] = toolchain_check.ok_for(flow)
                    fails = toolchain_check.failures(flow)
                    flow_failures[flow] = [
                        {"key": f.key, "label": f.label, "hint": f.hint} for f in fails
                    ]
            except Exception as exc:
                logger.debug("Error running ToolchainCheck: %s", exc)

        return ESimToolchainReport(
            installed=True,
            esim_version=esim_install.version,
            resolved_ngspice=resolved_ngspice,
            codemodel_dir=codemodel_dir,
            flow_status=flow_status,
            flow_failures=flow_failures,
            checks=checks_list,
            raw_report=raw_report,
        )
    finally:
        if added_to_path and src_path_str in sys.path:
            try:
                sys.path.remove(src_path_str)
            except ValueError:
                pass


def check_gui_capabilities() -> dict[str, Any]:
    """Inspect whether interactive GUI capabilities (PyQt6 / display server) are available."""
    pyqt6_available = False
    try:
        importlib.import_module("PyQt6")
        pyqt6_available = True
    except Exception:
        pass

    display_available = False
    if sys.platform == "win32":
        display_available = True  # Windows desktop always has interactive session unless service
    else:
        display_available = bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))

    can_run_gui = pyqt6_available and display_available

    reason = None
    if not can_run_gui:
        reasons = []
        if not pyqt6_available:
            reasons.append("PyQt6 module is not installed")
        if not display_available:
            reasons.append("DISPLAY/Wayland environment variable is not set (headless)")
        reason = "; ".join(reasons)

    return {
        "pyqt6_available": pyqt6_available,
        "display_available": display_available,
        "gui_supported": can_run_gui,
        "reason": reason,
    }


def run_esim_simulation_workflow(
    esim_install: Optional[ESimInstallation] = None,
    project_name: str = "RC",
    timeout: float = 20.0,
    ngspice_bin: Optional[str] = None,
) -> ESimWorkflowResult:
    """Execute the genuine eSim application simulation workflow.

    Uses an actual eSim project (e.g. Examples/RC) with eSim's exact netlist deck
    and execution parameters, validating all expected eSim simulation artifacts.
    """
    import time

    start_time = time.perf_counter()

    if esim_install is None or not esim_install.is_valid:
        esim_install = detect_esim_installation()

    if not esim_install.is_valid or not esim_install.root:
        return ESimWorkflowResult(
            success=False,
            workflow_level="headless_application_workflow",
            project=project_name,
            ngspice_bin=ngspice_bin or "unknown",
            returncode=-1,
            raw_file_generated=False,
            raw_file_size=0,
            plot_data_generated=False,
            plot_data_rows=0,
            duration_ms=0.0,
            error_message="eSim installation directory not found.",
        )

    # Locate target project directory inside eSim Examples
    examples_dir = esim_install.examples_dir or (esim_install.root / "Examples")
    project_dir = examples_dir / project_name
    if not project_dir.is_dir():
        return ESimWorkflowResult(
            success=False,
            workflow_level="headless_application_workflow",
            project=project_name,
            ngspice_bin=ngspice_bin or "unknown",
            returncode=-1,
            raw_file_generated=False,
            raw_file_size=0,
            plot_data_generated=False,
            plot_data_rows=0,
            duration_ms=0.0,
            error_message=f"eSim project directory not found: {project_dir}",
        )

    # Verify essential eSim project files
    proj_anchor = project_dir / f"{project_name}.proj"
    cir_file = project_dir / f"{project_name}.cir"
    cir_out_file = project_dir / f"{project_name}.cir.out"

    if not cir_out_file.is_file():
        # Fall back to .cir if .cir.out not present
        if not cir_file.is_file():
            return ESimWorkflowResult(
                success=False,
                workflow_level="headless_application_workflow",
                project=project_name,
                ngspice_bin=ngspice_bin or "unknown",
                returncode=-1,
                raw_file_generated=False,
                raw_file_size=0,
                plot_data_generated=False,
                plot_data_rows=0,
                duration_ms=0.0,
                error_message=f"Neither {cir_out_file.name} nor {cir_file.name} found in {project_dir}",
            )
        target_netlist_name = cir_file.name
    else:
        target_netlist_name = cir_out_file.name

    # Resolve simulator binary
    if not ngspice_bin:
        # Check CosimConfig if importable
        toolchain_rep = inspect_esim_toolchain(esim_install)
        ngspice_bin = toolchain_rep.resolved_ngspice

        if not ngspice_bin or not shutil.which(ngspice_bin):
            ngspice_bin = shutil.which("ngspice") or shutil.which("ngspice.exe")

    if not ngspice_bin:
        return ESimWorkflowResult(
            success=False,
            workflow_level="headless_application_workflow",
            project=project_name,
            ngspice_bin="none",
            returncode=-1,
            raw_file_generated=False,
            raw_file_size=0,
            plot_data_generated=False,
            plot_data_rows=0,
            duration_ms=0.0,
            error_message="Ngspice executable could not be resolved by eSim or found on PATH.",
        )

    # Inspect GUI capabilities
    gui_info = check_gui_capabilities()

    # Create an isolated temporary sandbox copying project files to avoid mutating original eSim repo
    with tempfile.TemporaryDirectory(prefix="esim_workflow_") as temp_dir:
        temp_proj_dir = Path(temp_dir) / project_name
        temp_proj_dir.mkdir(parents=True, exist_ok=True)

        for item in project_dir.iterdir():
            if item.is_file():
                try:
                    shutil.copy2(item, temp_proj_dir / item.name)
                except Exception:
                    pass

        netlist_path = temp_proj_dir / target_netlist_name
        raw_file_path = temp_proj_dir / f"{project_name}.raw"

        # Construct arguments matching eSim's NgspiceWidget._prepare_ngspice_arguments
        # Standard analog simulation: ['-b', '-r', raw_file, netlist]
        cmd = [ngspice_bin, "-b", "-r", str(raw_file_path), str(netlist_path)]

        try:
            proc = subprocess.run(
                cmd,
                cwd=str(temp_proj_dir),
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return ESimWorkflowResult(
                success=False,
                workflow_level="headless_application_workflow",
                project=project_name,
                ngspice_bin=ngspice_bin,
                returncode=-1,
                raw_file_generated=False,
                raw_file_size=0,
                plot_data_generated=False,
                plot_data_rows=0,
                duration_ms=(time.perf_counter() - start_time) * 1000,
                error_message=f"eSim simulation timed out after {timeout} seconds.",
                gui_verified=False,
                gui_limitation_reason=gui_info["reason"],
            )
        except Exception as exc:
            return ESimWorkflowResult(
                success=False,
                workflow_level="headless_application_workflow",
                project=project_name,
                ngspice_bin=ngspice_bin,
                returncode=-1,
                raw_file_generated=False,
                raw_file_size=0,
                plot_data_generated=False,
                plot_data_rows=0,
                duration_ms=(time.perf_counter() - start_time) * 1000,
                error_message=f"Failed executing simulation subprocess: {exc}",
                gui_verified=False,
                gui_limitation_reason=gui_info["reason"],
            )

        duration_ms = (time.perf_counter() - start_time) * 1000

        # Validate eSim simulation outputs
        raw_generated = raw_file_path.is_file()
        raw_size = raw_file_path.stat().st_size if raw_generated else 0

        # eSim control card produces plot_data_v.txt
        plot_v_path = temp_proj_dir / "plot_data_v.txt"
        plot_data_generated = plot_v_path.is_file()
        plot_rows = 0
        samples: dict[str, float] = {}

        if plot_data_generated:
            try:
                lines = plot_v_path.read_text(encoding="utf-8", errors="replace").splitlines()
                data_lines = [ln.strip() for ln in lines if ln.strip() and ln.strip()[0].isdigit()]
                plot_rows = len(data_lines)

                # Extract sample transient voltages from rows
                if data_lines:
                    # Row 0
                    p0 = re.split(r"\s+", data_lines[0])
                    if len(p0) >= 4:
                        samples["t0"] = float(p0[1])
                        samples["v_in_0"] = float(p0[2])
                        samples["v_out_0"] = float(p0[3])

                    # Mid row
                    mid_idx = len(data_lines) // 2
                    pmid = re.split(r"\s+", data_lines[mid_idx])
                    if len(pmid) >= 4:
                        samples["t_mid"] = float(pmid[1])
                        samples["v_in_mid"] = float(pmid[2])
                        samples["v_out_mid"] = float(pmid[3])

                    # Last row
                    plast = re.split(r"\s+", data_lines[-1])
                    if len(plast) >= 4:
                        samples["t_last"] = float(plast[1])
                        samples["v_in_last"] = float(plast[2])
                        samples["v_out_last"] = float(plast[3])
            except Exception as exc:
                logger.debug("Error parsing plot_data_v.txt: %s", exc)

        # Success criteria:
        # 1. Process exit code is 0
        # 2. Rawfile was generated with non-zero size
        # 3. plot_data_v.txt was created and has data rows
        workflow_success = (
            proc.returncode == 0
            and raw_generated
            and raw_size > 0
            and plot_data_generated
            and plot_rows > 0
        )

        error_msg = None
        if not workflow_success:
            err_parts = []
            if proc.returncode != 0:
                err_parts.append(f"exit code {proc.returncode}")
            if not raw_generated or raw_size == 0:
                err_parts.append("raw file was not generated or is empty")
            if not plot_data_generated or plot_rows == 0:
                err_parts.append("plot_data_v.txt was not generated or has no data")
            error_msg = f"eSim workflow failed: {'; '.join(err_parts)}"

        return ESimWorkflowResult(
            success=workflow_success,
            workflow_level="headless_application_workflow",
            project=project_name,
            ngspice_bin=ngspice_bin,
            returncode=proc.returncode,
            raw_file_generated=raw_generated,
            raw_file_size=raw_size,
            plot_data_generated=plot_data_generated,
            plot_data_rows=plot_rows,
            sample_values=samples,
            duration_ms=duration_ms,
            error_message=error_msg,
            gui_verified=False,
            gui_limitation_reason=gui_info["reason"],
            stdout_snippet=(proc.stdout or "")[:400],
        )
