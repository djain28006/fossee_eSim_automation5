"""Safe, reversible user-level PATH management and configuration validation for esim-tm."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import sys
from typing import Any, Optional

from esim_tm.config import load_user_override

logger = logging.getLogger(__name__)

SYSTEM_CRITICAL_DIRS_POSIX = {
    "/bin",
    "/sbin",
    "/usr/bin",
    "/usr/sbin",
    "/usr/local/bin",
    "/usr/local/sbin",
}

SYSTEM_CRITICAL_DIRS_WIN = {
    "c:\\windows",
    "c:\\windows\\system32",
    "c:\\windows\\syswow64",
}


@dataclass
class PathEntry:
    """Represents a single entry in PATH."""

    path: str
    exists: bool
    is_critical: bool
    tools_found: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "exists": self.exists,
            "is_critical": self.is_critical,
            "tools_found": self.tools_found,
        }


@dataclass
class ConfigValidationResult:
    """Outcome of validating user override configuration."""

    is_valid: bool
    override_file: Optional[str]
    exists: bool
    tools_checked: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "is_valid": self.is_valid,
            "override_file": self.override_file,
            "exists": self.exists,
            "tools_checked": self.tools_checked,
            "warnings": self.warnings,
            "errors": self.errors,
        }


def _norm_path(p: str) -> str:
    """Normalise path string for comparison."""
    clean = os.path.expanduser(p.strip().rstrip("/\\"))
    if sys.platform == "win32":
        return os.path.normcase(os.path.normpath(clean))
    return os.path.normpath(clean)


def is_critical_directory(p: str) -> bool:
    """Check if directory is a protected operating system system directory."""
    norm = _norm_path(p)
    if sys.platform == "win32":
        for crit in SYSTEM_CRITICAL_DIRS_WIN:
            if norm == _norm_path(crit):
                return True
    else:
        for crit in SYSTEM_CRITICAL_DIRS_POSIX:
            if norm == _norm_path(crit):
                return True
    return False


def get_current_path_entries() -> list[str]:
    """Retrieve list of current PATH entries preserving order."""
    raw_path = os.environ.get("PATH", "")
    if not raw_path:
        return []
    entries = []
    for item in raw_path.split(os.pathsep):
        cleaned = item.strip()
        if cleaned and cleaned not in entries:
            entries.append(cleaned)
    return entries


def inspect_path(tools_cfg: Optional[dict[str, Any]] = None) -> list[PathEntry]:
    """Inspect all directories in PATH, checking existence and eSim tool binaries."""
    entries = get_current_path_entries()
    results: list[PathEntry] = []

    # Map known binaries to check
    known_binaries: dict[str, str] = {}
    if tools_cfg:
        for t_name, t_val in tools_cfg.items():
            if isinstance(t_val, dict):
                v_cmd = t_val.get("version_cmd", [])
                if v_cmd and isinstance(v_cmd, list):
                    bin_name = Path(v_cmd[0]).name
                    known_binaries[bin_name] = t_name

    for e in entries:
        p_obj = Path(e)
        exists = p_obj.is_dir()
        is_crit = is_critical_directory(e)
        found: list[str] = []

        if exists and known_binaries:
            for b_name, t_name in known_binaries.items():
                cand = p_obj / b_name
                cand_exe = p_obj / f"{b_name}.exe" if sys.platform == "win32" else None
                if cand.is_file() or (cand_exe and cand_exe.is_file()):
                    found.append(t_name)

        results.append(
            PathEntry(
                path=e,
                exists=exists,
                is_critical=is_crit,
                tools_found=sorted(found),
            )
        )

    return results


def add_path_entry(
    candidate_dir: str,
    prepend: bool = True,
    dry_run: bool = False,
    session_only: bool = True,
) -> tuple[bool, str, list[str]]:
    """Safely add a tool directory to PATH, preventing duplicates and preserving order.

    Args:
        candidate_dir: Directory path to add.
        prepend: If True, place at front of PATH; else append.
        dry_run: If True, do not modify environment.
        session_only: Apply changes to current process session only (opt-in safe).

    Returns:
        Tuple of (success, message, resulting_path_list).
    """
    clean_dir = os.path.expanduser(candidate_dir.strip())
    if not clean_dir:
        return False, "Directory path cannot be empty", get_current_path_entries()

    p_obj = Path(clean_dir)
    if not p_obj.is_dir():
        return False, f"Directory does not exist on disk: {clean_dir}", get_current_path_entries()

    current_entries = get_current_path_entries()
    norm_candidate = _norm_path(clean_dir)

    for existing in current_entries:
        if _norm_path(existing) == norm_candidate:
            return False, f"Directory is already present in PATH: {existing}", current_entries

    new_entries = [clean_dir] + current_entries if prepend else current_entries + [clean_dir]
    new_path_str = os.pathsep.join(new_entries)

    if not dry_run and session_only:
        os.environ["PATH"] = new_path_str
        logger.info("Added '%s' to current session PATH", clean_dir)

    pos_str = "prepended to" if prepend else "appended to"
    prefix = "[dry-run] Would be" if dry_run else "Successfully"
    msg = f"{prefix} {pos_str} PATH: {clean_dir}"
    return True, msg, new_entries


def remove_path_entry(
    target_dir: str,
    dry_run: bool = False,
    session_only: bool = True,
) -> tuple[bool, str, list[str]]:
    """Safely remove a directory from PATH with protection against critical system directories.

    Args:
        target_dir: Directory to remove.
        dry_run: If True, do not modify environment.
        session_only: Apply changes to current process session only.

    Returns:
        Tuple of (success, message, resulting_path_list).
    """
    clean_dir = os.path.expanduser(target_dir.strip())
    if not clean_dir:
        return False, "Target directory cannot be empty", get_current_path_entries()

    if is_critical_directory(clean_dir):
        return False, f"Refusing to remove critical system directory from PATH: {clean_dir}", get_current_path_entries()

    current_entries = get_current_path_entries()
    norm_target = _norm_path(clean_dir)

    matching_idx = None
    for idx, e in enumerate(current_entries):
        if _norm_path(e) == norm_target:
            matching_idx = idx
            break

    if matching_idx is None:
        return False, f"Directory not found in PATH: {clean_dir}", current_entries

    removed = current_entries.pop(matching_idx)
    new_path_str = os.pathsep.join(current_entries)

    if not dry_run and session_only:
        os.environ["PATH"] = new_path_str
        logger.info("Removed '%s' from current session PATH", removed)

    prefix = "[dry-run] Would remove" if dry_run else "Successfully removed"
    msg = f"{prefix} from PATH: {removed}"
    return True, msg, current_entries


def generate_export_snippet(path_entries: list[str], shell: str = "auto") -> str:
    """Generate sourceable shell export snippet for current or modified PATH entries."""
    if shell == "auto":
        shell = "ps1" if sys.platform == "win32" else "sh"

    new_val = os.pathsep.join(path_entries)

    if shell in ("ps1", "powershell"):
        return f'$env:PATH = "{new_val}"'
    elif shell in ("cmd", "batch"):
        return f"set PATH={new_val}"
    else:  # sh, bash, zsh
        return f'export PATH="{new_val}"'


def get_default_backup_path() -> Path:
    """Default location for reversible PATH backup."""
    cache_dir = Path.home() / ".esim-tm"
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir / "path_backup.json"


def backup_path(backup_file: Optional[Path | str] = None) -> tuple[bool, str]:
    """Save a snapshot of the current PATH environment for safe rollback."""
    b_path = Path(backup_file) if backup_file else get_default_backup_path()
    b_path.parent.mkdir(parents=True, exist_ok=True)

    data = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "platform": sys.platform,
        "path_entries": get_current_path_entries(),
        "raw_path": os.environ.get("PATH", ""),
    }

    try:
        b_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        return True, f"PATH backed up to: {b_path}"
    except Exception as exc:
        return False, f"Failed writing PATH backup: {exc}"


def restore_path(backup_file: Optional[Path | str] = None, dry_run: bool = False) -> tuple[bool, str]:
    """Restore PATH from the saved backup file."""
    b_path = Path(backup_file) if backup_file else get_default_backup_path()
    if not b_path.is_file():
        return False, f"No PATH backup found at: {b_path}"

    try:
        data = json.loads(b_path.read_text(encoding="utf-8"))
        raw = data.get("raw_path")
        if raw is None:
            entries = data.get("path_entries", [])
            raw = os.pathsep.join(entries)

        if not dry_run:
            os.environ["PATH"] = raw

        ts = data.get("timestamp", "unknown time")
        prefix = "[dry-run] Would restore" if dry_run else "Successfully restored"
        return True, f"{prefix} PATH from backup ({ts})"
    except Exception as exc:
        return False, f"Failed restoring PATH from backup: {exc}"


def validate_override_config(
    override_path: Optional[Path | str] = None,
    tools_cfg: Optional[dict[str, Any]] = None,
) -> ConfigValidationResult:
    """Validate user override configuration file (esim-tm.toml)."""
    target = Path(override_path) if override_path else Path.cwd() / "esim-tm.toml"
    if not target.is_file():
        return ConfigValidationResult(
            is_valid=True,
            override_file=str(target),
            exists=False,
            warnings=["No esim-tm.toml user override file found (using default tools.toml configuration)."],
        )

    try:
        overrides = load_user_override(target)
    except Exception as exc:
        return ConfigValidationResult(
            is_valid=False,
            override_file=str(target),
            exists=True,
            errors=[f"Syntax error parsing TOML: {exc}"],
        )

    checked: list[str] = []
    warnings: list[str] = []
    errors: list[str] = []

    # Check tools overrides
    tools_data = overrides.get("tools", {})
    if isinstance(tools_data, dict):
        for tool_name, t_val in tools_data.items():
            checked.append(tool_name)
            p_val = None
            if isinstance(t_val, str):
                p_val = t_val
            elif isinstance(t_val, dict):
                p_val = t_val.get("path")

            if p_val:
                path_obj = Path(os.path.expanduser(p_val))
                if not path_obj.exists():
                    warnings.append(f"Tool '{tool_name}' configured path does not exist on disk: {p_val}")
                elif not path_obj.is_file():
                    warnings.append(f"Tool '{tool_name}' configured path is not a file: {p_val}")

    # Check top-level tool sections e.g. [ngspice]
    known_tools = set(tools_cfg.keys()) if tools_cfg else {"ngspice", "kicad", "ghdl", "verilator", "python"}
    for k, v in overrides.items():
        if k in known_tools and isinstance(v, dict):
            if k not in checked:
                checked.append(k)
            p_val = v.get("path")
            if p_val:
                path_obj = Path(os.path.expanduser(p_val))
                if not path_obj.exists():
                    warnings.append(f"Tool '{k}' configured path does not exist: {p_val}")

    is_valid = len(errors) == 0
    return ConfigValidationResult(
        is_valid=is_valid,
        override_file=str(target),
        exists=True,
        tools_checked=sorted(list(set(checked))),
        warnings=warnings,
        errors=errors,
    )
