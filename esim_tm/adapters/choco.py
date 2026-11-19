"""Windows Chocolatey package manager adapter (partial: command builders and dry-run)."""

import logging
from pathlib import Path
import shutil
from typing import Any, Optional

from esim_tm.adapters.base import CommandResult, PackageAdapter

logger = logging.getLogger(__name__)

NOT_IMPLEMENTED_MSG = (
    "Chocolatey package execution is not implemented in this prototype "
    "(command builders and dry-run only)."
)


class ChocoAdapter(PackageAdapter):
    """Chocolatey adapter for Windows environments (partial/dry-run prototype)."""

    @property
    def name(self) -> str:
        return "choco"

    def is_available(self) -> bool:
        """Check if choco binary is on PATH."""
        return shutil.which("choco") is not None or shutil.which("choco.exe") is not None

    def build_command(
        self, action: str, pkg: str, version: Optional[str] = None, **kwargs: Any
    ) -> list[str]:
        """Construct exact command list for Chocolatey."""
        if action == "install":
            cmd = ["choco", "install", pkg, "-y"]
            if version:
                cmd.append(f"--version={version}")
            return cmd
        elif action == "remove":
            return ["choco", "uninstall", pkg, "-y"]
        elif action == "hold":
            return ["choco", "pin", "add", "-n", pkg]
        elif action == "download":
            cmd = ["choco", "download", pkg]
            if version:
                cmd.append(f"--version={version}")
            return cmd
        elif action == "install_from_file":
            path_str = str(kwargs.get("path", pkg))
            return ["choco", "install", path_str, "-y"]
        else:
            return ["choco", action, pkg]

    def installed_version(self, pkg: str) -> Optional[str]:
        """Query installed version (prototype stub)."""
        return None

    def candidate_version(self, pkg: str) -> Optional[str]:
        """Query candidate version (prototype stub)."""
        return None

    def available_versions(self, pkg: str) -> list[str]:
        """Query available versions (prototype stub)."""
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
        logger.info("Choco download requested (prototype stub): %s", pkg)
        return None

    def install_from_file(self, path: Path | str, dry_run: bool = False) -> CommandResult:
        cmd = self.build_command("install_from_file", "", path=path)
        if dry_run:
            return CommandResult(ok=True, returncode=0, output=f"[dry-run] {' '.join(cmd)}", command=cmd)
        return CommandResult(ok=False, returncode=1, output=NOT_IMPLEMENTED_MSG, command=cmd)
