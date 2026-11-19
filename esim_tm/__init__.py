"""esim-tm: Automated Tool Manager for eSim."""

from esim_tm.adapters import CommandResult, PackageAdapter, select_adapter
from esim_tm.db import (
    clear_failures,
    get_environment,
    get_last_good,
    has_failed_fingerprint,
    list_actions,
    list_history,
    record_action,
    record_environment,
    record_install,
    record_tests,
)
from esim_tm.discovery import DiscoveryResult, discover_all_tools, discover_tool
from esim_tm.fingerprint import FingerprintResult, generate_fingerprint
from esim_tm.functions import relevance, resolve_selected_functions, usage
from esim_tm.health import FunctionHealth, SystemHealthResult, evaluate_function_health, evaluate_system_health
from esim_tm.manifest import build_manifest
from esim_tm.matching import DiffItem, MatchResult, calculate_version_mismatch, match_environment
from esim_tm.registry import add_verified, load_registry, lookup, save_registry
from esim_tm.report import build_report_data, render_json, render_text
from esim_tm.risk import ToolRisk, assess_environment_risks, calculate_tool_risk
from esim_tm.smoke.base import LevelResult, ToolSmokeResult, run_tool_smoke_test
from esim_tm.smoke.runner import run_all_smoke_tests
from esim_tm.trace import Trace, TraceRecord
from esim_tm.transaction import TransactionManager, TransactionResult, TransactionState
from esim_tm.updates import CheckUpdatesResult, UpdateItem, check_updates
from esim_tm.versions import compare, normalise

__version__ = "1.0.0"

__all__ = [
    "DiffItem",
    "DiscoveryResult",
    "FingerprintResult",
    "FunctionHealth",
    "LevelResult",
    "MatchResult",
    "SystemHealthResult",
    "ToolRisk",
    "ToolSmokeResult",
    "Trace",
    "TraceRecord",
    "add_verified",
    "assess_environment_risks",
    "build_manifest",
    "build_report_data",
    "calculate_tool_risk",
    "calculate_version_mismatch",
    "clear_failures",
    "compare",
    "discover_all_tools",
    "discover_tool",
    "evaluate_function_health",
    "evaluate_system_health",
    "generate_fingerprint",
    "load_registry",
    "lookup",
    "match_environment",
    "normalise",
    "relevance",
    "render_json",
    "render_text",
    "resolve_selected_functions",
    "run_all_smoke_tests",
    "run_tool_smoke_test",
    "save_registry",
    "usage",
]
