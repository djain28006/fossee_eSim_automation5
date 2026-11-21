"""Command-line interface for esim-tm."""

import argparse
import json
import logging
from pathlib import Path
import sys
from typing import Optional, Sequence

from esim_tm import __version__
from esim_tm.config import (
    load_functions,
    load_mandatory_config,
    load_matching_config,
    load_settings,
    load_tools,
    load_user_override,
)
from esim_tm.db import clear_failures, get_default_db_path, list_actions, list_history
from esim_tm.discovery import DiscoveryResult, discover_all_tools
from esim_tm.fingerprint import generate_fingerprint
from esim_tm.functions import resolve_selected_functions
from esim_tm.gears import render_gears_html
from esim_tm.health import evaluate_system_health
from esim_tm.manifest import build_manifest
from esim_tm.matching import MatchResult, match_environment
from esim_tm.registry import add_verified, load_registry, lookup
from esim_tm.report import build_report_data, render_json, render_text
from esim_tm.risk import ToolRisk, assess_environment_risks
from esim_tm.path_mgr import (
    add_path_entry,
    backup_path,
    generate_export_snippet,
    get_current_path_entries,
    inspect_path,
    remove_path_entry,
    restore_path,
    validate_override_config,
)
from esim_tm.smoke.runner import run_all_smoke_tests
from esim_tm.trace import Trace
from esim_tm.transaction import TransactionManager
from esim_tm.updates import check_updates, render_update_box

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

        all_mand: set[str] = set()
        for fn in selected:
            all_mand.update(mandatory_cfg.get(fn, []))

        test_summary = {
            "status": "verified",
            "selected_functions": selected,
            "mandatory_tools": sorted(all_mand),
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

    # 9. Handle --gears
    if getattr(args, "gears", False):
        out_path = Path(getattr(args, "out", None) or "reports/esim-tm-gears.html")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        html_str = render_gears_html(
            manifest=manifest,
            fingerprint_result=fp,
            match_result=match_res,
            smoke_results=smoke_results,
            health_result=health_result,
            risks=risks,
            selected_functions=selected,
            functions_cfg=functions_cfg,
            config_dir=args.config_dir,
        )
        out_path.write_text(html_str, encoding="utf-8")
        if not args.json:
            sys.stdout.write(f"\n[+] Watch-face diagnostic dial rendered to: {out_path}\n")

    # Exit code: 0 if no selected function is BROKEN, else 1
    any_broken = any(fn_h.status == "BROKEN" for fn_h in health_result.functions.values())
    return 1 if any_broken else 0


def cmd_check_updates(args: argparse.Namespace) -> int:
    """Handle 'check-updates' command."""
    res = check_updates(
        selected_functions=args.functions,
        force=args.force,
        registry_path=args.registry,
        config_dir=args.config_dir,
        override_path=args.override,
    )
    if args.json:
        sys.stdout.write(json.dumps(res.to_dict(), indent=2) + "\n")
        return 0

    if res.throttled:
        sys.stdout.write(f"{res.message}\n")
        return 0

    if not res.updates:
        sys.stdout.write("No updates available. All tools are up to date.\n")
        return 0

    for u in res.updates:
        sys.stdout.write(render_update_box(u) + "\n\n")
    return 0


def cmd_install(args: argparse.Namespace) -> int:
    """Handle 'install' command."""
    mgr = TransactionManager(
        config_dir=args.config_dir,
        override_path=args.override,
        registry_path=args.registry,
    )
    res = mgr.install_or_update(
        tool=args.tool,
        target_version=args.version,
        action_name="install",
        selected_functions=args.functions,
        dry_run=args.dry_run,
        yes=args.yes,
        simulate_failure=args.simulate_failure,
        force=getattr(args, "force", False),
    )
    if args.json:
        sys.stdout.write(json.dumps(res.to_dict(), indent=2) + "\n")
    else:
        sys.stdout.write(f"{res.message}\n")
    return 0 if res.success else 1


def cmd_update(args: argparse.Namespace) -> int:
    """Handle 'update' command."""
    mgr = TransactionManager(
        config_dir=args.config_dir,
        override_path=args.override,
        registry_path=args.registry,
    )
    if getattr(args, "all", False):
        check_res = check_updates(
            force=True,
            selected_functions=args.functions,
            registry_path=args.registry,
            config_dir=args.config_dir,
            override_path=args.override,
        )
        if not check_res.updates:
            if args.json:
                sys.stdout.write(json.dumps({"message": "No updates available to apply", "updates": []}) + "\n")
            else:
                sys.stdout.write("No updates available to apply.\n")
            return 0

        all_ok = True
        results = []
        for u in check_res.updates:
            res = mgr.install_or_update(
                tool=u.tool,
                target_version=u.candidate_version,
                action_name="update",
                selected_functions=args.functions,
                dry_run=args.dry_run,
                yes=args.yes,
                simulate_failure=args.simulate_failure,
                force=getattr(args, "force", False),
            )
            results.append(res.to_dict())
            if not res.success:
                all_ok = False
                if not args.json:
                    sys.stdout.write(f"Failed to update {u.tool}: {res.message}\n")
                break
            else:
                if not args.json:
                    sys.stdout.write(f"Updated {u.tool}: {res.message}\n")

        if args.json:
            sys.stdout.write(json.dumps(results, indent=2) + "\n")
        return 0 if all_ok else 1
    else:
        if not args.tool:
            sys.stderr.write("Error: tool name or --all must be specified for update.\n")
            return 1
        res = mgr.install_or_update(
            tool=args.tool,
            action_name="update",
            selected_functions=args.functions,
            dry_run=args.dry_run,
            yes=args.yes,
            simulate_failure=args.simulate_failure,
            force=getattr(args, "force", False),
        )
        if args.json:
            sys.stdout.write(json.dumps(res.to_dict(), indent=2) + "\n")
        else:
            sys.stdout.write(f"{res.message}\n")
        return 0 if res.success else 1


def cmd_history(args: argparse.Namespace) -> int:
    """Handle 'history' command."""
    if getattr(args, "clear_failures", False):
        if not getattr(args, "yes", False):
            sys.stdout.write("Clear all failed-fingerprint records from database? [y/N]: ")
            sys.stdout.flush()
            try:
                choice = input().strip().lower()
                if choice not in ("y", "yes"):
                    sys.stdout.write("Operation cancelled.\n")
                    return 0
            except EOFError:
                sys.stdout.write("Operation cancelled.\n")
                return 0

        cleared_count = clear_failures()
        if args.json:
            sys.stdout.write(
                json.dumps({"status": "SUCCESS", "cleared_records": cleared_count}, indent=2) + "\n"
            )
        else:
            sys.stdout.write(f"Cleared {cleared_count} failed-fingerprint record(s) from database.\n")
        return 0

    records = list_history(limit=args.limit)
    actions = list_actions(limit=args.limit)

    if args.json:
        payload = {
            "environments": records,
            "actions": actions,
        }
        sys.stdout.write(json.dumps(payload, indent=2) + "\n")
        return 0

    if not records and not actions:
        sys.stdout.write("No history records found.\n")
        return 0

    lines = []
    if records:
        lines.extend(
            [
                "=" * 80,
                "Historical Environments:",
                "=" * 80,
                f"{'ID':<6} {'SHORT ID':<12} {'CREATED AT':<28} {'LABEL':<12} {'READABLE ID'}",
                "-" * 80,
            ]
        )
        for r in records:
            lbl = r.get("label") or "-"
            lines.append(f"{r['id']:<6} {r['short_id']:<12} {r['created_at']:<28} {lbl:<12} {r['readable_id']}")
        lines.append("=" * 80)

    if actions:
        if lines:
            lines.append("")
        lines.extend(
            [
                "=" * 80,
                "Operational Audit Actions:",
                "=" * 80,
                f"{'ID':<6} {'TIMESTAMP':<28} {'ACTION':<12} {'TOOL':<12} {'OUTCOME':<18}",
                "-" * 80,
            ]
        )
        for a in actions:
            lines.append(
                f"{a['id']:<6} {a['ts']:<28} {a['action']:<12} {a['tool']:<12} {a['outcome']:<18}"
            )
        lines.append("=" * 80)

    sys.stdout.write("\n".join(lines) + "\n")
    return 0


def cmd_rollback(args: argparse.Namespace) -> int:
    """Handle 'rollback' command."""
    mgr = TransactionManager(
        config_dir=args.config_dir,
        override_path=args.override,
        registry_path=args.registry,
    )
    res = mgr.rollback_to_environment(
        target_env_id=args.to_env,
        dry_run=args.dry_run,
        yes=args.yes,
    )
    if args.json:
        sys.stdout.write(json.dumps(res.to_dict(), indent=2) + "\n")
    else:
        sys.stdout.write(f"{res.message}\n")
    return 0 if res.success else 1


def cmd_ui(args: argparse.Namespace) -> int:
    """Handle 'ui' command: launch interactive precision mechanical watch dashboard."""
    import webbrowser

    target_html = Path(getattr(args, "out", None) or "docs/index.html")
    if not target_html.is_absolute():
        target_html = Path.cwd() / target_html

    # Check if we should generate live environment state
    if not getattr(args, "no_live", False):
        try:
            settings = load_settings(args.config_dir)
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

            discovery_results = discover_all_tools(tools_cfg, settings, overrides)
            manifest = build_manifest(discovery_results)
            fp = generate_fingerprint(manifest)

            registry = load_registry(args.registry)
            match_res = None
            if registry:
                match_res = match_environment(
                    current_manifest=manifest,
                    registry=registry,
                    selected_functions=selected,
                    matching_cfg=matching_cfg,
                    settings_cfg=settings,
                    functions_cfg=functions_cfg,
                )

            smoke_results = run_all_smoke_tests(
                discovery_results=discovery_results,
                tools_cfg=tools_cfg,
                selected_functions=selected,
                functions_cfg=functions_cfg,
                settings_cfg=settings,
            )

            health_result = evaluate_system_health(
                smoke_results=smoke_results,
                selected_functions=selected,
                mandatory_cfg=mandatory_cfg,
                functions_cfg=functions_cfg,
            )

            ref_manifest = match_res.entry.get("manifest") if (match_res and match_res.entry) else None
            risks_list = assess_environment_risks(
                current_manifest=manifest,
                reference_manifest=ref_manifest,
                selected_functions=selected,
                functions_cfg=functions_cfg,
                settings_cfg=settings,
                matching_cfg=matching_cfg,
            )
            risks_map = {r.tool: r for r in risks_list}

            tools_state = {}
            for t_name in ["ngspice", "kicad", "ghdl", "verilator", "python"]:
                d_res = discovery_results.get(t_name)
                s_res = smoke_results.get(t_name)
                r_item = risks_map.get(t_name)

                # Determine status
                if not d_res or d_res.status == "not_installed":
                    t_status = "MISSING"
                elif s_res and s_res.overall == "FAIL":
                    t_status = "BROKEN"
                elif r_item and r_item.level in ("MEDIUM", "HIGH"):
                    t_status = "DEGRADED"
                else:
                    t_status = "WORKING"

                levels_dict = {lvl.level: lvl.status for lvl in s_res.levels} if s_res else {}
                expected_ver = ref_manifest.get("tools", {}).get(t_name, "-") if ref_manifest else "-"
                risk_val_str = f"{r_item.risk:.2f}" if (r_item and r_item.risk is not None) else "0.00"
                risk_score_str = f"{r_item.level} ({risk_val_str})" if r_item else "LOW (0.00)"

                tools_state[t_name] = {
                    "status": t_status,
                    "version": d_res.normalised_version if (d_res and d_res.normalised_version) else "not-installed",
                    "expected": expected_ver,
                    "path": d_res.path if (d_res and d_res.path) else "-",
                    "source": d_res.source if (d_res and d_res.source) else "-",
                    "l1": levels_dict.get("L1", "SKIPPED"),
                    "l2": levels_dict.get("L2", "SKIPPED"),
                    "l3": levels_dict.get("L3", "SKIPPED"),
                    "l4": "SKIPPED",
                    "risk": risk_score_str,
                }

                if tools_state[t_name]["l1"] == "FAIL":
                    tools_state[t_name]["status"] = "MISSING"

            match_text = match_res.status if match_res else "UNKNOWN"
            if match_res and match_res.status == "EXACT_FOR_SELECTED":
                match_text = "EXACT for selected functions"

            workflows_state = {
                fn: f_stat.status
                for fn, f_stat in health_result.functions.items()
            }

            live_env_payload = {
                "name": f"Current Machine ({manifest.get('os', 'Unknown')} {manifest.get('arch', '')})",
                "shortId": fp.short_id,
                "matchStatus": match_text,
                "tools": tools_state,
                "workflows": workflows_state,
            }

            live_js_path = target_html.parent / "live_env.js"
            live_js_content = f"// Generated by esim-tm ui on {manifest.get('os')} {manifest.get('arch')}\nwindow.__LIVE_ESIM_ENV__ = {json.dumps(live_env_payload, indent=2)};\n"
            live_js_path.parent.mkdir(parents=True, exist_ok=True)
            live_js_path.write_text(live_js_content, encoding="utf-8")
        except Exception as exc:
            logger.warning("Could not gather live environment data for UI: %s", exc)

    if not target_html.exists():
        sys.stderr.write(f"Error: UI HTML file not found at {target_html}\n")
        return 1

    file_url = target_html.as_uri()

    if args.json:
        sys.stdout.write(json.dumps({"status": "ok", "url": file_url, "file": str(target_html)}) + "\n")
    else:
        sys.stdout.write("=" * 80 + "\n")
        sys.stdout.write("  eSim Automated Tool Manager - Precision Mechanical Watch UI\n")
        sys.stdout.write("=" * 80 + "\n")
        sys.stdout.write(f"Dashboard File: {target_html}\n")
        sys.stdout.write(f"Browser URL:    {file_url}\n")
        sys.stdout.write("-" * 80 + "\n")

    if not getattr(args, "no_browser", False):
        if not args.json:
            sys.stdout.write("Opening interactive mechanical watch dashboard in default browser...\n")
        webbrowser.open(file_url)

    return 0


def cmd_path(args: argparse.Namespace) -> int:
    """Handle 'path' command: inspect, add, remove, export, and backup/restore PATH."""
    action = getattr(args, "path_action", "list") or "list"
    tools_cfg = load_tools(args.config_dir, args.override)

    if action == "list":
        entries = inspect_path(tools_cfg)
        if args.json:
            sys.stdout.write(json.dumps([e.to_dict() for e in entries], indent=2) + "\n")
        else:
            lines = [
                "=" * 80,
                f"{'PATH ENTRY':<45} {'EXISTS':<8} {'CRITICAL':<10} {'TOOLS DETECTED'}",
                "-" * 80,
            ]
            for e in entries:
                ex_str = "YES" if e.exists else "no"
                crit_str = "YES" if e.is_critical else "no"
                tools_str = ", ".join(e.tools_found) if e.tools_found else "-"
                disp_path = e.path if len(e.path) <= 43 else "..." + e.path[-40:]
                lines.append(f"{disp_path:<45} {ex_str:<8} {crit_str:<10} {tools_str}")
            lines.append("=" * 80)
            sys.stdout.write("\n".join(lines) + "\n")
        return 0

    elif action == "add":
        cand = getattr(args, "dir", "")
        prepend = not getattr(args, "append", False)
        dry_run = getattr(args, "dry_run", False)
        ok, msg, resulting = add_path_entry(cand, prepend=prepend, dry_run=dry_run)
        if args.json:
            sys.stdout.write(json.dumps({"success": ok, "message": msg, "path": resulting}, indent=2) + "\n")
        else:
            sys.stdout.write(f"{msg}\n")
        return 0 if ok else 1

    elif action == "remove":
        target = getattr(args, "dir", "")
        dry_run = getattr(args, "dry_run", False)
        ok, msg, resulting = remove_path_entry(target, dry_run=dry_run)
        if args.json:
            sys.stdout.write(json.dumps({"success": ok, "message": msg, "path": resulting}, indent=2) + "\n")
        else:
            sys.stdout.write(f"{msg}\n")
        return 0 if ok else 1

    elif action == "export":
        shell = getattr(args, "shell", "auto")
        entries = get_current_path_entries()
        snippet = generate_export_snippet(entries, shell=shell)
        if args.json:
            sys.stdout.write(json.dumps({"shell": shell, "snippet": snippet}, indent=2) + "\n")
        else:
            sys.stdout.write(f"{snippet}\n")
        return 0

    elif action == "backup":
        ok, msg = backup_path(getattr(args, "backup_file", None))
        if args.json:
            sys.stdout.write(json.dumps({"success": ok, "message": msg}, indent=2) + "\n")
        else:
            sys.stdout.write(f"{msg}\n")
        return 0 if ok else 1

    elif action == "restore":
        dry_run = getattr(args, "dry_run", False)
        ok, msg = restore_path(getattr(args, "backup_file", None), dry_run=dry_run)
        if args.json:
            sys.stdout.write(json.dumps({"success": ok, "message": msg}, indent=2) + "\n")
        else:
            sys.stdout.write(f"{msg}\n")
        return 0 if ok else 1

    return 0


def cmd_config(args: argparse.Namespace) -> int:
    """Handle 'config' command: validate and report user override configuration."""
    tools_cfg = load_tools(args.config_dir, args.override)
    res = validate_override_config(args.override, tools_cfg=tools_cfg)
    if args.json:
        sys.stdout.write(json.dumps(res.to_dict(), indent=2) + "\n")
    else:
        lines = [
            "=" * 80,
            "eSim User Override Configuration Validation (esim-tm.toml)",
            "=" * 80,
            f"Override File: {res.override_file}",
            f"Exists:        {'YES' if res.exists else 'no'}",
            f"Status:        {'VALID' if res.is_valid else 'INVALID'}",
        ]
        if res.tools_checked:
            lines.append(f"Tools Checked: {', '.join(res.tools_checked)}")
        if res.warnings:
            lines.append("-" * 80)
            lines.append("Warnings:")
            for w in res.warnings:
                lines.append(f"  * [WARN] {w}")
        if res.errors:
            lines.append("-" * 80)
            lines.append("Errors:")
            for err in res.errors:
                lines.append(f"  * [ERROR] {err}")
        lines.append("=" * 80)
        sys.stdout.write("\n".join(lines) + "\n")
    return 0 if res.is_valid else 1


def cmd_esim_check(args: argparse.Namespace) -> int:
    """Handle 'esim-check' command: inspect eSim installation, toolchain, and workflow."""
    from esim_tm.esim_int import (
        check_gui_capabilities,
        detect_esim_installation,
        inspect_esim_toolchain,
        run_esim_simulation_workflow,
    )

    custom_path = getattr(args, "esim_path", None)
    inst = detect_esim_installation(custom_path)
    toolchain_rep = inspect_esim_toolchain(inst)
    gui_info = check_gui_capabilities()

    workflow_res = None
    if getattr(args, "run_workflow", True) and inst.is_valid:
        proj_name = getattr(args, "project", "RC") or "RC"
        workflow_res = run_esim_simulation_workflow(inst, project_name=proj_name)

    if args.json:
        payload = {
            "installation": inst.to_dict(),
            "toolchain": toolchain_rep.to_dict(),
            "gui_capabilities": gui_info,
            "simulation_workflow": workflow_res.to_dict() if workflow_res else None,
        }
        sys.stdout.write(json.dumps(payload, indent=2) + "\n")
        return 0 if (inst.is_valid and (not workflow_res or workflow_res.success)) else 1

    lines = [
        "=" * 80,
        "eSim EDA Suite Application Integration & Toolchain Report",
        "=" * 80,
        f"Installed:         {'YES' if inst.is_valid else 'no'}",
        f"Version:           {inst.version}",
        f"Install Root:      {inst.root or '-'}",
        f"Source Directory:  {inst.src_dir or '-'}",
        f"Examples:          {inst.examples_dir or '-'}",
        f"Detection Source:  {inst.detection_source}",
        "-" * 80,
        "Toolchain Resolution (via eSim CosimConfig & ToolchainCheck):",
        f"  Ngspice Binary:  {toolchain_rep.resolved_ngspice or '<none>'}",
        f"  Code-Model Dir:  {toolchain_rep.codemodel_dir or '<none>'}",
    ]

    if toolchain_rep.flow_status:
        lines.append("Flow Readiness:")
        for fl, ok in toolchain_rep.flow_status.items():
            st = "READY" if ok else "BLOCKED"
            lines.append(f"  - {fl:<18}: {st}")

    lines.extend([
        "-" * 80,
        "GUI & Interactive Capability:",
        f"  PyQt6 Available: {'YES' if gui_info['pyqt6_available'] else 'no'}",
        f"  Display Server:  {'YES' if gui_info['display_available'] else 'no (headless)'}",
        f"  GUI Interactive: {'SUPPORTED' if gui_info['gui_supported'] else 'UNAVAILABLE (Headless session)'}",
    ])
    if gui_info.get("reason"):
        lines.append(f"  Limitation Note: {gui_info['reason']}")

    if workflow_res:
        lines.extend([
            "-" * 80,
            f"eSim Simulation Workflow Verification (Project: {workflow_res.project}):",
            f"  Status:          {'PASS (Verified)' if workflow_res.success else 'FAIL'}",
            f"  Workflow Level:  {workflow_res.workflow_level}",
            f"  Raw File Size:   {workflow_res.raw_file_size} bytes",
            f"  plot_data_v:     {workflow_res.plot_data_rows} rows extracted",
            f"  Duration:        {workflow_res.duration_ms:.1f} ms",
        ])
        if workflow_res.sample_values:
            sv = workflow_res.sample_values
            lines.append(f"  Transient Curve: t0=0s (Vin={sv.get('v_in_0',0)}V, Vout={sv.get('v_out_0',0)}V) -> "
                         f"t_mid={sv.get('t_mid',0):.3f}s (Vin={sv.get('v_in_mid',0)}V, Vout={sv.get('v_out_mid',0):.3f}V)")
        if not workflow_res.success and workflow_res.error_message:
            lines.append(f"  Error:           {workflow_res.error_message}")

    lines.append("=" * 80)
    sys.stdout.write("\n".join(lines) + "\n")
    return 0 if (inst.is_valid and (not workflow_res or workflow_res.success)) else 1


EPILOG = """Exit codes:
  0  Success / healthy / action completed
  1  Problem found / degraded or broken health / action refused
  2  Usage error / invalid command-line flags or arguments

Examples:
  # 1. Run full system health diagnosis across all eSim functions:
  python3 -m esim_tm doctor

  # 2. Check health for analog simulation and generate SVG watch-face dial:
  python3 -m esim_tm doctor --functions analog_simulation --gears

  # 3. Check for external EDA tool updates with pre-flight risk evaluation:
  python3 -m esim_tm check-updates

  # 4. Install or pin ngspice with snapshot safety and automated verification:
  python3 -m esim_tm install ngspice --version 38 --yes

  # 5. Launch interactive precision mechanical watch interface:
  python3 -m esim_tm ui
"""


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
        default=argparse.SUPPRESS,
        help="Enable verbose logging output",
    )

    parser = argparse.ArgumentParser(
        prog="esim-tm",
        description="Automated Tool Manager for eSim (FOSSEE Task 5)",
        parents=[common],
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=EPILOG,
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
        help="Show program's version number and exit",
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
    parser_doctor.add_argument(
        "--gears",
        action="store_true",
        help="Render self-contained static HTML watch-face diagnostic dial",
    )
    parser_doctor.add_argument(
        "--out",
        type=str,
        default=None,
        help="Output file path for watch-face HTML (default: reports/esim-tm-gears.html)",
    )

    # check-updates subcommand
    parser_updates = subparsers.add_parser(
        "check-updates",
        parents=[common],
        help="Check for external tool updates with pre-flight compatibility evaluation",
    )
    parser_updates.add_argument(
        "--force",
        action="store_true",
        help="Bypass throttling and previously-failed update blocks",
    )

    # install subcommand
    parser_install = subparsers.add_parser(
        "install",
        parents=[common],
        help="Install or pin an external EDA tool with snapshot and verification safety",
    )
    parser_install.add_argument("tool", help="Name of tool to install")
    parser_install.add_argument("--version", type=str, default=None, help="Target package version")
    parser_install.add_argument("--dry-run", action="store_true", help="Print planned commands without modifying system")
    parser_install.add_argument("--yes", "-y", action="store_true", help="Confirm execution without interactive prompt")
    parser_install.add_argument("--force", action="store_true", help="Bypass previously-failed fingerprint check")
    parser_install.add_argument(
        "--simulate-failure",
        action="store_true",
        help="For demo and testing only: simulate verification failure to trigger automatic rollback",
    )

    # update subcommand
    parser_update = subparsers.add_parser(
        "update",
        parents=[common],
        help="Update tool to candidate version or update all tools with available upgrades",
    )
    parser_update.add_argument("tool", nargs="?", default=None, help="Tool to update (omit if using --all)")
    parser_update.add_argument("--all", action="store_true", help="Update all tools with candidate versions")
    parser_update.add_argument("--dry-run", action="store_true", help="Print planned commands without modifying system")
    parser_update.add_argument("--yes", "-y", action="store_true", help="Confirm execution without interactive prompt")
    parser_update.add_argument("--force", action="store_true", help="Bypass previously-failed fingerprint check")
    parser_update.add_argument(
        "--simulate-failure",
        action="store_true",
        help="For demo and testing only: simulate verification failure to trigger automatic rollback",
    )

    # history subcommand
    parser_history = subparsers.add_parser(
        "history",
        parents=[common],
        help="List historical environments and operational audit actions",
    )
    parser_history.add_argument("--limit", type=int, default=None, help="Maximum number of historical records to show")
    parser_history.add_argument(
        "--clear-failures",
        action="store_true",
        help="Delete failed-fingerprint records from local database",
    )
    parser_history.add_argument(
        "--yes",
        "-y",
        action="store_true",
        help="Confirm clearing failures without interactive prompt",
    )

    # rollback subcommand
    parser_rollback = subparsers.add_parser(
        "rollback",
        parents=[common],
        help="Rollback system to designated environment or most recent known good state",
    )
    parser_rollback.add_argument(
        "--to",
        dest="to_env",
        default=None,
        help="Designated environment ID or short hash to restore (default: last known good)",
    )
    parser_rollback.add_argument("--dry-run", action="store_true", help="Print planned commands without modifying system")
    parser_rollback.add_argument("--yes", "-y", action="store_true", help="Confirm execution without interactive prompt")

    # ui subcommand
    parser_ui = subparsers.add_parser(
        "ui",
        parents=[common],
        help="Launch interactive precision mechanical watch dashboard in web browser",
    )
    parser_ui.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not automatically launch web browser",
    )
    parser_ui.add_argument(
        "--out",
        type=str,
        default=None,
        help="Path to the watch UI HTML file (default: docs/index.html)",
    )
    parser_ui.add_argument(
        "--no-live",
        action="store_true",
        help="Skip live environment detection and use offline presets only",
    )

    # path subcommand
    parser_path = subparsers.add_parser(
        "path",
        parents=[common],
        help="Inspect, add, remove, export, and safely restore user-level PATH entries",
    )
    path_subs = parser_path.add_subparsers(dest="path_action")
    path_subs.add_parser("list", parents=[common], help="List all directories currently in PATH and detected EDA tools")

    p_add = path_subs.add_parser("add", parents=[common], help="Safely add directory to PATH without duplicates")
    p_add.add_argument("dir", help="Directory path to add to PATH")
    p_add.add_argument("--append", action="store_true", help="Append to end of PATH (default: prepend)")
    p_add.add_argument("--dry-run", action="store_true", help="Simulate addition without modifying session PATH")

    p_rem = path_subs.add_parser("remove", parents=[common], help="Safely remove directory from PATH")
    p_rem.add_argument("dir", help="Directory path to remove from PATH")
    p_rem.add_argument("--dry-run", action="store_true", help="Simulate removal without modifying session PATH")

    p_exp = path_subs.add_parser("export", parents=[common], help="Generate shell export snippet for current PATH")
    p_exp.add_argument("--shell", choices=["auto", "sh", "ps1", "cmd"], default="auto", help="Target shell syntax")

    path_subs.add_parser("backup", parents=[common], help="Save a backup snapshot of current PATH")

    p_res = path_subs.add_parser("restore", parents=[common], help="Restore PATH from last backup snapshot")
    p_res.add_argument("--dry-run", action="store_true", help="Simulate restore without modifying session PATH")

    # config subcommand
    parser_config = subparsers.add_parser(
        "config",
        parents=[common],
        help="Validate and inspect user override configuration (esim-tm.toml)",
    )
    config_subs = parser_config.add_subparsers(dest="config_action")
    config_subs.add_parser("validate", parents=[common], help="Validate esim-tm.toml configuration and file paths")

    # esim-check subcommand
    parser_esim_check = subparsers.add_parser(
        "esim-check",
        parents=[common],
        help="Inspect eSim installation, toolchain configuration, and application workflow",
    )
    parser_esim_check.add_argument(
        "--esim-path",
        type=str,
        default=None,
        help="Custom path to eSim installation root (defaults to auto-detection)",
    )
    parser_esim_check.add_argument(
        "--project",
        type=str,
        default="RC",
        help="eSim example project name to run (default: RC)",
    )
    parser_esim_check.add_argument(
        "--no-workflow",
        dest="run_workflow",
        action="store_false",
        help="Skip running the simulation workflow",
    )

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Main CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)

    root_logger = logging.getLogger()
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(
        logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    )
    old_level = root_logger.level
    root_logger.setLevel(logging.DEBUG if getattr(args, "verbose", False) else logging.WARNING)
    root_logger.addHandler(handler)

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
        if args.command == "check-updates":
            return cmd_check_updates(args)
        if args.command == "install":
            return cmd_install(args)
        if args.command == "update":
            return cmd_update(args)
        if args.command == "history":
            return cmd_history(args)
        if args.command == "rollback":
            return cmd_rollback(args)
        if args.command == "ui":
            return cmd_ui(args)
        if args.command == "path":
            return cmd_path(args)
        if args.command == "config":
            return cmd_config(args)
        if args.command == "esim-check":
            return cmd_esim_check(args)
        parser.print_help()
        return 1
    except Exception as exc:
        if getattr(args, "verbose", False):
            import traceback
            traceback.print_exc(file=sys.stderr)
            logger.exception("Command '%s' failed: %s", getattr(args, "command", "unknown"), exc)
        sys.stderr.write(f"Error: {exc}\n")
        return 1
    finally:
        try:
            handler.flush()
        except Exception:
            pass
        root_logger.removeHandler(handler)
        handler.close()
        root_logger.setLevel(old_level)
        logging.shutdown()


if __name__ == "__main__":
    sys.exit(main())
