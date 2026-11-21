"""macOS Homebrew package manager adapter (partial: command builders and dry-run)."""

import logging
from pathlib import Path
import re
import shutil
import subprocess
from typing import Any, Optional

from esim_tm.adapters.base import CommandResult, PackageAdapter

logger = logging.getLogger(__name__)

NOT_IMPLEMENTED_MSG = (
    "Homebrew package execution is not implemented in this prototype "
    "(command builders and dry-run only)."
)


class BrewAdapter(PackageAdapter):
    """Homebrew adapter for macOS environments (partial/dry-run prototype)."""

    @property
    def name(self) -> str:
        return "brew"

    def is_available(self) -> bool:
        """Check if brew binary is on PATH or standard macOS Homebrew install prefixes."""
        if shutil.which("brew") is not None:
            return True
        for standard in ("/opt/homebrew/bin/brew", "/usr/local/bin/brew"):
            if Path(standard).is_file():
                return True
        return False

    def _get_brew_bin(self) -> str:
        """Resolve executable head for Homebrew commands."""
        found = shutil.which("brew")
        if found:
            return found
        for standard in ("/opt/homebrew/bin/brew", "/usr/local/bin/brew"):
            if Path(standard).is_file():
                return standard
        return "brew"

    def build_command(
        self, action: str, pkg: str, version: Optional[str] = None, **kwargs: Any
    ) -> list[str]:
        """Construct exact command list for Homebrew."""
        bin_head = "brew"

        if action == "install":
            pkg_spec = f"{pkg}@{version}" if version else pkg
            return [bin_head, "install", pkg_spec]
        elif action == "upgrade":
            pkg_spec = f"{pkg}@{version}" if version else pkg
            return [bin_head, "upgrade", pkg_spec]
        elif action == "remove":
            return [bin_head, "uninstall", pkg]
        elif action == "hold":
            return [bin_head, "pin", pkg]
        elif action == "unpin":
            return [bin_head, "unpin", pkg]
        elif action == "download":
            return [bin_head, "fetch", pkg]
        elif action == "search":
            return [bin_head, "search", pkg]
        elif action == "info":
            return [bin_head, "info", pkg]
        elif action == "install_from_file":
            path_str = str(kwargs.get("path", pkg))
            return [bin_head, "install", path_str]
        else:
            return [bin_head, action, pkg]

    def _run_safe(self, cmd: list[str], timeout: float = 10.0) -> CommandResult:
        """Run command safely if brew binary exists."""
        if not self.is_available():
            return CommandResult(
                ok=False,
                returncode=1,
                output="Homebrew binary not found on this system.",
                command=cmd,
            )
        real_head = self._get_brew_bin()
        real_cmd = [real_head] + list(cmd[1:])
        try:
            res = subprocess.run(real_cmd, capture_output=True, text=True, timeout=timeout, check=False)
            return CommandResult(
                ok=(res.returncode == 0),
                returncode=res.returncode,
                output=(res.stdout + "\n" + res.stderr).strip(),
                command=real_cmd,
            )
        except Exception as exc:
            return CommandResult(ok=False, returncode=1, output=str(exc), command=real_cmd)

    def installed_version(self, pkg: str) -> Optional[str]:
        """Query installed version via brew list --versions."""
        if not self.is_available():
            return None
        cmd = [self._get_brew_bin(), "list", "--versions", pkg]
        res = self._run_safe(cmd, timeout=10.0)
        if res.ok and res.output:
            parts = res.output.strip().split()
            if len(parts) >= 2 and parts[0] == pkg:
                return parts[1]
        return None

    def candidate_version(self, pkg: str) -> Optional[str]:
        """Query candidate version via brew info."""
        if not self.is_available():
            return None
        cmd = self.build_command("info", pkg)
        res = self._run_safe(cmd, timeout=10.0)
        if res.ok and res.output:
            # brew info output format: pkg: stable 1.2.3 ...
            match = re.search(rf"^{re.escape(pkg)}:\s+stable\s+([^\s,]+)", res.output, re.MULTILINE)
            if match:
                return match.group(1).strip()
        return None

    def available_versions(self, pkg: str) -> list[str]:
        cand = self.candidate_version(pkg)
        return [cand] if cand else []

    def install(
        self, pkg: str, version: Optional[str] = None, dry_run: bool = False
    ) -> CommandResult:
        cmd = self.build_command("install", pkg, version)
        if dry_run:
            return CommandResult(ok=True, returncode=0, output=f"[dry-run] {' '.join(cmd)}", command=cmd)
        return CommandResult(ok=False, returncode=1, output=NOT_IMPLEMENTED_MSG, command=cmd)

    def remove(self, pkg: str, dry_run: bool = False) -> CommandResult:
        cmd = self.build_command("remove", pkg)
        if dry_run:
            return CommandResult(ok=True, returncode=0, output=f"[dry-run] {' '.join(cmd)}", command=cmd)
        return CommandResult(ok=False, returncode=1, output=NOT_IMPLEMENTED_MSG, command=cmd)

    def hold(self, pkg: str, dry_run: bool = False) -> CommandResult:
        cmd = self.build_command("hold", pkg)
        if dry_run:
            return CommandResult(ok=True, returncode=0, output=f"[dry-run] {' '.join(cmd)}", command=cmd)
        return CommandResult(ok=False, returncode=1, output=NOT_IMPLEMENTED_MSG, command=cmd)

    def download(
        self, pkg: str, version: Optional[str] = None, dest_dir: Path | str = "."
    ) -> Optional[str]:
        logger.info("Brew download requested (prototype stub): %s", pkg)
        return None

    def install_from_file(self, path: Path | str, dry_run: bool = False) -> CommandResult:
        cmd = self.build_command("install_from_file", "", path=path)
        if dry_run:
            return CommandResult(ok=True, returncode=0, output=f"[dry-run] {' '.join(cmd)}", command=cmd)
        return CommandResult(ok=False, returncode=1, output=NOT_IMPLEMENTED_MSG, command=cmd)
