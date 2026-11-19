"""esim-tm: Automated Tool Manager for eSim."""

from esim_tm.discovery import DiscoveryResult, discover_all_tools, discover_tool
from esim_tm.fingerprint import FingerprintResult, generate_fingerprint
from esim_tm.functions import relevance, resolve_selected_functions, usage
from esim_tm.manifest import build_manifest
from esim_tm.matching import DiffItem, MatchResult, calculate_version_mismatch, match_environment
from esim_tm.registry import add_verified, load_registry, lookup, save_registry
from esim_tm.risk import ToolRisk, assess_environment_risks, calculate_tool_risk
from esim_tm.versions import compare, normalise

__version__ = "0.2.0"

__all__ = [
    "DiffItem",
    "DiscoveryResult",
    "FingerprintResult",
    "MatchResult",
    "ToolRisk",
    "add_verified",
    "assess_environment_risks",
    "build_manifest",
    "calculate_tool_risk",
    "calculate_version_mismatch",
    "compare",
    "discover_all_tools",
    "discover_tool",
    "generate_fingerprint",
    "load_registry",
    "lookup",
    "match_environment",
    "normalise",
    "relevance",
    "resolve_selected_functions",
    "save_registry",
    "usage",
]
