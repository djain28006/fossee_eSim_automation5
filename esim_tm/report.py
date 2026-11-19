"""Diagnostic report generator for esim-tm doctor."""

import json
import logging
import sys
from typing import Any, Optional

from esim_tm.discovery import DiscoveryResult
from esim_tm.health import SystemHealthResult
from esim_tm.matching import MatchResult
from esim_tm.risk import ToolRisk
from esim_tm.smoke.base import ToolSmokeResult

logger = logging.getLogger(__name__)

HISTORICAL_NOTE = "Registry match is historical evidence. Local checks above are the current truth."


def resolve_install_package(tool_name: str, tools_cfg: dict[str, Any]) -> str:
    """Resolve OS-appropriate package install suggestion from tools.toml."""
    cfg = tools_cfg.get(tool_name, {})
    if sys.platform.startswith("linux"):
        pkg = cfg.get("apt_package", tool_name)
        return f"sudo apt install {pkg}"
    if sys.platform.startswith("win"):
        pkg = cfg.get("choco_package", tool_name)
        return f"choco install {pkg}"
    if sys.platform == "darwin":
        pkg = cfg.get("brew_package", tool_name)
        return f"brew install {pkg}"
    return f"install {tool_name}"


def generate_problems_and_actions(
    smoke_results: dict[str, ToolSmokeResult],
    discovery_results: dict[str, DiscoveryResult],
    tools_cfg: dict[str, Any],
    match_result: Optional[MatchResult],
) -> list[dict[str, str]]:
    """Generate problem descriptions and templated remediation actions."""
    problems: list[dict[str, str]] = []

    diff_map = {}
    if match_result and match_result.diff:
        for d in match_result.diff:
            diff_map[d.field] = d

    for tool_name, smoke in smoke_results.items():
        if smoke.overall == "NOT_INSTALLED":
            pkg_cmd = resolve_install_package(tool_name, tools_cfg)
            problems.append(
                {
                    "tool": tool_name,
                    "issue": "Tool is not installed",
                    "action": f"install {tool_name} via {pkg_cmd}",
                }
            )
        elif smoke.overall == "UNHEALTHY":
            failed_lvl = "Unknown"
            reason = "Smoke test failed"
            for lvl in smoke.levels:
                if lvl.status == "FAIL":
                    failed_lvl = lvl.level
                    reason = lvl.reason
                    break

            action = f"Check {tool_name} installation and dependencies: {reason}"
            if tool_name in diff_map:
                diff_item = diff_map[tool_name]
                if diff_item.known_good and diff_item.known_good != "not-installed":
                    action += f" (closest verified version: {diff_item.known_good})"

            problems.append(
                {
                    "tool": tool_name,
                    "issue": f"{failed_lvl} functionality failure: {reason}",
                    "action": action,
                }
            )

    return problems


def build_report_data(
    manifest: dict[str, Any],
    fingerprint_result: Any,
    match_result: Optional[MatchResult],
    discovery_results: dict[str, DiscoveryResult],
    smoke_results: dict[str, ToolSmokeResult],
    health_result: SystemHealthResult,
    risks: list[ToolRisk],
    tools_cfg: dict[str, Any],
) -> dict[str, Any]:
    """Assemble all diagnostic components into a structured report dictionary."""
    problems = generate_problems_and_actions(
        smoke_results=smoke_results,
        discovery_results=discovery_results,
        tools_cfg=tools_cfg,
        match_result=match_result,
    )

    resolved_by = [
        {
            "tool": tool_name,
            "status": disc.status,
            "path": disc.path or "-",
            "source": disc.source or "-",
        }
        for tool_name, disc in discovery_results.items()
    ]

    return {
        "header": {
            "short_id": fingerprint_result.short_id,
            "readable_id": fingerprint_result.readable_id,
            "full_hash": fingerprint_result.full_hash,
            "manifest": manifest,
        },
        "registry": match_result.to_dict() if match_result else None,
        "smoke_tests": {tool: res.to_dict() for tool, res in smoke_results.items()},
        "health": health_result.to_dict(),
        "risk": [r.to_dict() for r in risks],
        "resolved_by": resolved_by,
        "problems": problems,
        "note": HISTORICAL_NOTE,
    }


def format_dynamic_table(headers: list[str], rows: list[list[str]], indent: str = "") -> list[str]:
    """Format a table with dynamically calculated column widths."""
    if not rows:
        header_line = indent + "  ".join(headers)
        return [header_line, indent + "-" * max(80, len(header_line))]

    col_widths = [len(h) for h in headers]
    for row in rows:
        for idx, cell in enumerate(row):
            if idx < len(col_widths):
                col_widths[idx] = max(col_widths[idx], len(str(cell)))

    header_line = indent + "  ".join(f"{h:<{col_widths[i]}}" for i, h in enumerate(headers))
    sep_width = max(80, sum(col_widths) + 2 * (len(headers) - 1))
    sep_line = indent + "-" * sep_width

    lines = [header_line, sep_line]
    for row in rows:
        row_cells = []
        for i, cell in enumerate(row):
            cell_str = str(cell)
            if i < len(col_widths) - 1:
                row_cells.append(f"{cell_str:<{col_widths[i]}}")
            else:
                row_cells.append(cell_str)
        lines.append(indent + "  ".join(row_cells))
    return lines


