"""Tests for Part 1 (small fixes, CLI, history, error handling) and Part 2 (watch-face HTML)."""

import html
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
from typing import Any, Optional

import pytest

from esim_tm import __version__
from esim_tm.adapters.base import CommandResult, PackageAdapter
from esim_tm.cli import main
from esim_tm.config import load_gears_order, load_settings
from esim_tm.db import get_default_db_path, list_actions
from esim_tm.discovery import DiscoveryResult
from esim_tm.fingerprint import FingerprintResult
from esim_tm.gears import (
    COLOR_BRASS,
    COLOR_BRASS_LIGHT,
    COLOR_INK,
    COLOR_JEWEL_AMBER,
    COLOR_JEWEL_GREEN,
    COLOR_JEWEL_GREY,
    COLOR_JEWEL_RUBY,
    COLOR_PARCHMENT,
    generate_gear_svg_path,
    render_gears_html,
    sanitize_privacy,
)
from esim_tm.health import FunctionHealth, SystemHealthResult
from esim_tm.matching import MatchResult
from esim_tm.risk import ToolRisk
from esim_tm.smoke.base import LevelResult, ToolSmokeResult
from esim_tm.transaction import TransactionManager


class MockAdapter(PackageAdapter):
    """Controllable adapter for transaction testing."""

    def __init__(self, installed_version: Optional[str] = "36") -> None:
        self.curr_version = installed_version
        self.downloaded_path: Optional[str] = None
        self.install_calls: list[tuple[str, Optional[str]]] = []
        self.remove_calls: list[str] = []
        self.install_from_file_calls: list[str] = []
        self.can_restore_from_repo: bool = True
        self.can_restore_from_file: bool = True

    @property
    def name(self) -> str:
        return "apt"

    def is_available(self) -> bool:
        return True

    def installed_version(self, pkg: str) -> Optional[str]:
        return self.curr_version

    def candidate_version(self, pkg: str) -> Optional[str]:
        return "42"

    def available_versions(self, pkg: str) -> list[str]:
        return ["36", "42"] if self.can_restore_from_repo else ["42"]

    def install(
        self, pkg: str, version: Optional[str] = None, dry_run: bool = False
    ) -> CommandResult:
        self.install_calls.append((pkg, version))
        if not dry_run:
            self.curr_version = version or "42"
        return CommandResult(True, 0, "installed", ["apt-get", "install", "-y", f"{pkg}={version}"])

    def remove(self, pkg: str, dry_run: bool = False) -> CommandResult:
        self.remove_calls.append(pkg)
        if not dry_run:
            self.curr_version = None
        return CommandResult(True, 0, "removed", ["apt-get", "remove", "-y", pkg])

    def hold(self, pkg: str, dry_run: bool = False) -> CommandResult:
        return CommandResult(True, 0, "held", ["apt-mark", "hold", pkg])

    def download(
        self, pkg: str, version: Optional[str] = None, dest_dir: Path | str = "."
    ) -> Optional[str]:
        if self.curr_version:
            target_f = Path(dest_dir) / f"{pkg}_{version or self.curr_version}.deb"
            target_f.write_text("fake deb contents", encoding="utf-8")
            self.downloaded_path = str(target_f)
            return self.downloaded_path
        return None

    def install_from_file(self, path: Path | str, dry_run: bool = False) -> CommandResult:
        self.install_from_file_calls.append(str(path))
        self.curr_version = "36"
        return CommandResult(True, 0, "installed from file", ["dpkg", "-i", str(path)])

    def build_command(
        self, action: str, pkg: str, version: Optional[str] = None, **kwargs: Any
    ) -> list[str]:
        if action == "install":
            return ["apt-get", "install", "-y", f"{pkg}={version}" if version else pkg]
        elif action == "remove":
            return ["apt-get", "remove", "-y", pkg]
        elif action == "hold":
            return ["apt-mark", "hold", pkg]
        return ["apt-get", action, pkg]


# ==============================================================================
# Part 1: History install action, version, help, friendly errors, example config
# ==============================================================================

