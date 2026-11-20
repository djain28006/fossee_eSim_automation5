"""Tool discovery chain implementation for esim-tm."""

from dataclasses import asdict, dataclass
import logging
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Any, Optional

from esim_tm.versions import normalise

logger = logging.getLogger(__name__)


@dataclass
class TraceRecord:
    """Record of a single step evaluation in the discovery chain."""

    step: str
    outcome: str  # MATCH, FAILED, SKIPPED, NOT_FOUND
    reason: str

    def to_dict(self) -> dict[str, str]:
        """Convert record to dictionary."""
        return asdict(self)


@dataclass
class DiscoveryResult:
    """Result of discovering an external tool."""

    tool: str
    status: str  # FOUND, FOUND_BROKEN, NOT_INSTALLED
    path: Optional[str]
    raw_version: Optional[str]
    normalised_version: Optional[str]
    source: Optional[str]
    trace: list[TraceRecord]

    def to_dict(self) -> dict[str, Any]:
        """Convert result to dictionary representation."""
        return {
            "tool": self.tool,
            "status": self.status,
            "path": self.path,
            "raw_version": self.raw_version,
            "normalised_version": self.normalised_version,
            "source": self.source,
            "trace": [t.to_dict() for t in self.trace],
        }


def validate_candidate(
    candidate_path: str,
    version_cmd: list[str],
    version_regex: str,
    timeout: int,
    granularity: str = "minor",
) -> tuple[bool, Optional[str], Optional[str], str]:
    """Validate a candidate executable by running version command and checking regex.

    Args:
        candidate_path: Path to executable.
        version_cmd: Command list template from tool configuration.
        version_regex: Regular expression to match version output.
        timeout: Execution timeout in seconds.
        granularity: Version normalisation granularity ('minor' or 'major').

    Returns:
        Tuple of (is_valid, raw_version, normalised_version, failure_reason).
    """
    if not candidate_path or not os.path.isfile(candidate_path):
        return False, None, None, f"File not found: {candidate_path}"

    if not version_cmd:
        return False, None, None, "No version_cmd defined"

    # Substitute candidate executable for command head
    cmd = [candidate_path] + list(version_cmd[1:])

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return False, None, None, f"Version command timed out after {timeout}s"
    except PermissionError as exc:
        return False, None, None, f"Permission denied executing binary: {exc}"
    except OSError as exc:
        return False, None, None, f"OS error executing binary: {exc}"
    except Exception as exc:
        return False, None, None, f"Unexpected error during execution: {exc}"

    if proc.returncode != 0:
        return False, None, None, f"Process exited with non-zero exit code {proc.returncode}"

    output = f"{proc.stdout or ''}\n{proc.stderr or ''}"
    match = re.search(version_regex, output)
    if not match:
        return False, None, None, f"Version regex did not match command output: {output[:100]!r}"

    raw_ver = match.group(1) if match.groups() else match.group(0)
    norm_ver = normalise(raw_ver, granularity=granularity)
    return True, raw_ver, norm_ver, "Validation succeeded"