def render_text(report: dict[str, Any]) -> str:
    """Render report as a clean human-readable console string."""
    header = report["header"]
    lines = [
        "=" * 80,
        "eSim Environment Diagnostic Report (doctor)",
        "=" * 80,
        f"Readable ID:  {header['readable_id']}",
        f"Fingerprint:  {header['full_hash']} ({header['short_id']})",
        "",
        "--- [1] REGISTRY MATCH ---",
    ]

    reg = report.get("registry")
    if reg and reg.get("status"):
        ref_id = reg.get("entry", {}).get("short_id", "-") if reg.get("entry") else "-"
        lines.append(f"Status:   {reg['status']} (distance: {reg['distance']:.4f})")
        lines.append(f"Closest:  {ref_id}")
        diff_list = reg.get("diff", [])
        if diff_list:
            lines.append("Diff:")
            diff_headers = ["FIELD", "CURRENT", "KNOWN_GOOD", "MISMATCH", "WEIGHT", "IGNORED"]
            diff_rows = [
                [
                    str(d["field"]),
                    str(d["current"]),
                    str(d["known_good"]),
                    f"{d['mismatch']:.2f}",
                    f"{d['weight']:.4f}",
                    "yes" if d["ignored"] else "no",
                ]
                for d in diff_list
            ]
            lines.extend(format_dynamic_table(diff_headers, diff_rows, indent="  "))
    else:
        lines.append("Registry is empty. Match: UNKNOWN")

    lines.append("")
    lines.append("--- [2] SMOKE TESTS (L1-L4) ---")
    smoke_headers = ["TOOL", "L1", "L2", "L3", "L4", "OVERALL", "REASON"]
    smoke_rows = []
    for tool_name, smoke in report.get("smoke_tests", {}).items():
        lvl_map = {lvl["level"]: lvl["status"] for lvl in smoke.get("levels", [])}
        l1 = lvl_map.get("L1", "-")
        l2 = lvl_map.get("L2", "-")
        l3 = lvl_map.get("L3", "-")
        l4 = lvl_map.get("L4", "SKIPPED")
        overall = smoke.get("overall", "-")

        reason = ""
        for lvl in smoke.get("levels", []):
            if lvl["status"] in ("FAIL", "SKIPPED") and lvl["reason"]:
                reason = lvl["reason"]
                break
        smoke_rows.append([tool_name, l1, l2, l3, l4, overall, reason])
    lines.extend(format_dynamic_table(smoke_headers, smoke_rows))

    lines.append("")
    lines.append("--- [3] FUNCTION HEALTH ---")
    fn_headers = ["FUNCTION", "STATUS", "FAILING TOOLS"]
    fn_rows = []
    for fn_name, fn_data in report.get("health", {}).get("functions", {}).items():
        failing = ", ".join(f["tool"] for f in fn_data.get("failing_tools", [])) or "-"
        fn_rows.append([fn_name, fn_data["status"], failing])
    lines.extend(format_dynamic_table(fn_headers, fn_rows))

    lines.append("")
    lines.append("--- [4] RISK ENGINE ---")
    risk_headers = ["TOOL", "RISK", "LEVEL", "BLOCKED", "AFFECTED FUNCTIONS"]
    risk_rows = []
    for r in report.get("risk", []):
        risk_str = f"{r['risk']:.2f}" if r["risk"] is not None else "-"
        blocked_str = "YES" if r["blocked"] else "no"
        aff = ", ".join(r["affected_functions"]) or "-"
        risk_rows.append([r["tool"], risk_str, r["level"], blocked_str, aff])
    lines.extend(format_dynamic_table(risk_headers, risk_rows))

    lines.append("")
    lines.append("--- [5] RESOLVED BY ---")
    res_headers = ["TOOL", "STATUS", "RESOLVED BY (SOURCE)", "PATH"]
    res_rows = []
    for res in report.get("resolved_by", []):
        res_rows.append([res["tool"], res["status"], res["source"], res["path"]])
    lines.extend(format_dynamic_table(res_headers, res_rows))

    lines.append("")
    lines.append("--- [6] PROBLEMS & SUGGESTED ACTIONS ---")
    problems = report.get("problems", [])
    if problems:
        for p in problems:
            lines.append(f"* [{p['tool']}] {p['issue']}")
            lines.append(f"  -> Action: {p['action']}")
    else:
        lines.append("No problems detected. All tested tools are healthy.")

    lines.append("=" * 80)
    lines.append(f"Note: {report.get('note', HISTORICAL_NOTE)}")
    lines.append("=" * 80)
    return "\n".join(lines)


def render_json(report: dict[str, Any], indent: int = 2) -> str:
    """Render report as formatted JSON string."""
    return json.dumps(report, indent=indent)
