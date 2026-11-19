"""Command-line interface for esim-tm."""

import argparse
import json
import logging
import sys
from typing import Optional, Sequence

from esim_tm.config import load_settings, load_tools, load_user_override
from esim_tm.discovery import DiscoveryResult, discover_all_tools
from esim_tm.fingerprint import generate_fingerprint
from esim_tm.manifest import build_manifest

logger = logging.getLogger("esim_tm")


def format_discover_table(results: dict[str, DiscoveryResult]) -> str:
    """Format discovery results as a text table.

    Args:
        results: Dictionary of discovered tools.

    Returns:
        Formatted table string.
    """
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
    """Format fingerprint result as human-readable text.

    Args:
        manifest: Manifest dictionary.
        readable_id: Human readable ID.
        short_id: Short 8-character ID.
        full_hash: Full SHA-256 hash.

    Returns:
        Formatted text string.
    """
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


def cmd_discover(args: argparse.Namespace) -> int:
    """Handle 'discover' command.

    Args:
        args: Parsed command-line arguments.

    Returns:
        Exit code (0 for success).
    """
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
    """Handle 'fingerprint' command.

    Args:
        args: Parsed command-line arguments.

    Returns:
        Exit code (0 for success).
    """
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


def build_parser() -> argparse.ArgumentParser:
    """Construct command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="esim-tm",
        description="Automated Tool Manager for eSim (FOSSEE Task 5)",
    )
    parser.add_argument(
        "--config-dir",
        type=str,
        default=None,
        help="Path to configuration directory (defaults to ./config)",
    )
    parser.add_argument(
        "--override",
        type=str,
        default=None,
        help="Path to user override TOML file (defaults to ./esim-tm.toml)",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Enable verbose logging output",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    # discover subcommand
    parser_discover = subparsers.add_parser(
        "discover",
        help="Inspect system for eSim external tools and print status",
    )
    parser_discover.add_argument(
        "--json",
        action="store_true",
        help="Output discovery results in JSON format",
    )

    # fingerprint subcommand
    parser_fingerprint = subparsers.add_parser(
        "fingerprint",
        help="Build environment manifest and calculate canonical SHA-256 fingerprint",
    )
    parser_fingerprint.add_argument(
        "--json",
        action="store_true",
        help="Output manifest and fingerprint in JSON format",
    )

    return parser
def main(argv: Optional[Sequence[str]] = None) -> int:
    """Main CLI entrypoint.

    Args:
        argv: Optional argument list (defaults to sys.argv[1:]).

    Returns:
        Process exit code.
    """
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
        parser.print_help()
        return 1
    except Exception as exc:
        logger.error("Command '%s' failed: %s", args.command, exc)
        sys.stderr.write(f"Error: {exc}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
