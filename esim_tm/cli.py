"""Command-line interface for esim-tm."""

import argparse
import json
import logging
from pathlib import Path
import sys
from typing import Optional, Sequence

from esim_tm.config import (
    load_functions,
    load_mandatory_config,
    load_matching_config,
    load_settings,
    load_tools,
    load_user_override,
)
from esim_tm.discovery import DiscoveryResult, discover_all_tools
from esim_tm.fingerprint import generate_fingerprint
from esim_tm.functions import resolve_selected_functions
from esim_tm.health import evaluate_system_health
from esim_tm.manifest import build_manifest
from esim_tm.matching import MatchResult, match_environment
from esim_tm.registry import add_verified, load_registry, lookup
from esim_tm.report import build_report_data, render_json, render_text
from esim_tm.risk import ToolRisk, assess_environment_risks
from esim_tm.smoke.runner import run_all_smoke_tests
from esim_tm.trace import Trace

logger = logging.getLogger("esim_tm")

EMPTY_REGISTRY_MESSAGE = "Registry is empty. No verified environments yet."
HEALTH_CHECK_NOTE = (
    "Exact fingerprint match is historical evidence only. Local health checks are still required."
)
RISK_NOTE = "Risk prioritises attention, it does NOT decide health. Health (L1-L4) arrives in a later prompt."


def format_discover_table(results: dict[str, DiscoveryResult]) -> str:
    """Format discovery results as a text table."""
    lines = [
        "=" * 80,
        f"{'TOOL':<14} {'STATUS':<16} {'VERSION':<12} {'SOURCE':<16} {'PATH'}",
        "-" * 80,
    ]
    for tool_name, res in results.items():
        ver = res.normalised_version or "-"
        src = res.source or "-"
        path = res.path or "-"
        lines.append(f"{tool_name:<14} {res.status:<16} {ver:<12} {src:<16} {path}")
    lines.append("=" * 80)
    return "\n".join(lines)


def format_fingerprint_text(manifest: dict, readable_id: str, short_id: str, full_hash: str) -> str:
    """Format fingerprint result as human-readable text."""
    tools_lines = []
    for tool_name, ver in sorted(manifest.get("tools", {}).items()):
        tools_lines.append(f"    {tool_name:<12}: {ver}")

    lines = [
        "=" * 80,
        "eSim Environment Fingerprint",
        "=" * 80,
        f"Readable ID: {readable_id}",
        f"Short ID:    {short_id}",
        f"Full Hash:   {full_hash}",
        "",
        "Manifest:",
        f"  Schema:      v{manifest.get('schema_version')}",
        f"  OS:          {manifest.get('os')} ({manifest.get('os_version')})",
        f"  Arch:        {manifest.get('arch')}",
        f"  Python:      {manifest.get('python')}",
        f"  eSim:        {manifest.get('esim')}",
        "  Tools:",
        *tools_lines,
        "=" * 80,
    ]
    return "\n".join(lines)


def format_match_table(result: MatchResult) -> str:
    """Format match result and diff as a human-readable table."""
    ref_short = result.entry.get("short_id", "-") if result.entry else "-"
    lines = [
        "=" * 80,
        "Environment Match Result",
        "=" * 80,
        f"Match Status:   {result.status}",
        f"Distance:       {result.distance:.4f}",
        f"Closest Entry:  {ref_short}",
        "",
        "Diff Table:",
        f"{'FIELD':<16} {'CURRENT':<14} {'KNOWN_GOOD':<14} {'MISMATCH':<10} {'WEIGHT':<8} {'IGNORED'}",
        "-" * 80,
    ]
    if result.diff:
        for d in result.diff:
            curr = str(d.current)
            known = str(d.known_good)
            ignored_str = "yes" if d.ignored else "no"
            lines.append(
                f"{d.field:<16} {curr:<14} {known:<14} {d.mismatch:<10.2f} {d.weight:<8.4f} {ignored_str}"
            )
    else:
        lines.append("  (No differences - exact environment match)")
    lines.append("-" * 80)
    lines.append(f"Note: {result.note}")
    lines.append("=" * 80)
    return "\n".join(lines)


def format_risk_table(risks: list[ToolRisk]) -> str:
    """Format risk results as a human-readable table."""
    lines = [
        "=" * 80,
        "Tool Functional Risk Analysis",
        "=" * 80,
        f"{'TOOL':<14} {'RISK':<10} {'LEVEL':<16} {'BLOCKED':<10} {'AFFECTED FUNCTIONS'}",
        "-" * 80,
    ]
    for r in risks:
        risk_str = f"{r.risk:.2f}" if r.risk is not None else "-"
        blocked_str = "YES" if r.blocked else "no"
        affected = ", ".join(r.affected_functions) if r.affected_functions else "-"
        lines.append(f"{r.tool:<14} {risk_str:<10} {r.level:<16} {blocked_str:<10} {affected}")
    lines.append("-" * 80)
    lines.append(f"Note: {RISK_NOTE}")
    lines.append("=" * 80)
    return "\n".join(lines)


