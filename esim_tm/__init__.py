"""esim-tm: Automated Tool Manager for eSim."""

from esim_tm.discovery import DiscoveryResult, discover_all_tools, discover_tool
from esim_tm.fingerprint import FingerprintResult, generate_fingerprint
from esim_tm.manifest import build_manifest
from esim_tm.versions import compare, normalise

__version__ = "0.1.0"

__all__ = [
    "DiscoveryResult",
    "FingerprintResult",
    "build_manifest",
    "compare",
    "discover_all_tools",
    "discover_tool",
    "generate_fingerprint",
    "normalise",
]
