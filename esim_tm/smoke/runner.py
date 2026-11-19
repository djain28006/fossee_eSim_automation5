"""Parallel smoke test execution coordinator."""

import concurrent.futures
import logging
from typing import Any, Optional, Sequence

from esim_tm.discovery import DiscoveryResult
from esim_tm.functions import relevance
from esim_tm.smoke.base import ToolSmokeResult, run_tool_smoke_test
from esim_tm.trace import Trace

logger = logging.getLogger(__name__)


def run_all_smoke_tests(
    discovery_results: dict[str, DiscoveryResult],
    tools_cfg: dict[str, Any],
    selected_functions: Sequence[str],
    functions_cfg: dict[str, Any],
    settings_cfg: dict[str, Any],
    trace: Optional[Trace] = None,
) -> dict[str, ToolSmokeResult]:
    """Execute smoke tests for all tools in parallel.

    Tools run in parallel via ThreadPoolExecutor while level tests within
    each individual tool remain strictly sequential.

    Function-aware: tools with 0 relevance to selected functions are only
    tested for L1 (presence); L2-L4 are marked SKIPPED.

    Deterministic: returns results ordered according to tools_cfg.

    Args:
        discovery_results: Mapping of tool names to their DiscoveryResult.
        tools_cfg: Full tools configuration from tools.toml.
        selected_functions: Active functions.
        functions_cfg: Functions definitions.
        settings_cfg: Operational settings.
        trace: Shared Trace object.

    Returns:
        Dictionary mapping tool names to ToolSmokeResult in tools.toml order.
    """
    max_workers = int(settings_cfg.get("smoke_parallel_workers", 4))
    timeout = float(settings_cfg.get("smoke_test_timeout_seconds", 20))

    tool_order = list(tools_cfg.keys())
    futures: dict[concurrent.futures.Future[ToolSmokeResult], str] = {}
    completed_results: dict[str, ToolSmokeResult] = {}

    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        for tool_name in tool_order:
            tool_disc = discovery_results.get(
                tool_name,
                DiscoveryResult(
                    tool=tool_name,
                    status="NOT_INSTALLED",
                    path=None,
                    raw_version=None,
                    normalised_version=None,
                    source=None,
                    trace=[],
                ),
            )
            rel = relevance(tool_name, selected_functions, functions_cfg)
            is_relevant = rel > 0.0

            future = executor.submit(
                run_tool_smoke_test,
                tool=tool_name,
                discovery_result=tool_disc,
                is_relevant=is_relevant,
                timeout=timeout,
                trace=trace,
            )
            futures[future] = tool_name

        for future in concurrent.futures.as_completed(futures):
            tool = futures[future]
            try:
                res = future.result()
                completed_results[tool] = res
            except Exception as exc:
                logger.error("Unexpected error running smoke test for %s: %exc", tool, exc)
                # Fallback to unhealthy result if unexpected crash
                completed_results[tool] = ToolSmokeResult(
                    tool=tool,
                    levels=[],
                    overall="UNHEALTHY",
                )

    # Return strictly in deterministic tools.toml order
    return {tool: completed_results[tool] for tool in tool_order if tool in completed_results}