def test_history_records_install_action(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Successful installs must record an 'install' action with outcome 'SUCCESS'."""
    from esim_tm import transaction

    db_file = tmp_path / "hist.db"
    reg_file = tmp_path / "compat.json"
    reg_file.write_text("[]", encoding="utf-8")

    adapter = MockAdapter(installed_version="36")

    def dynamic_discover(*args, **kwargs):
        v = adapter.curr_version or "not-installed"
        stat = "FOUND" if adapter.curr_version else "NOT_INSTALLED"
        path = "/usr/bin/ngspice" if adapter.curr_version else None
        return {
            "ngspice": DiscoveryResult("ngspice", stat, path, v, v, "which", []),
            "python": DiscoveryResult("python", "FOUND", "/usr/bin/python3", "3.10", "3.10", "which", []),
        }

    monkeypatch.setattr(transaction, "discover_all_tools", dynamic_discover)
    monkeypatch.setattr(
        transaction,
        "run_all_smoke_tests",
        lambda *args, **kwargs: {
            "ngspice": ToolSmokeResult("ngspice", [LevelResult("L1", "PASS", "ok")], "HEALTHY"),
            "python": ToolSmokeResult("python", [LevelResult("L1", "PASS", "ok")], "HEALTHY"),
        },
    )
    monkeypatch.setattr(transaction, "select_adapter", lambda: adapter)

    mgr = TransactionManager(db_path=db_file, registry_path=reg_file)
    res = mgr.install_or_update(
        tool="ngspice",
        target_version="38",
        action_name="install",
        selected_functions=["analog_simulation"],
        yes=True,
    )
    assert res.success

    actions = list_actions(db_path=db_file)
    action_types = [a["action"] for a in actions]
    assert "install" in action_types
    install_action = next(a for a in actions if a["action"] == "install")
    assert install_action["outcome"] == "SUCCESS"
    assert install_action["tool"] == "ngspice"


def test_cli_version_flag(capsys):
    """--version should display esim-tm version and exit 0."""
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    captured = capsys.readouterr()
    assert f"esim-tm {__version__}" in captured.out or f"esim-tm {__version__}" in captured.err


def test_cli_help_epilog_and_exit_codes(capsys):
    """--help should document exit codes (0, 1, 2) and contain 4 usage examples."""
    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
    captured = capsys.readouterr()
    help_text = captured.out
    assert "Exit codes:" in help_text
    assert "0  Success" in help_text
    assert "1  Problem found" in help_text
    assert "2  Usage error" in help_text
    assert "Examples:" in help_text
    assert "doctor" in help_text
    assert "--gears" in help_text
    assert "check-updates" in help_text
    assert "install ngspice" in help_text


def test_friendly_error_no_traceback_on_expected_failure(capsys):
    """Expected errors print one clear 'Error: ...' line and exit 1 without traceback."""
    rc = main(["doctor", "--config-dir", "nonexistent/config/directory"])
    assert rc == 1
    captured = capsys.readouterr()
    assert "Error:" in captured.err
    assert "Traceback" not in captured.err

    # With -v, traceback should be printed
    rc_verbose = main(["-v", "doctor", "--config-dir", "nonexistent/config/directory"])
    assert rc_verbose == 1
    captured_v = capsys.readouterr()
    assert "Error:" in captured_v.err
    assert "Traceback" in captured_v.err


def test_example_config_file_exists():
    """esim-tm.toml.example exists and contains user override paths, selected_functions, and interval."""
    example_path = Path("esim-tm.toml.example")
    assert example_path.exists()
    content = example_path.read_text(encoding="utf-8")
    assert "selected_functions" in content
    assert "update_check_interval_hours" in content
    assert "ngspice" in content


# ==============================================================================
# Part 2: Watch-face HTML Dial (doctor --gears)
# ==============================================================================

def test_gear_svg_path_generator():
    """Pure Python gear tooth generator produces valid SVG path with pitch angles."""
    path_d = generate_gear_svg_path(cx=100.0, cy=100.0, radius=50.0, teeth=12, tooth_depth=10.0)
    assert path_d.startswith("M ")
    assert path_d.endswith("Z")
    assert "L " in path_d
    assert path_d.count("L") >= 12 * 4


def test_render_gears_html_self_contained_and_theme():
    """render_gears_html produces self-contained HTML with the watchmaker's bench theme."""
    manifest = {
        "schema_version": "1.0",
        "os": "linux",
        "os_version": "22.04",
        "arch": "x86_64",
        "python": "3.10.12",
        "esim": "2.4",
        "tools": {
            "ngspice": "38",
            "kicad": "7.0.10",
            "ghdl": "2.0.0",
            "verilator": "4.228",
            "python": "3.10.12",
        },
    }
    fp = FingerprintResult(
        full_hash="112233445566778899aabbccddeeff00112233445566778899aabbccddeeff00",
        short_id="112233445566",
        readable_id="linux-x86_64-esim2.4-py3.10.12-ngspice38",
        canonical_json="{}",
    )
    smoke_results = {
        "ngspice": ToolSmokeResult(
            tool="ngspice",
            overall="HEALTHY",
            levels=[
                LevelResult("L1", "FOUND", "present", duration_ms=2.0),
                LevelResult("L2", "PASS", "ok", duration_ms=10.0),
                LevelResult("L3", "PASS", "simulation ok", duration_ms=25.0),
                LevelResult("L4", "SKIPPED", "not implemented", duration_ms=0.0),
            ],
        ),
        "kicad": ToolSmokeResult(
            tool="kicad",
            overall="UNHEALTHY",
            levels=[
                LevelResult("L1", "FOUND", "present", duration_ms=2.0),
                LevelResult("L2", "PASS", "ok", duration_ms=10.0),
                LevelResult("L3", "FAIL", "segmentation fault", duration_ms=25.0),
                LevelResult("L4", "SKIPPED", "not implemented", duration_ms=0.0),
            ],
        ),
        "ghdl": ToolSmokeResult(
            tool="ghdl",
            overall="HEALTHY",
            levels=[
                LevelResult("L1", "FOUND", "present", duration_ms=1.0),
                LevelResult("L2", "PASS", "ok", duration_ms=5.0),
                LevelResult("L3", "PASS", "ok", duration_ms=10.0),
                LevelResult("L4", "SKIPPED", "not implemented", duration_ms=0.0),
            ],
        ),
        "verilator": ToolSmokeResult(
            tool="verilator",
            overall="NOT_TESTED",
            levels=[
                LevelResult("L1", "FOUND", "present", duration_ms=1.0),
                LevelResult("L2", "SKIPPED", "irrelevant", duration_ms=0.0),
                LevelResult("L3", "SKIPPED", "irrelevant", duration_ms=0.0),
                LevelResult("L4", "SKIPPED", "not implemented", duration_ms=0.0),
            ],
        ),
        "python": ToolSmokeResult(
            tool="python",
            overall="HEALTHY",
            levels=[
                LevelResult("L1", "FOUND", "present", duration_ms=1.0),
                LevelResult("L2", "PASS", "ok", duration_ms=5.0),
                LevelResult("L3", "PASS", "ok", duration_ms=10.0),
                LevelResult("L4", "SKIPPED", "not implemented", duration_ms=0.0),
            ],
        ),
    }
    health_result = SystemHealthResult(
        functions={
            "analog_simulation": FunctionHealth(function="analog_simulation", status="WORKING", mandatory_tools=["ngspice", "python"], failing_tools=[]),
            "pcb_design": FunctionHealth(function="pcb_design", status="BROKEN", mandatory_tools=["kicad"], failing_tools=[]),
        },
        verifiable=False,
        summary_status="BROKEN",
    )
    risks = [
        ToolRisk(tool="ngspice", risk=0.0, level="LOW", contributing_functions={}, blocked=False, affected_functions=[]),
        ToolRisk(tool="kicad", risk=1.0, level="HIGH", contributing_functions={"pcb_design": 0.9}, blocked=False, affected_functions=["pcb_design"]),
    ]
    functions_cfg = {
        "analog_simulation": {"ngspice": 0.5, "python": 0.3},
        "pcb_design": {"kicad": 0.9},
    }

    html_out = render_gears_html(
        manifest=manifest,
        fingerprint_result=fp,
        match_result=None,
        smoke_results=smoke_results,
        health_result=health_result,
        risks=risks,
        selected_functions=["analog_simulation", "pcb_design"],
        functions_cfg=functions_cfg,
    )

    # 1. Self-contained verification: no script tags, no external stylesheet/fonts/images
    assert "<script" not in html_out
    assert "<link" not in html_out
    assert "<img" not in html_out
    assert "url(http" not in html_out
    assert "<style>" in html_out

    # 2. Watchmaker's bench colors
    assert COLOR_PARCHMENT in html_out
    assert COLOR_INK in html_out
    assert COLOR_BRASS in html_out
    assert COLOR_BRASS_LIGHT in html_out

    # 3. Watch jewels
    assert COLOR_JEWEL_GREEN in html_out   # ngspice PASS
    assert COLOR_JEWEL_RUBY in html_out    # kicad JAMMED / FAIL
    assert COLOR_JEWEL_GREY in html_out    # verilator NOT TESTED

    # 4. Text labels under gears
    assert "HEALTHY (PASS)" in html_out
    assert "JAMMED (FAIL)" in html_out
    assert "NOT TESTED" in html_out

    # 5. Hatch lines for jammed gear
    assert 'id="jammed-hatch"' in html_out
    assert "url(#jammed-hatch)" in html_out

    # 6. Neighbouring gears get (may be affected)
    assert "(may be affected)" in html_out

    # 7. Function plaques
    assert "analog_simulation" in html_out
    assert "WORKING" in html_out
    assert "pcb_design" in html_out
    assert "BROKEN" in html_out

    # 8. Center & footer
    assert fp.short_id in html_out
    assert fp.readable_id in html_out
    assert "L4: not verified" in html_out
    assert "Exact fingerprint match is historical evidence only. Local health checks are still required." in html_out

    # 9. Reduced motion CSS
    assert "prefers-reduced-motion: no-preference" in html_out
    assert "gear-rotating" in html_out
    assert "gear-static" in html_out


def test_doctor_gears_cli_writes_file(tmp_path: Path):
    """doctor --gears --out <path> writes the watch-face HTML file."""
    out_html = tmp_path / "reports" / "custom-dial.html"
    rc = main(["doctor", "--functions", "analog_simulation", "--gears", "--out", str(out_html)])
    assert out_html.exists()
    content = out_html.read_text(encoding="utf-8")
    assert "<svg" in content
    assert "eSim" in content
    assert "analog_simulation" in content


def test_gears_privacy_no_filesystem_paths():
    """Privacy check: render_gears_html strips absolute filesystem paths, hostnames, usernames."""
    dirty_text = "Segmentation fault at /home/user1/esim/src/main.c or C:\\eSim\\bin\\kicad.exe"
    cleaned = sanitize_privacy(dirty_text)
    assert "/home" not in cleaned
    assert "C:\\" not in cleaned
    assert "[path]" in cleaned


def test_gears_html_is_deterministic():
    """Rendering twice with identical inputs yields identical HTML strings."""
    manifest = {
        "schema_version": "1.0",
        "os": "linux",
        "os_version": "22.04",
        "arch": "x86_64",
        "python": "3.10.12",
        "esim": "2.4",
        "tools": {"ngspice": "38", "python": "3.10.12"},
    }
    fp = FingerprintResult("abc", "abc", "readable-id", "{}")
    health_result = SystemHealthResult({}, True, "WORKING")
    f_cfg = {"analog_simulation": {"ngspice": 0.5, "python": 0.3}}

    html1 = render_gears_html(
        manifest=manifest,
        fingerprint_result=fp,
        match_result=None,
        smoke_results={},
        health_result=health_result,
        risks=[],
        selected_functions=["analog_simulation"],
        functions_cfg=f_cfg,
    )
    html2 = render_gears_html(
        manifest=manifest,
        fingerprint_result=fp,
        match_result=None,
        smoke_results={},
        health_result=health_result,
        risks=[],
        selected_functions=["analog_simulation"],
        functions_cfg=f_cfg,
    )
    assert html1 == html2


def test_gears_bottom_caption_and_id_inside_dial_with_margins():
    """Verify bottom caption and readable-id are inside the dial with margin and proper font sizes."""
    manifest = {
        "schema_version": "1.0",
        "os": "linux",
        "os_version": "22.04",
        "arch": "x86_64",
        "python": "3.10.12",
        "esim": "2.4",
        "tools": {"ngspice": "38", "python": "3.10.12"},
    }
    fp = FingerprintResult("abc", "abc", "linux-x86_64-esim2.4-py3.10.12-ngspice38", "{}")
    health_result = SystemHealthResult({}, True, "WORKING")
    f_cfg = {"analog_simulation": {"ngspice": 0.5, "python": 0.3}}

    html_out = render_gears_html(
        manifest=manifest,
        fingerprint_result=fp,
        match_result=None,
        smoke_results={},
        health_result=health_result,
        risks=[],
        selected_functions=["analog_simulation"],
        functions_cfg=f_cfg,
    )

    # Dial inner circle is centered at (500, 500) with r=464 -> bottom edge is y=964
    # The notice and readable_id must be strictly inside (y < 940)
    notice_match = re.search(r'<text class="dial-notice"[^>]*y="(\d+)"[^>]*font-size="([^"]+)"', html_out)
    id_match = re.search(r'<text class="dial-readable-id"[^>]*y="(\d+)"[^>]*font-size="([^"]+)"', html_out)

    assert notice_match is not None, "dial-notice text element not found"
    assert id_match is not None, "dial-readable-id text element not found"

    notice_y = float(notice_match.group(1))
    notice_font = float(notice_match.group(2))
    id_y = float(id_match.group(1))
    id_font = float(id_match.group(2))

    # Both must be well inside dial ring (margin >= 30px to inner boundary y=964)
    assert notice_y < 930
    assert id_y < 940
    assert 964 - id_y >= 30  # at least 30px margin from bottom dial edge

    # Shrunk font sizes (<= 8px)
    assert notice_font <= 8.0
    assert id_font <= 8.0

    # Responsive CSS media rules exist for 360px, 700px, and 960px widths
    assert "max-width: 960px" in html_out
    assert "max-width: 700px" in html_out
    assert "max-width: 360px" in html_out


def test_gears_seeded_registry_gives_exact(tmp_path: Path):
    """A seeded registry entry matching the current environment gives EXACT in doctor --gears HTML."""
    import json
    from esim_tm.config import load_settings, load_tools, load_user_override
    from esim_tm.discovery import discover_all_tools
    from esim_tm.fingerprint import generate_fingerprint
    from esim_tm.manifest import build_manifest

    # 1. Discover current tools and build exact current manifest and fingerprint
    tools_cfg = load_tools()
    settings = load_settings()
    overrides = load_user_override()
    curr_disc = discover_all_tools(tools_cfg, settings, overrides)
    curr_manifest = build_manifest(curr_disc)
    fp = generate_fingerprint(curr_manifest)

    # 2. Seed registry file with an exact verified entry
    reg_file = tmp_path / "seeded_compat.json"
    seed_entry = {
        "fingerprint": fp.full_hash,
        "short_id": fp.short_id,
        "readable_id": fp.readable_id,
        "manifest": curr_manifest,
        "verified_by": "maintainer",
        "verified_at": "2026-01-01T00:00:00Z",
        "source": "seed",
        "test_summary": {"status": "verified"},
    }
    reg_file.write_text(json.dumps([seed_entry], indent=2), encoding="utf-8")

    out_html = tmp_path / "reports" / "seeded_gears.html"

    # 3. Run doctor --gears with this registry
    rc = main([
        "doctor",
        "--registry", str(reg_file),
        "--gears",
        "--out", str(out_html),
    ])
    assert out_html.exists()
    content = out_html.read_text(encoding="utf-8")

    # 4. Verify center hub displays Match: EXACT
    assert "Match: EXACT" in content


def test_gears_center_shows_all_match_statuses():
    """Verify centre hub faithfully displays EXACT, CLOSE, UNKNOWN and ignored differences text."""
    manifest = {"schema_version": "1.0", "tools": {}}
    fp = FingerprintResult("abc", "abc123456789", "readable", "{}")
    health = SystemHealthResult({}, True, "WORKING")

    # 1. EXACT
    res_exact = MatchResult(status="EXACT", distance=0.0, entry={}, diff=[])
    html_exact = render_gears_html(
        manifest=manifest, fingerprint_result=fp, match_result=res_exact,
        smoke_results={}, health_result=health, risks=[],
        selected_functions=["analog_simulation"], functions_cfg={},
    )
    assert "Match: EXACT" in html_exact

    # 2. EXACT for selected functions (ignored differences only)
    ignored_status = "EXACT for selected functions (ignored differences only)"
    res_ignored = MatchResult(status=ignored_status, distance=0.0, entry={}, diff=[])
    html_ignored = render_gears_html(
        manifest=manifest, fingerprint_result=fp, match_result=res_ignored,
        smoke_results={}, health_result=health, risks=[],
        selected_functions=["analog_simulation"], functions_cfg={},
    )
    assert f"Match: {html.escape(ignored_status)}" in html_ignored

    # 3. CLOSE
    res_close = MatchResult(status="CLOSE", distance=0.2, entry={}, diff=[])
    html_close = render_gears_html(
        manifest=manifest, fingerprint_result=fp, match_result=res_close,
        smoke_results={}, health_result=health, risks=[],
        selected_functions=["analog_simulation"], functions_cfg={},
    )
    assert "Match: CLOSE" in html_close

    # 4. UNKNOWN
    res_unknown = MatchResult(status="UNKNOWN", distance=0.8, entry=None, diff=[])
    html_unknown = render_gears_html(
        manifest=manifest, fingerprint_result=fp, match_result=res_unknown,
        smoke_results={}, health_result=health, risks=[],
        selected_functions=["analog_simulation"], functions_cfg={},
    )
    assert "Match: UNKNOWN" in html_unknown


def test_gears_may_be_affected_only_when_relevance_positive():
    """'(may be affected)' appears only on tools with relevance > 0 adjacent to a jammed gear."""
    manifest = {
        "schema_version": "1.0",
        "tools": {
            "ngspice": "38",
            "kicad": "7.0.10",
            "ghdl": "2.0.0",
            "verilator": "4.228",
            "python": "3.10.12",
        },
    }
    fp = FingerprintResult("abc", "abc", "readable", "{}")
    health = SystemHealthResult({}, True, "WORKING")

    smoke_results = {
        "ngspice": ToolSmokeResult("ngspice", [], "HEALTHY"),
        "kicad": ToolSmokeResult("kicad", [], "UNHEALTHY"),  # JAMMED!
        "ghdl": ToolSmokeResult("ghdl", [], "HEALTHY"),
        "verilator": ToolSmokeResult("verilator", [], "HEALTHY"),
        "python": ToolSmokeResult("python", [], "HEALTHY"),
    }

    # Case 1: ngspice has relevance > 0, ghdl has relevance == 0
    # gears_order = ["ngspice", "kicad", "ghdl", "verilator", "python"]
    # kicad is index 1; neighbours are ngspice (index 0) and ghdl (index 2).
    functions_cfg_single = {
        "analog_simulation": {"ngspice": 0.5, "python": 0.3},
    }
    html_case1 = render_gears_html(
        manifest=manifest,
        fingerprint_result=fp,
        match_result=None,
        smoke_results=smoke_results,
        health_result=health,
        risks=[],
        selected_functions=["analog_simulation"],
        functions_cfg=functions_cfg_single,
    )

    # ngspice (relevance 0.5 > 0) gets (may be affected)
    # ghdl (relevance 0.0) does NOT get (may be affected)
    assert html_case1.count("(may be affected)") == 1
    ngspice_pos = html_case1.find(">ngspice<")
    kicad_pos = html_case1.find(">kicad<")
    affected_pos = html_case1.find("(may be affected)")
    assert ngspice_pos < affected_pos < kicad_pos, "Expected (may be affected) under ngspice"

    # Case 2: Neither neighbour is relevant (relevance == 0 for both ngspice and ghdl)
    functions_cfg_zero = {
        "digital_simulation": {"python": 0.3},  # neither ngspice nor ghdl has weight
    }
    html_case2 = render_gears_html(
        manifest=manifest,
        fingerprint_result=fp,
        match_result=None,
        smoke_results=smoke_results,
        health_result=health,
        risks=[],
        selected_functions=["digital_simulation"],
        functions_cfg=functions_cfg_zero,
    )
    # Since neither neighbour has relevance > 0, '(may be affected)' must NOT appear at all!
    assert "(may be affected)" not in html_case2

    # Case 3: Both neighbours are relevant (relevance > 0 for both ngspice and ghdl)
    functions_cfg_both = {
        "analog_simulation": {"ngspice": 0.5, "ghdl": 0.4},
    }
    html_case3 = render_gears_html(
        manifest=manifest,
        fingerprint_result=fp,
        match_result=None,
        smoke_results=smoke_results,
        health_result=health,
        risks=[],
        selected_functions=["analog_simulation"],
        functions_cfg=functions_cfg_both,
    )
    assert html_case3.count("(may be affected)") == 2