def _search_winreg(tool_name: str, bin_name: str) -> list[str]:
    """Search Windows registry for candidate tool executable paths."""
    if sys.platform != "win32":
        return []

    try:
        import winreg  # type: ignore[import-not-found]
    except ImportError:
        logger.debug("winreg import unavailable")
        return []

    candidates: list[str] = []
    names_to_try = [bin_name, f"{bin_name}.exe", tool_name, f"{tool_name}.exe"]

    # 1. App Paths: HKLM & HKCU
    for hkey in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for name in names_to_try:
            sub_path = f"SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\App Paths\\{name}"
            try:
                with winreg.OpenKey(hkey, sub_path) as key:
                    val, _ = winreg.QueryValueEx(key, "")
                    if val and os.path.isfile(str(val)):
                        candidates.append(str(val))
            except (FileNotFoundError, OSError, PermissionError):
                pass

    # 2. Uninstall keys
    for hkey in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for sub in (
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
            r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall",
        ):
            try:
                with winreg.OpenKey(hkey, sub) as key:
                    num_subkeys = winreg.QueryInfoKey(key)[0]
                    for i in range(num_subkeys):
                        try:
                            subkey_name = winreg.EnumKey(key, i)
                            with winreg.OpenKey(key, subkey_name) as app_key:
                                try:
                                    disp_name, _ = winreg.QueryValueEx(app_key, "DisplayName")
                                except FileNotFoundError:
                                    continue
                                if tool_name.lower() in str(disp_name).lower():
                                    try:
                                        loc, _ = winreg.QueryValueEx(app_key, "InstallLocation")
                                        if loc and os.path.isdir(str(loc)):
                                            for n in names_to_try:
                                                for sub_cand in (
                                                    os.path.join(str(loc), n),
                                                    os.path.join(str(loc), "bin", n),
                                                ):
                                                    if os.path.isfile(sub_cand):
                                                        candidates.append(sub_cand)
                                    except FileNotFoundError:
                                        pass
                        except (FileNotFoundError, OSError, PermissionError):
                            continue
            except (FileNotFoundError, OSError, PermissionError):
                pass

    return list(dict.fromkeys(candidates))


def _bounded_search(
    search_dirs: list[str],
    target_names: set[str],
    max_depth: int = 3,
) -> list[str]:
    """Search bounded directory trees up to max_depth."""
    candidates: list[str] = []
    target_names_lower = {t.lower() for t in target_names}

    for base_dir in search_dirs:
        try:
            base_path = Path(base_dir).resolve()
            if not base_path.is_dir():
                continue

            base_depth = len(base_path.parts)
            for root, dirs, files in os.walk(str(base_path), followlinks=False):
                current_depth = len(Path(root).parts) - base_depth
                if current_depth >= max_depth:
                    dirs.clear()  # Do not recurse beyond max_depth

                for file_name in files:
                    if file_name.lower() in target_names_lower:
                        full_path = os.path.join(root, file_name)
                        candidates.append(full_path)
        except (PermissionError, OSError) as exc:
            logger.debug("Error during bounded search in %s: %s", base_dir, exc)
            continue

    return candidates


