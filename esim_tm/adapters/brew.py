"""macOS Homebrew package manager adapter (partial: command builders and dry-run)."""

import logging
from pathlib import Path
import shutil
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
        """Check if brew binary is on PATH."""
        return shutil.which("brew") is not None

    def build_command(
        self, action: str, pkg: str, version: Optional[str] = None, **kwargs: Any
    ) -> list[str]:
        """Construct exact command list for Homebrew."""
        if action == "install":
            pkg_spec = f"{pkg}@{version}" if version else pkg
            return ["brew", "install", pkg_spec]
        elif action == "remove":
            return ["brew", "uninstall", pkg]
        elif action == "hold":
            return ["brew", "pin", pkg]
        elif action == "download":
            return ["brew", "fetch", pkg]
        elif action == "install_from_file":
            path_str = str(kwargs.get("path", pkg))
            return ["brew", "install", path_str]
        else:
            return ["brew", action, pkg]

    def installed_version(self, pkg: str) -> Optional[str]:
        return None

    def candidate_version(self, pkg: str) -> Optional[str]:
        return None

    def available_versions(self, pkg: str) -> list[str]:
        return []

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
