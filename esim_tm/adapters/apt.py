"""Debian/Ubuntu APT package manager adapter."""

import logging
import os
from pathlib import Path
import re
import shutil
import subprocess
from typing import Any, Optional

from esim_tm.adapters.base import CommandResult, PackageAdapter

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT = 30.0


class AptAdapter(PackageAdapter):
    """Real APT package manager adapter for Debian/Ubuntu systems."""

    @property
    def name(self) -> str:
        return "apt"

    def is_available(self) -> bool:
        """Check if apt-get and dpkg-query binaries exist on PATH."""
        return shutil.which("apt-get") is not None and shutil.which("dpkg-query") is not None

    def _is_root(self) -> bool:
        """Check if the current process has root privileges."""
        try:
            return os.geteuid() == 0  # type: ignore[attr-defined]
        except AttributeError:
            return False

    def _needs_sudo(self) -> bool:
        """Determine whether privileged commands require sudo."""
        return not self._is_root()

    def build_command(
        self, action: str, pkg: str, version: Optional[str] = None, **kwargs: Any
    ) -> list[str]:
        """Construct the exact argv command list for an action."""
        prefix: list[str] = ["sudo"] if self._needs_sudo() else []

        if action == "install":
            pkg_spec = f"{pkg}={version}" if version else pkg
            return prefix + ["apt-get", "install", "-y", pkg_spec]
        elif action == "remove":
            pkgs = [pkg]
            extra = kwargs.get("extra_packages")
            if extra:
                for ep in extra:
                    if ep and ep not in pkgs:
                        pkgs.append(ep)
            return prefix + ["apt-get", "remove", "-y"] + pkgs
        elif action == "hold":
            return prefix + ["apt-mark", "hold", pkg]
        elif action == "download":
            # apt-get download works without root permissions
            pkg_spec = f"{pkg}={version}" if version else pkg
            return ["apt-get", "download", pkg_spec]
        elif action == "install_from_file":
            path_str = str(kwargs.get("path", pkg))
            return prefix + ["dpkg", "-i", path_str]
        else:
            return prefix + ["apt-get", action, pkg]

    def _run_safe(
        self,
        cmd: list[str],
        timeout: float = DEFAULT_TIMEOUT,
        cwd: Optional[Path | str] = None,
    ) -> CommandResult:
        """Execute a command safely without shell=True, catching all exceptions."""
        if "sudo" in cmd and not shutil.which("sudo") and self._needs_sudo():
            return CommandResult(
                ok=False,
                returncode=1,
                output="Root privileges required but 'sudo' was not found on PATH.",
                command=cmd,
            )

        try:
            res = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=str(cwd) if cwd else None,
            )
            return CommandResult(
                ok=(res.returncode == 0),
                returncode=res.returncode,
                output=(res.stdout + "\n" + res.stderr).strip(),
                command=cmd,
            )
        except subprocess.TimeoutExpired:
            return CommandResult(
                ok=False,
                returncode=124,
                output=f"Command timed out after {timeout} seconds.",
                command=cmd,
            )
        except Exception as e:
            return CommandResult(
                ok=False,
                returncode=1,
                output=f"Subprocess execution error: {e}",
                command=cmd,
            )

    def installed_version(self, pkg: str) -> Optional[str]:
        """Query installed package version via dpkg-query."""
        cmd = ["dpkg-query", "-W", "-f=${Version}", pkg]
        res = self._run_safe(cmd, timeout=5.0)
        if res.ok and res.output:
            out = res.output.strip().strip("'\"")
            return out if out else None
        return None

    def candidate_version(self, pkg: str) -> Optional[str]:
        """Query latest installable version via apt-cache policy."""
        cmd = ["apt-cache", "policy", pkg]
        res = self._run_safe(cmd, timeout=5.0)
        if not res.ok or not res.output:
            return None

        match = re.search(r"Candidate:\s*([^\s]+)", res.output)
        if match:
            candidate = match.group(1).strip()
            if candidate and candidate != "(none)":
                return candidate
        return None

    def available_versions(self, pkg: str) -> list[str]:
        """Query list of available installable versions via apt-cache policy."""
        cmd = ["apt-cache", "policy", pkg]
        res = self._run_safe(cmd, timeout=5.0)
        if not res.ok or not res.output:
            return []

        versions: list[str] = []
        in_table = False
        for line in res.output.splitlines():
            if "Version table:" in line:
                in_table = True
                continue
            if in_table:
                # Table entries start with whitespace then version string e.g. " *** 36-1 500" or "     36-1 500"
                m = re.match(r"^\s+(?:\*\*\*\s+)?([^\s]+)\s+\d+", line)
                if m:
                    ver = m.group(1).strip()
                    if ver and ver not in versions:
                        versions.append(ver)
        return versions

    def get_installed_packages(self) -> set[str]:
        """Query all currently installed package names via dpkg-query."""
        cmd = ["dpkg-query", "-W", "-f=${Package}\n"]
        res = self._run_safe(cmd, timeout=10.0)
        if res.ok and res.output:
            return {line.strip() for line in res.output.splitlines() if line.strip()}
        return set()

    def simulate_install(self, pkg: str, version: Optional[str] = None) -> list[str]:
        """Query packages that would be installed via apt-get -s simulation."""
        cmd = ["apt-get", "install", "-s", "-y", f"{pkg}={version}" if version else pkg]
        res = self._run_safe(cmd, timeout=10.0)
        if not res.ok or not res.output:
            return []
        new_pkgs: list[str] = []
        in_new = False
        for line in res.output.splitlines():
            if "The following NEW packages will be installed:" in line:
                in_new = True
                continue
            if in_new:
                if line.startswith(" ") or line.startswith("\t"):
                    new_pkgs.extend(line.split())
                else:
                    break
        return new_pkgs

    def install(
        self, pkg: str, version: Optional[str] = None, dry_run: bool = False
    ) -> CommandResult:
        """Install or upgrade a package, tracking newly installed packages."""
        if not hasattr(self, "_pulled_packages"):
            self._pulled_packages = {}

        if dry_run:
            cmd = self.build_command("install", pkg, version)
            return CommandResult(
                ok=True,
                returncode=0,
                output=f"[dry-run] {' '.join(cmd)}",
                command=cmd,
            )

        pkgs_before = self.get_installed_packages()
        cmd = self.build_command("install", pkg, version)
        res = self._run_safe(cmd)
        if res.ok:
            pkgs_after = self.get_installed_packages()
            newly_installed = list(pkgs_after - pkgs_before)
            if not newly_installed:
                sim_pkgs = self.simulate_install(pkg, version)
                if sim_pkgs:
                    newly_installed = [p for p in sim_pkgs if p != pkg]
            self._pulled_packages[pkg] = newly_installed
        return res

    def remove(
        self,
        pkg: str,
        dry_run: bool = False,
        extra_packages: Optional[Any] = None,
        **kwargs: Any,
    ) -> CommandResult:
        """Remove a package and any packages pulled in during installation."""
        to_remove = [pkg]
        if extra_packages:
            for p in extra_packages:
                if p and p not in to_remove:
                    to_remove.append(p)
        elif hasattr(self, "_pulled_packages") and pkg in self._pulled_packages:
            for p in self._pulled_packages[pkg]:
                if p and p not in to_remove:
                    to_remove.append(p)

        cmd = self.build_command("remove", pkg, extra_packages=to_remove[1:])
        if dry_run:
            return CommandResult(
                ok=True,
                returncode=0,
                output=f"[dry-run] {' '.join(cmd)}",
                command=cmd,
            )
        return self._run_safe(cmd)

    def hold(self, pkg: str, dry_run: bool = False) -> CommandResult:
        """Hold a package at its current version."""
        cmd = self.build_command("hold", pkg)
        if dry_run:
            return CommandResult(
                ok=True,
                returncode=0,
                output=f"[dry-run] {' '.join(cmd)}",
                command=cmd,
            )
        return self._run_safe(cmd)

    def download(
        self, pkg: str, version: Optional[str] = None, dest_dir: Path | str = "."
    ) -> Optional[str]:
        """Download package archive file into dest_dir without root permissions."""
        dest_path = Path(dest_dir)
        dest_path.mkdir(parents=True, exist_ok=True)

        existing = set(dest_path.glob("*.deb"))
        cmd = self.build_command("download", pkg, version)
        res = self._run_safe(cmd, cwd=dest_path)
        if not res.ok:
            logger.warning("Failed to download package %s: %s", pkg, res.output)
            return None

        new_files = set(dest_path.glob("*.deb")) - existing
        if new_files:
            return str(next(iter(new_files)).resolve())

        # Check for any matching deb
        matching = list(dest_path.glob(f"{pkg}*.deb"))
        if matching:
            return str(matching[0].resolve())

        return None

    def install_from_file(self, path: Path | str, dry_run: bool = False) -> CommandResult:
        """Install a local .deb package file via dpkg -i."""
        cmd = self.build_command("install_from_file", "", path=path)
        if dry_run:
            return CommandResult(
                ok=True,
                returncode=0,
                output=f"[dry-run] {' '.join(cmd)}",
                command=cmd,
            )
        return self._run_safe(cmd)