def _query_dpkg(apt_package: str, target_names: set[str], timeout: int) -> list[str]:
    """Query dpkg on Linux for package files."""
    try:
        proc = subprocess.run(
            ["dpkg", "-L", apt_package],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        if proc.returncode != 0:
            return []
        candidates = []
        for line in proc.stdout.splitlines():
            path = line.strip()
            if os.path.isfile(path) and os.path.basename(path).lower() in target_names:
                candidates.append(path)
        return candidates
    except Exception as exc:
        logger.debug("dpkg query failed for %s: %s", apt_package, exc)
        return []


def _query_brew(brew_package: str, bin_name: str, timeout: int) -> list[str]:
    """Query Homebrew on macOS for package prefix."""
    try:
        proc = subprocess.run(
            ["brew", "--prefix", brew_package],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        if proc.returncode != 0:
            return []
        prefix = proc.stdout.strip()
        candidate = os.path.join(prefix, "bin", bin_name)
        return [candidate] if os.path.isfile(candidate) else []
    except Exception as exc:
        logger.debug("brew query failed for %s: %s", brew_package, exc)
        return []


def _query_choco(choco_package: str, target_names: set[str]) -> list[str]:
    """Query Chocolatey on Windows for package executables."""
    choco_base = os.environ.get("ChocolateyInstall", r"C:\ProgramData\chocolatey")
    choco_bin = Path(choco_base) / "bin"
    candidates = []
    if choco_bin.is_dir():
        for name in target_names:
            p = choco_bin / name
            if p.is_file():
                candidates.append(str(p))
    return candidates


def discover_tool(
    tool_name: str,
    tool_cfg: dict[str, Any],
    settings: Optional[dict[str, Any]] = None,
    overrides: Optional[dict[str, Any]] = None,
) -> DiscoveryResult:
    """Run the 7-stage discovery chain for a single tool.

    Chain steps:
    1. User override path from esim-tm.toml
    2. shutil.which
    3. Default paths for current OS from tools.toml
    4. Package manager query (dpkg -L / choco / brew --prefix)
    5. Windows registry via winreg
    6. Bounded search of settings.discovery_search_dirs (max depth 3)
    7. Otherwise NOT_INSTALLED

    Args:
        tool_name: Name of the tool.
        tool_cfg: Tool configuration dictionary.
        settings: Operational settings.
        overrides: Optional user overrides dictionary.

    Returns:
        DiscoveryResult dataclass containing outcome, path, versions, and trace.
    """
    settings = settings or {}
    overrides = overrides or {}
    timeout = int(settings.get("version_cmd_timeout_seconds", 5))
    granularity = str(settings.get("fingerprint_granularity", "minor"))

    version_cmd = list(tool_cfg.get("version_cmd", []))
    version_regex = str(tool_cfg.get("version_regex", ""))
    bin_name = version_cmd[0] if version_cmd else tool_name

    target_names = {bin_name, tool_name}
    if sys.platform.startswith("win"):
        target_names.update({f"{t}.exe" for t in list(target_names)})
        target_names.update({f"{t}.bat" for t in list(target_names)})

    trace: list[TraceRecord] = []
    broken_candidate: Optional[str] = None

    # Step 1: User override path from esim-tm.toml
    override_path = None
    if isinstance(overrides.get("tools"), dict):
        tool_override = overrides["tools"].get(tool_name)
        if isinstance(tool_override, dict):
            override_path = tool_override.get("path")
        elif isinstance(tool_override, str):
            override_path = tool_override
    if not override_path and isinstance(overrides.get(tool_name), dict):
        override_path = overrides[tool_name].get("path")
    if not override_path and "path" in tool_cfg:
        override_path = tool_cfg["path"]

    if override_path:
        is_valid, raw, norm, reason = validate_candidate(
            override_path, version_cmd, version_regex, timeout, granularity
        )
        if is_valid:
            trace.append(TraceRecord("override", "MATCH", f"Valid tool found at {override_path}"))
            return DiscoveryResult(tool_name, "FOUND", override_path, raw, norm, "override", trace)
        trace.append(TraceRecord("override", "FAILED", f"Candidate {override_path} invalid: {reason}"))
        broken_candidate = override_path
    else:
        trace.append(TraceRecord("override", "SKIPPED", "No user override path specified"))

    # Step 2: shutil.which
    which_candidates = [bin_name]
    if tool_name == "python":
        which_candidates.extend(["python3", "python"])
    elif tool_name == "kicad":
        which_candidates.extend(["kicad-cli", "kicad"])

    found_which = False
    for candidate_name in which_candidates:
        cand_path = shutil.which(candidate_name)
        if cand_path:
            found_which = True
            is_valid, raw, norm, reason = validate_candidate(
                cand_path, version_cmd, version_regex, timeout, granularity
            )
            if is_valid:
                trace.append(TraceRecord("which", "MATCH", f"Valid tool found in PATH at {cand_path}"))
                return DiscoveryResult(tool_name, "FOUND", cand_path, raw, norm, "which", trace)
            trace.append(TraceRecord("which", "FAILED", f"Candidate {cand_path} invalid: {reason}"))
            if not broken_candidate:
                broken_candidate = cand_path

    if not found_which:
        trace.append(TraceRecord("which", "NOT_FOUND", "Binary not found in system PATH"))

    # Step 3: Default paths for current OS
    if sys.platform.startswith("linux"):
        default_paths = tool_cfg.get("default_paths_linux", [])
    elif sys.platform.startswith("win"):
        default_paths = tool_cfg.get("default_paths_windows", [])
    elif sys.platform == "darwin":
        default_paths = tool_cfg.get("default_paths_mac", [])
    else:
        default_paths = []

    if not default_paths:
        trace.append(TraceRecord("default_paths", "SKIPPED", f"No default paths configured for OS '{sys.platform}'"))
    else:
        matched_default = False
        for cand in default_paths:
            cand_expanded = os.path.expandvars(os.path.expanduser(cand))
            if os.path.isfile(cand_expanded):
                is_valid, raw, norm, reason = validate_candidate(
                    cand_expanded, version_cmd, version_regex, timeout, granularity
                )
                if is_valid:
                    trace.append(TraceRecord("default_paths", "MATCH", f"Valid tool found at {cand_expanded}"))
                    return DiscoveryResult(tool_name, "FOUND", cand_expanded, raw, norm, "default_paths", trace)
                trace.append(TraceRecord("default_paths", "FAILED", f"Candidate {cand_expanded} invalid: {reason}"))
                if not broken_candidate:
                    broken_candidate = cand_expanded
                matched_default = True

        if not matched_default:
            trace.append(TraceRecord("default_paths", "NOT_FOUND", "No default paths existed on filesystem"))

    # Step 4: Package manager query
    if sys.platform.startswith("linux"):
        if not shutil.which("dpkg"):
            trace.append(TraceRecord("package_manager", "SKIPPED", "dpkg absent on system"))
        else:
            apt_pkg = tool_cfg.get("apt_package")
            if not apt_pkg:
                trace.append(TraceRecord("package_manager", "SKIPPED", "No apt_package defined"))
            else:
                pkg_cands = _query_dpkg(apt_pkg, target_names, timeout)
                found_pkg_cand = False
                for cand in pkg_cands:
                    found_pkg_cand = True
                    is_valid, raw, norm, reason = validate_candidate(
                        cand, version_cmd, version_regex, timeout, granularity
                    )
                    if is_valid:
                        trace.append(TraceRecord("package_manager", "MATCH", f"Found via dpkg at {cand}"))
                        return DiscoveryResult(tool_name, "FOUND", cand, raw, norm, "package_manager", trace)
                    trace.append(TraceRecord("package_manager", "FAILED", f"Candidate {cand} invalid: {reason}"))
                    if not broken_candidate:
                        broken_candidate = cand
                if not found_pkg_cand:
                    trace.append(TraceRecord("package_manager", "NOT_FOUND", f"Package '{apt_pkg}' not installed via dpkg"))
    elif sys.platform.startswith("win"):
        if not shutil.which("choco"):
            trace.append(TraceRecord("package_manager", "SKIPPED", "choco absent on system"))
        else:
            choco_pkg = tool_cfg.get("choco_package")
            if not choco_pkg:
                trace.append(TraceRecord("package_manager", "SKIPPED", "No choco_package defined"))
            else:
                pkg_cands = _query_choco(choco_pkg, target_names)
                found_pkg_cand = False
                for cand in pkg_cands:
                    found_pkg_cand = True
                    is_valid, raw, norm, reason = validate_candidate(
                        cand, version_cmd, version_regex, timeout, granularity
                    )
                    if is_valid:
                        trace.append(TraceRecord("package_manager", "MATCH", f"Found via Chocolatey at {cand}"))
                        return DiscoveryResult(tool_name, "FOUND", cand, raw, norm, "package_manager", trace)
                    trace.append(TraceRecord("package_manager", "FAILED", f"Candidate {cand} invalid: {reason}"))
                    if not broken_candidate:
                        broken_candidate = cand
                if not found_pkg_cand:
                    trace.append(TraceRecord("package_manager", "NOT_FOUND", f"Chocolatey package '{choco_pkg}' not installed"))
    elif sys.platform == "darwin":
        if not shutil.which("brew"):
            trace.append(TraceRecord("package_manager", "SKIPPED", "brew absent on system"))
        else:
            brew_pkg = tool_cfg.get("brew_package")
            if not brew_pkg:
                trace.append(TraceRecord("package_manager", "SKIPPED", "No brew_package defined"))
            else:
                pkg_cands = _query_brew(brew_pkg, bin_name, timeout)
                found_pkg_cand = False
                for cand in pkg_cands:
                    found_pkg_cand = True
                    is_valid, raw, norm, reason = validate_candidate(
                        cand, version_cmd, version_regex, timeout, granularity
                    )
                    if is_valid:
                        trace.append(TraceRecord("package_manager", "MATCH", f"Found via Homebrew at {cand}"))
                        return DiscoveryResult(tool_name, "FOUND", cand, raw, norm, "package_manager", trace)
                    trace.append(TraceRecord("package_manager", "FAILED", f"Candidate {cand} invalid: {reason}"))
                    if not broken_candidate:
                        broken_candidate = cand
                if not found_pkg_cand:
                    trace.append(TraceRecord("package_manager", "NOT_FOUND", f"Homebrew package '{brew_pkg}' not installed"))
    else:
        trace.append(TraceRecord("package_manager", "SKIPPED", "Unsupported platform for package manager query"))

    # Step 5: Windows registry via winreg
    if sys.platform != "win32":
        trace.append(TraceRecord("registry", "SKIPPED", "Windows registry only applicable on Windows"))
    else:
        reg_cands = _search_winreg(tool_name, bin_name)
        if not reg_cands:
            trace.append(TraceRecord("registry", "NOT_FOUND", "No registry entries found"))
        else:
            for cand in reg_cands:
                is_valid, raw, norm, reason = validate_candidate(
                    cand, version_cmd, version_regex, timeout, granularity
                )
                if is_valid:
                    trace.append(TraceRecord("registry", "MATCH", f"Found via registry at {cand}"))
                    return DiscoveryResult(tool_name, "FOUND", cand, raw, norm, "registry", trace)
                trace.append(TraceRecord("registry", "FAILED", f"Candidate {cand} invalid: {reason}"))
                if not broken_candidate:
                    broken_candidate = cand

    # Step 6: Bounded search of settings.discovery_search_dirs
    search_dirs = settings.get("discovery_search_dirs", [])
    if not search_dirs:
        trace.append(TraceRecord("bounded_search", "SKIPPED", "No discovery_search_dirs configured"))
    else:
        bounded_cands = _bounded_search(search_dirs, target_names, max_depth=3)
        if not bounded_cands:
            trace.append(TraceRecord("bounded_search", "NOT_FOUND", "No candidates found in bounded search dirs"))
        else:
            for cand in bounded_cands:
                is_valid, raw, norm, reason = validate_candidate(
                    cand, version_cmd, version_regex, timeout, granularity
                )
                if is_valid:
                    trace.append(TraceRecord("bounded_search", "MATCH", f"Found via bounded search at {cand}"))
                    return DiscoveryResult(tool_name, "FOUND", cand, raw, norm, "bounded_search", trace)
                trace.append(TraceRecord("bounded_search", "FAILED", f"Candidate {cand} invalid: {reason}"))
                if not broken_candidate:
                    broken_candidate = cand

    # Step 7: Final status evaluation
    if broken_candidate:
        status = "FOUND_BROKEN"
        path = broken_candidate
        trace.append(TraceRecord("summary", "FOUND_BROKEN", f"Candidate found at {broken_candidate} but failed validation"))
    else:
        status = "NOT_INSTALLED"
        path = None
        trace.append(TraceRecord("summary", "NOT_INSTALLED", "Tool not found through any discovery step"))

    return DiscoveryResult(
        tool=tool_name,
        status=status,
        path=path,
        raw_version=None,
        normalised_version=None,
        source=None,
        trace=trace,
    )


def discover_all_tools(
    tools_cfg: dict[str, Any],
    settings: Optional[dict[str, Any]] = None,
    overrides: Optional[dict[str, Any]] = None,
) -> dict[str, DiscoveryResult]:
    """Run discovery for all configured tools.

    Args:
        tools_cfg: Mapping of tool names to their configuration tables.
        settings: Operational settings.
        overrides: Optional user overrides dictionary.

    Returns:
        Mapping of tool name to DiscoveryResult.
    """
    results: dict[str, DiscoveryResult] = {}
    for tool_name, tool_cfg in tools_cfg.items():
        if not isinstance(tool_cfg, dict):
            continue
        results[tool_name] = discover_tool(tool_name, tool_cfg, settings, overrides)
    return results
