"""Tests for manifest creation and privacy validation."""

import getpass
import os
import platform
import socket
import pytest

from esim_tm.discovery import DiscoveryResult
from esim_tm.manifest import build_manifest, validate_manifest_privacy


def test_manifest_contains_no_path_hostname_or_username() -> None:
    """Verify built manifest contains no paths, hostnames, or usernames."""
    results = {
        "ngspice": DiscoveryResult(
            tool="ngspice",
            status="FOUND",
            path="/usr/local/bin/ngspice",  # Path exists in DiscoveryResult, but MUST NOT leak into manifest!
            raw_version="ngspice-36",
            normalised_version="36",
            source="which",
            trace=[],
        ),
        "kicad": DiscoveryResult(
            tool="kicad",
            status="NOT_INSTALLED",
            path=None,
            raw_version=None,
            normalised_version=None,
            source=None,
            trace=[],
        ),
    }

    manifest = build_manifest(
        discovery_results=results,
        esim_version="2.4",
        os_name="ubuntu",
        os_version="22.04",
        arch="x86_64",
    )

    # Validate structure
    assert manifest["schema_version"] == 1
    assert manifest["os"] == "ubuntu"
    assert manifest["os_version"] == "22.04"
    assert manifest["arch"] == "x86_64"
    assert manifest["esim"] == "2.4"
    assert manifest["tools"]["ngspice"] == "36"
    assert manifest["tools"]["kicad"] == "not-installed"

    # Strict check: privacy verification must succeed
    validate_manifest_privacy(manifest)

    # Check that no sensitive strings appear anywhere in the manifest values
    hostname = socket.gethostname()
    username = getpass.getuser()
    system_user = os.environ.get("USER") or os.environ.get("USERNAME") or ""

    manifest_str = str(manifest).lower()
    if hostname:
        assert hostname.lower() not in manifest_str
    if username:
        assert username.lower() not in manifest_str
    if system_user:
        assert system_user.lower() not in manifest_str

    # Paths must NOT be present in manifest
    assert "/usr/local/bin/ngspice" not in manifest_str
    assert "\\" not in manifest_str


def test_privacy_validation_detects_injected_path() -> None:
    """Verify privacy validation flags filesystem paths in manifest values."""
    manifest_with_path = {
        "schema_version": 1,
        "os": "linux",
        "os_version": "22.04",
        "arch": "x86_64",
        "python": "3.10",
        "esim": "unknown",
        "tools": {
            "ngspice": "/usr/bin/ngspice",  # Leaked path!
        },
    }
    with pytest.raises(ValueError, match="appears to contain a filesystem path"):
        validate_manifest_privacy(manifest_with_path)


def test_privacy_validation_detects_injected_username() -> None:
    """Verify privacy validation flags user identities in manifest values."""
    user = getpass.getuser()
    if not user or len(user) <= 1:
        pytest.skip("Username not detectable")

    manifest_with_user = {
        "schema_version": 1,
        "os": "linux",
        "os_version": "22.04",
        "arch": "x86_64",
        "python": "3.10",
        "esim": f"custom-build-by-{user}",
        "tools": {"ngspice": "36"},
    }
    with pytest.raises(ValueError, match="contains machine identifier"):
        validate_manifest_privacy(manifest_with_user)