def cmd_discover(args: argparse.Namespace) -> int:
    """Handle 'discover' command."""
    tools_cfg = load_tools(args.config_dir, args.override)
    settings = load_settings(args.config_dir)
    overrides = load_user_override(args.override)

    results = discover_all_tools(tools_cfg, settings, overrides)

    if args.json:
        output_data = [res.to_dict() for res in results.values()]
        sys.stdout.write(json.dumps(output_data, indent=2) + "\n")
    else:
        sys.stdout.write(format_discover_table(results) + "\n")

    return 0


def cmd_fingerprint(args: argparse.Namespace) -> int:
    """Handle 'fingerprint' command."""
    tools_cfg = load_tools(args.config_dir, args.override)
    settings = load_settings(args.config_dir)
    overrides = load_user_override(args.override)

    results = discover_all_tools(tools_cfg, settings, overrides)
    manifest = build_manifest(results)
    fp = generate_fingerprint(manifest)

    if args.json:
        payload = {
            "manifest": manifest,
            "readable_id": fp.readable_id,
            "short_id": fp.short_id,
            "full_hash": fp.full_hash,
        }
        sys.stdout.write(json.dumps(payload, indent=2) + "\n")
    else:
        sys.stdout.write(
            format_fingerprint_text(manifest, fp.readable_id, fp.short_id, fp.full_hash) + "\n"
        )

    return 0


def cmd_lookup(args: argparse.Namespace) -> int:
    """Handle 'lookup' command."""
    registry = load_registry(args.registry)
    if not registry:
        if args.json:
            sys.stdout.write(
                json.dumps({"status": "EMPTY", "message": EMPTY_REGISTRY_MESSAGE}, indent=2) + "\n"
            )
        else:
            sys.stdout.write(f"{EMPTY_REGISTRY_MESSAGE}\n")
        return 0

    tools_cfg = load_tools(args.config_dir, args.override)
    settings = load_settings(args.config_dir)
    overrides = load_user_override(args.override)

    results = discover_all_tools(tools_cfg, settings, overrides)
    manifest = build_manifest(results)
    fp = generate_fingerprint(manifest)

    entry = lookup(fp.full_hash, registry)

    if entry:
        if args.json:
            payload = {
                "status": "FOUND",
                "fingerprint": fp.full_hash,
                "short_id": fp.short_id,
                "entry": entry,
                "note": HEALTH_CHECK_NOTE,
            }
            sys.stdout.write(json.dumps(payload, indent=2) + "\n")
        else:
            lines = [
                f"Exact Fingerprint Lookup: FOUND",
                f"Fingerprint: {fp.full_hash} ({fp.short_id})",
                f"Verified by: {entry.get('verified_by')} at {entry.get('verified_at')}",
                f"Note: {HEALTH_CHECK_NOTE}",
            ]
            sys.stdout.write("\n".join(lines) + "\n")
    else:
        if args.json:
            payload = {
                "status": "NOT FOUND",
                "fingerprint": fp.full_hash,
                "short_id": fp.short_id,
                "note": HEALTH_CHECK_NOTE,
            }
            sys.stdout.write(json.dumps(payload, indent=2) + "\n")
        else:
            lines = [
                f"Exact Fingerprint Lookup: NOT FOUND",
                f"Fingerprint: {fp.full_hash} ({fp.short_id})",
                f"Note: {HEALTH_CHECK_NOTE}",
            ]
            sys.stdout.write("\n".join(lines) + "\n")

    return 0


