"""Environment manifest generation for esim-tm."""

import getpass
import importlib.metadata
import logging
import os
from pathlib import Path
import platform
import re
import shutil
import socket
import subprocess
import sys
from typing import Any, Optional

from esim_tm.discovery import DiscoveryResult
from esim_tm.versions import normalise

logger = logging.getLogger(__name__)

SCHEMA_VERSION = 1


def _detect_os_name() -> str:
    """Return normalised OS name."""
    name = platform.system().lower()
    if name == "darwin":
        return "darwin"
    if name.startswith("linux"):
        # Check /etc/os-release for distro ID if available
        os_release = Path("/etc/os-release")
        if os_release.is_file():
            try:
                content = os_release.read_text(encoding="utf-8")
                match = re.search(r'^ID=["\']?([a-zA-Z0-9_-]+)["\']?', content, re.MULTILINE)
                if match:
                    return match.group(1).lower()
            except Exception as exc:
                logger.debug("Failed to read /etc/os-release: %s", exc)
        return "linux"
    if name.startswith("win"):
        return "windows"
    return name or "unknown"


def _detect_os_version() -> str:
    """Return normalised OS version string without identifying information."""
    sys_name = platform.system().lower()
    if sys_name.startswith("linux"):
        os_release = Path("/etc/os-release")
        if os_release.is_file():
            try:
                content = os_release.read_text(encoding="utf-8")
                match = re.search(r'^VERSION_ID=["\']?([0-9.]+)["\']?', content, re.MULTILINE)
                if match:
                    return match.group(1)
            except Exception as exc:
                logger.debug("Failed to read VERSION_ID from /etc/os-release: %s", exc)
        # Fall back to clean release digits (major.minor)
        release = platform.release()
        ver_match = re.search(r"^(\d+\.\d+)", release)
        return ver_match.group(1) if ver_match else release

    if sys_name == "darwin":
        mac_ver = platform.mac_ver()[0]
        if mac_ver:
            return mac_ver
        return platform.release()

    if sys_name.startswith("win"):
        return platform.release()

    return platform.release() or "unknown"


def detect_esim_version(timeout: int = 5) -> str:
    """Detect installed eSim version if available, otherwise return 'unknown'.

    Args:
        timeout: Subprocess timeout in seconds.

    Returns:
        Normalised eSim version string or 'unknown'.
    """
    # 1. Check Python package metadata
    try:
        ver = importlib.metadata.version("esim")
        if ver:
            return normalise(ver, granularity="minor")
    except Exception:
        pass

    # 2. Check esim executable in PATH
    for name in ("esim", "esim.bat", "esim.exe", "esim.sh"):
        bin_path = shutil.which(name)
        if bin_path:
            try:
                proc = subprocess.run(
                    [bin_path, "--version"],
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                    check=False,
                )
                if proc.returncode == 0:
                    out = f"{proc.stdout or ''}\n{proc.stderr or ''}"
                    match = re.search(r"(\d+(?:\.\d+)*)", out)
                    if match:
                        return normalise(match.group(1), granularity="minor")
            except Exception as exc:
                logger.debug("Error probing esim executable %s: %s", bin_path, exc)

    # 3. Check environment variable override
    env_ver = os.environ.get("ESIM_VERSION")
    if env_ver:
        return normalise(env_ver, granularity="minor")

    return "unknown"


def validate_manifest_privacy(manifest: dict[str, Any]) -> None:
    """Verify that the manifest contains no machine-identifying data or paths.

    Args:
        manifest: Manifest dictionary to validate.

    Raises:
        ValueError: If private identifying data or filesystem paths are found.
    """
    forbidden_tokens: set[str] = set()

    try:
        user = getpass.getuser()
        if user and len(user) > 1:
            forbidden_tokens.add(user.lower())
    except Exception:
        pass

    for env_key in ("USER", "USERNAME", "LOGNAME"):
        val = os.environ.get(env_key)
        if val and len(val) > 1:
            forbidden_tokens.add(val.lower())

    try:
        node = platform.node()
        if node and len(node) > 1:
            forbidden_tokens.add(node.lower())
    except Exception:
        pass

    try:
        hostname = socket.gethostname()
        if hostname and len(hostname) > 1:
            forbidden_tokens.add(hostname.lower())
    except Exception:
        pass

    try:
        home = str(Path.home())
        if home and len(home) > 1:
            forbidden_tokens.add(home.lower())
    except Exception:
        pass

    def check_value(key_path: str, val: Any) -> None:
        if isinstance(val, dict):
            for sub_key, sub_val in val.items():
                check_value(f"{key_path}.{sub_key}", sub_val)
            return

        str_val = str(val).lower()

        # Check forbidden identity tokens
        for token in forbidden_tokens:
            if token and token in str_val:
                raise ValueError(
                    f"Manifest privacy violation at {key_path}: value {val!r} contains machine identifier {token!r}"
                )

        # Check filesystem path characters in string values (excluding schema_version)
        if key_path != "schema_version" and isinstance(val, str):
            if "/" in val or "\\" in val or ":" in val:
                raise ValueError(
                    f"Manifest privacy violation at {key_path}: value {val!r} appears to contain a filesystem path"
                )

    check_value("manifest", manifest)


def build_manifest(
    discovery_results: dict[str, DiscoveryResult],
    esim_version: Optional[str] = None,
    os_name: Optional[str] = None,
    os_version: Optional[str] = None,
    arch: Optional[str] = None,
) -> dict[str, Any]:
    """Build an anonymous environment manifest dictionary.

    Args:
        discovery_results: Mapping of tool names to DiscoveryResult.
        esim_version: Optional explicit eSim version override.
        os_name: Optional explicit OS name override.
        os_version: Optional explicit OS version override.
        arch: Optional explicit architecture override.

    Returns:
        Sanitized manifest dictionary.
    """
    py_ver = f"{sys.version_info.major}.{sys.version_info.minor}"
    esim_ver = esim_version or detect_esim_version()
    current_os = os_name or _detect_os_name()
    current_os_ver = os_version or _detect_os_version()
    current_arch = arch or platform.machine().lower()

    # Tools map: tool name -> normalised version or "not-installed"
    tools_map: dict[str, str] = {}
    for tool_name, res in sorted(discovery_results.items()):
        if res.status == "FOUND" and res.normalised_version:
            tools_map[tool_name] = res.normalised_version
        else:
            tools_map[tool_name] = "not-installed"

    manifest: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "os": current_os,
        "os_version": current_os_ver,
        "arch": current_arch,
        "python": py_ver,
        "esim": esim_ver,
        "tools": tools_map,
    }

    validate_manifest_privacy(manifest)
    return manifest
