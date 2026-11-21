"""Windows Chocolatey package manager adapter (partial: command builders and dry-run)."""

import logging
import os
from pathlib import Path
import re
import shutil
import subprocess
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
        """Check if choco binary is on PATH or in standard Chocolatey install root."""
        if shutil.which("choco") is not None or shutil.which("choco.exe") is not None:
            return True
        # Check standard default installation directory on Windows
        prog_data = os.environ.get("ProgramData", "C:\\ProgramData")
        choco_bin = Path(prog_data) / "chocolatey" / "bin" / "choco.exe"
        return choco_bin.is_file()

    def _get_choco_bin(self) -> str:
        """Resolve executable head for Chocolatey commands."""
        found = shutil.which("choco") or shutil.which("choco.exe")
        if found:
            return found
        prog_data = os.environ.get("ProgramData", "C:\\ProgramData")
        choco_bin = Path(prog_data) / "chocolatey" / "bin" / "choco.exe"
        if choco_bin.is_file():
            return str(choco_bin)
        return "choco"

    def build_command(
        self, action: str, pkg: str, version: Optional[str] = None, **kwargs: Any
    ) -> list[str]:
        """Construct exact command list for Chocolatey."""
        bin_head = "choco"

        if action == "install":
            cmd = [bin_head, "install", pkg, "-y"]
            if version:
                cmd.append(f"--version={version}")
            return cmd
        elif action == "upgrade":
            cmd = [bin_head, "upgrade", pkg, "-y"]
            if version:
                cmd.append(f"--version={version}")
            return cmd
        elif action == "remove":
            return [bin_head, "uninstall", pkg, "-y"]
        elif action == "hold":
            return [bin_head, "pin", "add", "-n", pkg]
        elif action == "download":
            cmd = [bin_head, "download", pkg]
            if version:
                cmd.append(f"--version={version}")
            return cmd
        elif action == "search":
            return [bin_head, "search", pkg, "--exact"]
        elif action == "info":
            return [bin_head, "info", pkg, "--exact"]
        elif action == "install_from_file":
            path_str = str(kwargs.get("path", pkg))
            return [bin_head, "install", path_str, "-y"]
        else:
            return [bin_head, action, pkg]

    def _run_safe(self, cmd: list[str], timeout: float = 10.0) -> CommandResult:
        """Run command safely if choco binary exists."""
        if not self.is_available():
            return CommandResult(
                ok=False,
                returncode=1,
                output="Chocolatey binary not found on this system.",
                command=cmd,
            )
        real_head = self._get_choco_bin()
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
        """Query installed package version via choco list --local-only."""
        if not self.is_available():
            return None
        cmd = self.build_command("search", pkg)
        cmd_list = [cmd[0], "list", "--local-only", pkg, "--exact"]
        res = self._run_safe(cmd_list, timeout=10.0)
        if res.ok and res.output:
            match = re.search(rf"^{re.escape(pkg)}\s+([^\s]+)", res.output, re.MULTILINE | re.IGNORECASE)
            if match:
                return match.group(1).strip()
        return None

    def candidate_version(self, pkg: str) -> Optional[str]:
        """Query candidate version via choco search."""
        if not self.is_available():
            return None
        cmd = self.build_command("search", pkg)
        res = self._run_safe(cmd, timeout=10.0)
        if res.ok and res.output:
            match = re.search(rf"^{re.escape(pkg)}\s+([^\s]+)", res.output, re.MULTILINE | re.IGNORECASE)
            if match:
                return match.group(1).strip()
        return None

    def available_versions(self, pkg: str) -> list[str]:
        """Query available versions (prototype stub)."""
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
        logger.info("Choco download requested (prototype stub): %s", pkg)
        return None

    def install_from_file(self, path: Path | str, dry_run: bool = False) -> CommandResult:
        cmd = self.build_command("install_from_file", "", path=path)
        if dry_run:
            return CommandResult(ok=True, returncode=0, output=f"[dry-run] {' '.join(cmd)}", command=cmd)
        return CommandResult(ok=False, returncode=1, output=NOT_IMPLEMENTED_MSG, command=cmd)