def cmd_match(args: argparse.Namespace) -> int:
    """Handle 'match' command."""
    registry = load_registry(args.registry)
    if not registry:
        if args.json:
            payload = {
                "status": "UNKNOWN",
                "distance": 1.0,
                "entry": None,
                "diff": [],
                "message": EMPTY_REGISTRY_MESSAGE,
            }
            sys.stdout.write(json.dumps(payload, indent=2) + "\n")
        else:
            sys.stdout.write(f"{EMPTY_REGISTRY_MESSAGE}\n")
        return 0

    tools_cfg = load_tools(args.config_dir, args.override)
    settings = load_settings(args.config_dir)
    overrides = load_user_override(args.override)
    matching_cfg = load_matching_config(args.config_dir)
    functions_cfg = load_functions(args.config_dir, tools_cfg)

    selected = resolve_selected_functions(
        cli_flag=args.functions,
        overrides=overrides,
        functions_cfg=functions_cfg,
    )

    results = discover_all_tools(tools_cfg, settings, overrides)
    manifest = build_manifest(results)

    match_result = match_environment(
        current_manifest=manifest,
        registry=registry,
        selected_functions=selected,
        matching_cfg=matching_cfg,
        settings_cfg=settings,
        functions_cfg=functions_cfg,
    )

    if args.json:
        sys.stdout.write(json.dumps(match_result.to_dict(), indent=2) + "\n")
    else:
        sys.stdout.write(format_match_table(match_result) + "\n")

    return 0


def cmd_risk(args: argparse.Namespace) -> int:
    """Handle 'risk' command."""
    registry = load_registry(args.registry)
    if not registry:
        if args.json:
            sys.stdout.write(
                json.dumps({"risk": [], "message": EMPTY_REGISTRY_MESSAGE}, indent=2) + "\n"
            )
        else:
            sys.stdout.write(f"{EMPTY_REGISTRY_MESSAGE}\n")
        return 0

    tools_cfg = load_tools(args.config_dir, args.override)
    settings = load_settings(args.config_dir)
    overrides = load_user_override(args.override)
    matching_cfg = load_matching_config(args.config_dir)
    functions_cfg = load_functions(args.config_dir, tools_cfg)

    selected = resolve_selected_functions(
        cli_flag=args.functions,
        overrides=overrides,
        functions_cfg=functions_cfg,
    )

    results = discover_all_tools(tools_cfg, settings, overrides)
    manifest = build_manifest(results)

    match_res = match_environment(
        current_manifest=manifest,
        registry=registry,
        selected_functions=selected,
        matching_cfg=matching_cfg,
        settings_cfg=settings,
        functions_cfg=functions_cfg,
    )

    ref_manifest = match_res.entry.get("manifest") if match_res.entry else None

    risks = assess_environment_risks(
        current_manifest=manifest,
        reference_manifest=ref_manifest,
        selected_functions=selected,
        functions_cfg=functions_cfg,
        settings_cfg=settings,
        matching_cfg=matching_cfg,
    )

    if args.json:
        sys.stdout.write(json.dumps([r.to_dict() for r in risks], indent=2) + "\n")
    else:
        sys.stdout.write(format_risk_table(risks) + "\n")

    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    """Handle 'doctor' command.

    Flow: discover -> manifest -> fingerprint -> registry lookup & match
          -> parallel smoke tests -> health -> risk -> report.
    """
    settings = load_settings(args.config_dir)
    log_file = getattr(args, "log_file", None) or settings.get("log_file")
    trace = Trace(log_file=log_file)

    tools_cfg = load_tools(args.config_dir, args.override)
    overrides = load_user_override(args.override)
    functions_cfg = load_functions(args.config_dir, tools_cfg)
    mandatory_cfg = load_mandatory_config(args.config_dir, tools_cfg, functions_cfg)
    matching_cfg = load_matching_config(args.config_dir)

    selected = resolve_selected_functions(
        cli_flag=args.functions,
        overrides=overrides,
        functions_cfg=functions_cfg,
    )

    trace.add("workflow", "system", "INFO", f"Starting doctor for functions: {', '.join(selected)}")

    # 1. Discover
    discovery_results = discover_all_tools(tools_cfg, settings, overrides)

    # 2. Manifest & Fingerprint
    manifest = build_manifest(discovery_results)
    fp = generate_fingerprint(manifest)

    # 3. Registry & Match
    registry = load_registry(args.registry)
    if registry:
        match_res = match_environment(
            current_manifest=manifest,
            registry=registry,
            selected_functions=selected,
            matching_cfg=matching_cfg,
            settings_cfg=settings,
            functions_cfg=functions_cfg,
        )
    else:
        match_res = None

    # 4. Parallel Smoke Tests
    smoke_results = run_all_smoke_tests(
        discovery_results=discovery_results,
        tools_cfg=tools_cfg,
        selected_functions=selected,
        functions_cfg=functions_cfg,
        settings_cfg=settings,
        trace=trace,
    )

    # 5. Function Health
    health_result = evaluate_system_health(
        smoke_results=smoke_results,
        selected_functions=selected,
        mandatory_cfg=mandatory_cfg,
        functions_cfg=functions_cfg,
    )

    # 6. Risk Engine
    ref_manifest = match_res.entry.get("manifest") if (match_res and match_res.entry) else None
    risks = assess_environment_risks(
        current_manifest=manifest,
        reference_manifest=ref_manifest,
        selected_functions=selected,
        functions_cfg=functions_cfg,
        settings_cfg=settings,
        matching_cfg=matching_cfg,
    )

    # 7. Report Generation
    report_data = build_report_data(
        manifest=manifest,
        fingerprint_result=fp,
        match_result=match_res,
        discovery_results=discovery_results,
        smoke_results=smoke_results,
        health_result=health_result,
        risks=risks,
        tools_cfg=tools_cfg,
    )

    if args.json:
        sys.stdout.write(render_json(report_data) + "\n")
    else:
        sys.stdout.write(render_text(report_data) + "\n")

    # 8. Handle --save-verified
    if getattr(args, "save_verified", False):
        if not health_result.verifiable:
            sys.stderr.write(
                "Refusing --save-verified: environment is not verifiable (mandatory tools failed L1-L3 checks).\n"
            )
            return 1

        test_summary = {
            "status": "verified",
            "selected_functions": selected,
            "l4_status": "SKIPPED",
            "tools": {
                t: {
                    "overall": res.overall,
                    "levels": {lvl.level: lvl.status for lvl in res.levels},
                }
                for t, res in smoke_results.items()
            },
        }
        add_verified(
            manifest=manifest,
            test_summary=test_summary,
            verified_by="local",
            source="local",
            path=args.registry,
        )
        if not args.json:
            sys.stdout.write(f"\n[+] Environment verified and saved to registry ({fp.short_id})\n")

    # Exit code: 0 if no selected function is BROKEN, else 1
    any_broken = any(fn_h.status == "BROKEN" for fn_h in health_result.functions.values())
    return 1 if any_broken else 0


