"""Base abstract package manager adapter and factory."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
import platform
from typing import Any, Optional


@dataclass
class CommandResult:
    """Unified result container for adapter operations. Never raises on execution."""

    ok: bool
    returncode: int
    output: str
    command: list[str]

    def to_dict(self) -> dict[str, Any]:
        """Convert CommandResult to dictionary."""
        return {
            "ok": self.ok,
            "returncode": self.returncode,
            "output": self.output,
            "command": self.command,
        }


class PackageAdapter(ABC):
    """Abstract package manager adapter interface."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Name of the package manager (e.g. 'apt', 'choco', 'brew')."""
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """Check whether the package manager CLI is available on the system."""
        pass

    @abstractmethod
    def installed_version(self, pkg: str) -> Optional[str]:
        """Query currently installed version of a package, or None if not installed."""
        pass

    @abstractmethod
    def candidate_version(self, pkg: str) -> Optional[str]:
        """Query latest available candidate version for installation/upgrade."""
        pass

    @abstractmethod
    def available_versions(self, pkg: str) -> list[str]:
        """Query list of all installable versions for this package in the repository."""
        pass

    @abstractmethod
    def install(
        self, pkg: str, version: Optional[str] = None, dry_run: bool = False
    ) -> CommandResult:
        """Install or upgrade a package, optionally pinned to a version."""
        pass

    @abstractmethod
    def remove(self, pkg: str, dry_run: bool = False) -> CommandResult:
        """Remove a package from the system."""
        pass

    @abstractmethod
    def hold(self, pkg: str, dry_run: bool = False) -> CommandResult:
        """Pin/hold a package so system package updates do not overwrite it."""
        pass

    @abstractmethod
    def download(
        self, pkg: str, version: Optional[str] = None, dest_dir: Path | str = "."
    ) -> Optional[str]:
        """Download package archive file into dest_dir. Returns path to file or None."""
        pass

    @abstractmethod
    def install_from_file(self, path: Path | str, dry_run: bool = False) -> CommandResult:
        """Install a local package archive file (e.g. .deb)."""
        pass

    @abstractmethod
    def build_command(
        self, action: str, pkg: str, version: Optional[str] = None, **kwargs: Any
    ) -> list[str]:
        """Build exact argv command list without executing it."""
        pass


def select_adapter() -> PackageAdapter:
    """Select the appropriate package manager adapter based on the host OS.

    The orchestrator never inspects the OS directly; it uses this factory.
    """
    sys_name = platform.system().lower()
    if sys_name == "linux":
        from esim_tm.adapters.apt import AptAdapter

        return AptAdapter()
    elif sys_name == "windows":
        from esim_tm.adapters.choco import ChocoAdapter

        return ChocoAdapter()
    elif sys_name == "darwin":
        from esim_tm.adapters.brew import BrewAdapter

        return BrewAdapter()
    else:
        from esim_tm.adapters.apt import AptAdapter

        return AptAdapter()