def build_parser() -> argparse.ArgumentParser:
    """Construct command-line argument parser."""
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--config-dir",
        type=str,
        default=None,
        help="Path to configuration directory (defaults to ./config)",
    )
    common.add_argument(
        "--override",
        type=str,
        default=None,
        help="Path to user override TOML file (defaults to ./esim-tm.toml)",
    )
    common.add_argument(
        "--registry",
        type=str,
        default=None,
        help="Path to verified registry JSON file (defaults to data/compat.json)",
    )
    common.add_argument(
        "--functions",
        type=str,
        default=None,
        help="Comma-separated list of functions to consider (e.g. analog_simulation,pcb_design)",
    )
    common.add_argument(
        "--json",
        action="store_true",
        help="Output results in JSON format",
    )
    common.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Enable verbose logging output",
    )

    parser = argparse.ArgumentParser(
        prog="esim-tm",
        description="Automated Tool Manager for eSim (FOSSEE Task 5)",
        parents=[common],
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    # discover subcommand
    subparsers.add_parser(
        "discover",
        parents=[common],
        help="Inspect system for eSim external tools and print status",
    )

    # fingerprint subcommand
    subparsers.add_parser(
        "fingerprint",
        parents=[common],
        help="Build environment manifest and calculate canonical SHA-256 fingerprint",
    )

    # lookup subcommand
    subparsers.add_parser(
        "lookup",
        parents=[common],
        help="Exact fingerprint lookup against verified registry",
    )

    # match subcommand
    subparsers.add_parser(
        "match",
        parents=[common],
        help="Weighted nearest-match against verified registry with diff",
    )

    # risk subcommand
    subparsers.add_parser(
        "risk",
        parents=[common],
        help="Assess per-tool functional risk against closest verified environment",
    )

    # doctor subcommand
    parser_doctor = subparsers.add_parser(
        "doctor",
        parents=[common],
        help="Comprehensive multi-level smoke testing and functional health diagnosis",
    )
    parser_doctor.add_argument(
        "--save-verified",
        action="store_true",
        help="Save environment to registry if all mandatory tools pass L1-L3 checks",
    )
    parser_doctor.add_argument(
        "--log-file",
        type=str,
        default=None,
        help="File path to record execution trace log",
    )

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Main CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.WARNING,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    try:
        if args.command == "discover":
            return cmd_discover(args)
        if args.command == "fingerprint":
            return cmd_fingerprint(args)
        if args.command == "lookup":
            return cmd_lookup(args)
        if args.command == "match":
            return cmd_match(args)
        if args.command == "risk":
            return cmd_risk(args)
        if args.command == "doctor":
            return cmd_doctor(args)
        parser.print_help()
        return 1
    except Exception as exc:
        logger.error("Command '%s' failed: %s", args.command, exc)
        sys.stderr.write(f"Error: {exc}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
