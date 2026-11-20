"""Watch-face HTML visualization engine for esim-tm doctor --gears.

Theme: Watchmaker's bench (ivory parchment dial, thin engraved ink lines, brushed brass).
Jewels: Patina green (pass), Amber (drift/degraded), Ruby (fail/jammed), Steel grey (skipped).
"""

from datetime import datetime, timezone
import html
import math
from pathlib import Path
import re
from typing import Any, Optional, Sequence

from esim_tm.config import load_gears_order
from esim_tm.fingerprint import FingerprintResult
from esim_tm.functions import relevance
from esim_tm.health import SystemHealthResult
from esim_tm.matching import MatchResult
from esim_tm.risk import ToolRisk
from esim_tm.smoke.base import ToolSmokeResult

# Watchmaker's bench color palette
COLOR_PARCHMENT = "#F3EAD7"
COLOR_INK = "#5B4A33"
COLOR_BRASS = "#B08D57"
COLOR_BRASS_LIGHT = "#D4B483"
COLOR_JEWEL_GREEN = "#5E8C6A"   # pass / healthy
COLOR_JEWEL_AMBER = "#C98A2B"   # minor drift / degraded / NOT_YET_VERIFIED
COLOR_JEWEL_RUBY = "#A3262A"    # fail / blocked / jammed
COLOR_JEWEL_GREY = "#8A8F94"    # skipped / not installed / not tested


def sanitize_privacy(text: str) -> str:
    """Strip any absolute filesystem paths, usernames, or hostnames."""
    if not text:
        return ""
    # Strip Unix paths
    cleaned = re.sub(r"/(?:home|usr|etc|var|tmp|opt|bin)[^\s\"'<>]*", "[path]", text)
    # Strip Windows paths
    cleaned = re.sub(r"[a-zA-Z]:\\[^\s\"'<>]*", "[path]", cleaned)
    return cleaned


def generate_gear_svg_path(
    cx: float, cy: float, radius: float, teeth: int, tooth_depth: float
) -> str:
    """Generate an SVG path for an engraved mechanical watch gear.

    Pure Python trigonometric calculation producing teeth with pitch angle.

    Args:
        cx: Center X coordinate.
        cy: Center Y coordinate.
        radius: Pitch radius of gear.
        teeth: Number of gear teeth.
        tooth_depth: Radial depth of each tooth.

    Returns:
        SVG path definition string (d attribute).
    """
    if teeth < 4:
        teeth = 4

    r_root = max(10.0, radius - (tooth_depth / 2.0))
    r_tip = radius + (tooth_depth / 2.0)
    d_theta = (2.0 * math.pi) / teeth

    points: list[tuple[float, float]] = []

    for i in range(teeth):
        t0 = i * d_theta
        t1 = t0 + 0.22 * d_theta
        t2 = t0 + 0.48 * d_theta
        t3 = t0 + 0.70 * d_theta
        t4 = (i + 1) * d_theta

        # 1. Root bottom
        points.append((cx + r_root * math.cos(t0), cy + r_root * math.sin(t0)))
        # 2. Flank rise to tip
        points.append((cx + r_tip * math.cos(t1), cy + r_tip * math.sin(t1)))
        # 3. Tip crest
        points.append((cx + r_tip * math.cos(t2), cy + r_tip * math.sin(t2)))
        # 4. Flank fall to root
        points.append((cx + r_root * math.cos(t3), cy + r_root * math.sin(t3)))
        # 5. Root groove
        points.append((cx + r_root * math.cos(t4), cy + r_root * math.sin(t4)))

    path_data = [f"M {points[0][0]:.2f},{points[0][1]:.2f}"]
    for px, py in points[1:]:
        path_data.append(f"L {px:.2f},{py:.2f}")
    path_data.append("Z")
    return " ".join(path_data)


def determine_tool_status_and_jewel(
    tool_name: str,
    smoke: Optional[ToolSmokeResult],
    risk: Optional[ToolRisk],
    rel: float,
    match_result: Optional[MatchResult],
) -> tuple[str, str, str, bool]:
    """Determine visual status, label, jewel color, and whether gear is jammed.

    Returns:
        (status_code, display_text, jewel_hex_color, is_jammed)
    """
    overall = smoke.overall if smoke else "NOT_INSTALLED"

    # Check for version mismatch in diff
    has_major_diff = False
    has_minor_diff = False
    if match_result and match_result.diff:
        for d in match_result.diff:
            if d.field == tool_name:
                if d.mismatch >= 1.0:
                    has_major_diff = True
                elif d.mismatch > 0.0:
                    has_minor_diff = True

    if overall == "UNHEALTHY" or (risk and risk.level == "HIGH"):
        return ("FAIL", "JAMMED (FAIL)", COLOR_JEWEL_RUBY, True)

    if overall == "NOT_INSTALLED":
        if rel > 0.0:
            return ("BLOCKED", "BLOCKED (NOT FOUND)", COLOR_JEWEL_RUBY, True)
        return ("SKIPPED", "NOT INSTALLED", COLOR_JEWEL_GREY, False)

    if overall == "NOT_TESTED":
        return ("NOT_TESTED", "NOT TESTED", COLOR_JEWEL_GREY, False)

    if overall == "HEALTHY":
        if has_major_diff:
            return ("DRIFT_MAJOR", "MAJOR DRIFT", COLOR_JEWEL_RUBY, False)
        if has_minor_diff or (risk and risk.level == "MEDIUM"):
            return ("DRIFT_MINOR", "MINOR DRIFT", COLOR_JEWEL_AMBER, False)
        return ("PASS", "HEALTHY (PASS)", COLOR_JEWEL_GREEN, False)

    return ("SKIPPED", "SKIPPED", COLOR_JEWEL_GREY, False)


def render_gears_html(
    manifest: dict[str, Any],
    fingerprint_result: FingerprintResult,
    match_result: Optional[MatchResult],
    smoke_results: dict[str, ToolSmokeResult],
    health_result: SystemHealthResult,
    risks: list[ToolRisk],
    selected_functions: Sequence[str],
    functions_cfg: dict[str, dict[str, float]],
    config_dir: Optional[Path | str] = None,
) -> str:
    """Generate self-contained watchmaker's bench SVG/HTML diagnostic report."""
    gears_order = load_gears_order(config_dir)
    risk_map = {r.tool: r for r in risks}

    # Relevances
    relevances = {t: relevance(t, selected_functions, functions_cfg) for t in gears_order}
    max_rel = max(relevances.values()) if any(relevances.values()) else 1.0

    # Collect tool gear states
    tools_data: list[dict[str, Any]] = []
    for tool_name in gears_order:
        rel_score = relevances.get(tool_name, 0.0)
        smoke = smoke_results.get(tool_name)
        risk = risk_map.get(tool_name)
        version = manifest.get("tools", {}).get(tool_name, "not-installed")

        st_code, label, jewel_color, is_jammed = determine_tool_status_and_jewel(
            tool_name=tool_name,
            smoke=smoke,
            risk=risk,
            rel=rel_score,
            match_result=match_result,
        )

        # L1-L4 tooltip summary
        tooltip_lines = [f"{tool_name} (v{version})", f"Status: {label}"]
        if smoke:
            for lvl in smoke.levels:
                r_txt = f" - {sanitize_privacy(lvl.reason)}" if lvl.reason else ""
                tooltip_lines.append(f"{lvl.level}: {lvl.status}{r_txt}")
        else:
            tooltip_lines.append("L1-L4: Not inspected")

        tools_data.append(
            {
                "tool": tool_name,
                "version": version,
                "relevance": rel_score,
                "status_code": st_code,
                "label": label,
                "jewel_color": jewel_color,
                "is_jammed": is_jammed,
                "tooltip": "\n".join(tooltip_lines),
            }
        )

    # Jammed propagation: neighbours of jammed gears get caption ONLY IF relevant (relevance > 0)
    num_tools = len(tools_data)
    for idx, t_info in enumerate(tools_data):
        t_info["may_be_affected"] = False
        if not t_info["is_jammed"] and t_info["relevance"] > 0.0:
            prev_idx = (idx - 1) % num_tools
            next_idx = (idx + 1) % num_tools
            if tools_data[prev_idx]["is_jammed"] or tools_data[next_idx]["is_jammed"]:
                t_info["may_be_affected"] = True

    # Layout geometry on 1000x1000 dial
    center_x, center_y = 500.0, 500.0
    orbit_radius = 295.0

    svg_elements: list[str] = []

    # SVG Hatch Pattern definition for jammed gears
    svg_elements.append(
        """<defs>
  <pattern id="jammed-hatch" width="10" height="10" patternTransform="rotate(45 0 0)" patternUnits="userSpaceOnUse">
    <line x1="0" y1="0" x2="0" y2="10" stroke="#A3262A" stroke-width="2.5" opacity="0.65" />
  </pattern>
</defs>"""
    )

    # Dial Background Plate (Ivory Parchment & Ink Border)
    svg_elements.append(
        f'<circle cx="{center_x}" cy="{center_y}" r="485" fill="{COLOR_PARCHMENT}" stroke="{COLOR_INK}" stroke-width="4" />'
    )
    svg_elements.append(
        f'<circle cx="{center_x}" cy="{center_y}" r="472" fill="none" stroke="{COLOR_INK}" stroke-width="1.5" stroke-dasharray="3,3" />'
    )
    svg_elements.append(
        f'<circle cx="{center_x}" cy="{center_y}" r="464" fill="none" stroke="{COLOR_INK}" stroke-width="1" />'
    )

    # Subtle minute tick marks around circumference
    for tick_i in range(60):
        tick_rad = (2.0 * math.pi * tick_i) / 60.0
        tick_len = 10.0 if tick_i % 5 == 0 else 5.0
        t_w = 2.0 if tick_i % 5 == 0 else 1.0
        x1 = center_x + 464.0 * math.cos(tick_rad)
        y1 = center_y + 464.0 * math.sin(tick_rad)
        x2 = center_x + (464.0 - tick_len) * math.cos(tick_rad)
        y2 = center_y + (464.0 - tick_len) * math.sin(tick_rad)
        svg_elements.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{COLOR_INK}" stroke-width="{t_w}" />')

    # Connecting mesh lines from mainspring hub to gear centers
    for idx, t_info in enumerate(tools_data):
        angle = -math.pi / 2.0 + (2.0 * math.pi * idx) / num_tools
        gx = center_x + orbit_radius * math.cos(angle)
        gy = center_y + orbit_radius * math.sin(angle)
        svg_elements.append(
            f'<line x1="{center_x}" y1="{center_y}" x2="{gx:.1f}" y2="{gy:.1f}" '
            f'stroke="{COLOR_INK}" stroke-width="1.5" stroke-dasharray="4,4" opacity="0.45" />'
        )

    # Central Mainspring Hub (eSim core)
    hub_radius = 85.0
    svg_elements.append(
        f'<circle cx="{center_x}" cy="{center_y}" r="{hub_radius}" fill="{COLOR_BRASS}" stroke="{COLOR_INK}" stroke-width="3" />'
    )
    svg_elements.append(
        f'<circle cx="{center_x}" cy="{center_y}" r="{hub_radius - 8}" fill="{COLOR_PARCHMENT}" stroke="{COLOR_BRASS_LIGHT}" stroke-width="2" />'
    )
    svg_elements.append(
        f'<text x="{center_x}" y="{center_y - 18}" text-anchor="middle" '
        f'font-family="Georgia, serif" font-size="20" font-weight="bold" fill="{COLOR_INK}">eSim</text>'
    )
    svg_elements.append(
        f'<text x="{center_x}" y="{center_y + 2}" text-anchor="middle" '
        f'font-family="ui-monospace, monospace" font-size="11" fill="{COLOR_INK}">{html.escape(fingerprint_result.short_id)}</text>'
    )
    match_status = match_result.status if match_result else "UNKNOWN"
    if len(match_status) > 20:
        match_font_sz = "8"
    elif len(match_status) > 10:
        match_font_sz = "9.5"
    else:
        match_font_sz = "11"
    svg_elements.append(
        f'<text x="{center_x}" y="{center_y + 18}" text-anchor="middle" '
        f'font-family="Georgia, serif" font-size="{match_font_sz}" font-style="italic" fill="{COLOR_INK}">Match: {html.escape(match_status)}</text>'
    )
    svg_elements.append(
        f'<text x="{center_x}" y="{center_y + 32}" text-anchor="middle" '
        f'font-family="ui-monospace, monospace" font-size="9" fill="{COLOR_JEWEL_GREY}">L4: not verified</text>'
    )

    # Render each tool gear
    for idx, t_info in enumerate(tools_data):
        angle = -math.pi / 2.0 + (2.0 * math.pi * idx) / num_tools
        gx = center_x + orbit_radius * math.cos(angle)
        gy = center_y + orbit_radius * math.sin(angle)

        rel_val = t_info["relevance"]
        # Scale gear radius with relevance
        if rel_val <= 0.0:
            gear_r = 44.0
            teeth_cnt = 10
            gear_opacity = "0.55"
        else:
            rel_ratio = rel_val / max_rel if max_rel > 0.0 else 0.5
            gear_r = 52.0 + 34.0 * rel_ratio
            teeth_cnt = max(12, int(gear_r / 4.2))
            gear_opacity = "1.0"

        tooth_depth = 9.0
        path_d = generate_gear_svg_path(gx, gy, gear_r, teeth_cnt, tooth_depth)

        rot_class = "gear-static" if t_info["is_jammed"] else "gear-rotating"
        fill_color = "url(#jammed-hatch)" if t_info["is_jammed"] else COLOR_BRASS

        # Group for gear
        svg_elements.append(
            f'<g class="gear-group {rot_class}" style="transform-origin: {gx:.1f}px {gy:.1f}px;" opacity="{gear_opacity}">'
            f'<title>{html.escape(t_info["tooltip"])}</title>'
        )

        # Gear teeth path
        svg_elements.append(
            f'<path d="{path_d}" fill="{fill_color}" stroke="{COLOR_INK}" stroke-width="2" />'
        )
        if not t_info["is_jammed"]:
            # Lighter inner rim for brushed-brass bevel effect
            svg_elements.append(
                f'<circle cx="{gx:.1f}" cy="{gy:.1f}" r="{gear_r - 7:.1f}" fill="none" stroke="{COLOR_BRASS_LIGHT}" stroke-width="2" />'
            )
            svg_elements.append(
                f'<circle cx="{gx:.1f}" cy="{gy:.1f}" r="{gear_r * 0.45:.1f}" fill="{COLOR_PARCHMENT}" stroke="{COLOR_INK}" stroke-width="1.5" />'
            )

        # Watch jewel circle & ring
        j_radius = 8.0
        svg_elements.append(
            f'<circle cx="{gx:.1f}" cy="{gy:.1f}" r="{j_radius + 3:.1f}" fill="{COLOR_BRASS_LIGHT}" stroke="{COLOR_INK}" stroke-width="1.5" />'
        )
        svg_elements.append(
            f'<circle cx="{gx:.1f}" cy="{gy:.1f}" r="{j_radius:.1f}" fill="{t_info["jewel_color"]}" stroke="{COLOR_INK}" stroke-width="1.2" class="jewel-{t_info["status_code"].lower()}" />'
        )
        svg_elements.append('</g>')

        # Labels (Outside gear rotation group so text stays strictly horizontal)
        lbl_y = gy + gear_r + 18.0
        svg_elements.append(
            f'<text x="{gx:.1f}" y="{lbl_y:.1f}" text-anchor="middle" '
            f'font-family="Georgia, serif" font-size="14" font-weight="bold" fill="{COLOR_INK}">'
            f'{html.escape(t_info["tool"])}</text>'
        )
        svg_elements.append(
            f'<text x="{gx:.1f}" y="{lbl_y + 14.0:.1f}" text-anchor="middle" '
            f'font-family="ui-monospace, monospace" font-size="11" fill="{COLOR_INK}">'
            f'v{html.escape(str(t_info["version"]))}</text>'
        )
        svg_elements.append(
            f'<text x="{gx:.1f}" y="{lbl_y + 27.0:.1f}" text-anchor="middle" '
            f'font-family="Georgia, serif" font-size="10" font-weight="bold" fill="{t_info["jewel_color"]}">'
            f'{html.escape(t_info["label"])}</text>'
        )
        if t_info.get("may_be_affected"):
            svg_elements.append(
                f'<text x="{gx:.1f}" y="{lbl_y + 39.0:.1f}" text-anchor="middle" '
                f'font-family="Georgia, serif" font-size="9" font-style="italic" fill="{COLOR_JEWEL_AMBER}">'
                f'(may be affected)</text>'
            )

    # Function Plaques around the perimeter
    all_funcs = sorted(list(selected_functions))
    plaque_y = 88.0
    plaque_spacing = 210.0
    start_px = center_x - ((len(all_funcs) - 1) * plaque_spacing / 2.0)

    for p_idx, fn in enumerate(all_funcs):
        px = start_px + p_idx * plaque_spacing
        fn_health = health_result.functions.get(fn)
        fn_status = fn_health.status if fn_health else "UNKNOWN"

        if fn_status == "WORKING":
            fn_color = COLOR_JEWEL_GREEN
        elif fn_status == "DEGRADED":
            fn_color = COLOR_JEWEL_AMBER
        else:
            fn_color = COLOR_JEWEL_RUBY

        # Engraved rectangular plaque
        pw, ph = 190.0, 48.0
        svg_elements.append(
            f'<rect x="{px - pw/2.0:.1f}" y="{plaque_y - ph/2.0:.1f}" width="{pw}" height="{ph}" rx="6" '
            f'fill="{COLOR_PARCHMENT}" stroke="{COLOR_INK}" stroke-width="1.8" />'
        )
        svg_elements.append(
            f'<rect x="{px - pw/2.0 + 3:.1f}" y="{plaque_y - ph/2.0 + 3:.1f}" width="{pw - 6}" height="{ph - 6}" rx="4" '
            f'fill="none" stroke="{COLOR_BRASS_LIGHT}" stroke-width="1" />'
        )
        svg_elements.append(
            f'<circle cx="{px - pw/2.0 + 16:.1f}" cy="{plaque_y:.1f}" r="6" fill="{fn_color}" stroke="{COLOR_INK}" stroke-width="1.2" />'
        )
        svg_elements.append(
            f'<text x="{px - pw/2.0 + 30:.1f}" y="{plaque_y - 2:.1f}" font-family="Georgia, serif" font-size="11" font-weight="bold" fill="{COLOR_INK}">'
            f'{html.escape(fn)}</text>'
        )
        svg_elements.append(
            f'<text x="{px - pw/2.0 + 30:.1f}" y="{plaque_y + 12:.1f}" font-family="ui-monospace, monospace" font-size="10" font-weight="bold" fill="{fn_color}">'
            f'{html.escape(fn_status)}</text>'
        )

    # Dial Footnote & Hallmarks (Positioned cleanly inside the dial with clear margins)
    notice_text = "Exact fingerprint match is historical evidence only. Local health checks are still required."
    svg_elements.append(
        f'<line x1="{center_x - 65:.1f}" y1="886.0" x2="{center_x + 65:.1f}" y2="886.0" '
        f'stroke="{COLOR_INK}" stroke-width="0.8" opacity="0.35" />'
    )
    svg_elements.append(
        f'<text class="dial-notice" x="{center_x}" y="902" text-anchor="middle" '
        f'font-family="Georgia, serif" font-size="8" font-style="italic" fill="{COLOR_INK}">'
        f'{html.escape(notice_text)}</text>'
    )
    svg_elements.append(
        f'<text class="dial-readable-id" x="{center_x}" y="918" text-anchor="middle" '
        f'font-family="ui-monospace, monospace" font-size="7.5" fill="{COLOR_JEWEL_GREY}">'
        f'{html.escape(fingerprint_result.readable_id)}</text>'
    )

    svg_content = "\n  ".join(svg_elements)

    html_template = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>eSim Tool Manager - Watch-Face Diagnostic Dial</title>
  <style>
    body {{
      margin: 0;
      padding: 24px;
      background-color: #EFE7D5;
      color: {COLOR_INK};
      font-family: Georgia, serif;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      min-height: 100vh;
    }}
    .container {{
      max-width: 960px;
      width: 100%;
      background: {COLOR_PARCHMENT};
      box-shadow: 0 4px 20px rgba(91, 74, 51, 0.15);
      border: 2px solid {COLOR_INK};
      border-radius: 8px;
      padding: 24px;
      box-sizing: border-box;
      text-align: center;
    }}
    @media (max-width: 700px) {{
      body {{
        padding: 12px;
      }}
      .container {{
        padding: 16px;
      }}
    }}
    @media (max-width: 400px) {{
      body {{
        padding: 6px;
      }}
      .container {{
        padding: 8px;
      }}
      h1 {{
        font-size: 18px;
      }}
      p.subtitle {{
        font-size: 11px;
      }}
    }}
    @media (max-width: 360px) {{
      body {{
        padding: 4px;
      }}
      .container {{
        padding: 6px;
      }}
      h1 {{
        font-size: 16px;
      }}
    }}
    h1 {{
      font-size: 26px;
      margin: 0 0 6px 0;
      color: {COLOR_INK};
      letter-spacing: 0.5px;
    }}
    p.subtitle {{
      font-size: 14px;
      margin: 0 0 18px 0;
      font-style: italic;
      color: {COLOR_INK};
    }}
    .svg-wrapper {{
      width: 100%;
      max-width: 760px;
      margin: 0 auto;
    }}
    svg {{
      width: 100%;
      height: auto;
      display: block;
    }}
    @media (prefers-reduced-motion: no-preference) {{
      .gear-rotating {{
        animation: rotateGear 24s linear infinite;
      }}
    }}
    .gear-static {{
      animation: none !important;
    }}
    @keyframes rotateGear {{
      from {{ transform: rotate(0deg); }}
      to {{ transform: rotate(360deg); }}
    }}
    @media print {{
      body {{
        background: #FFFFFF;
        padding: 0;
      }}
      .container {{
        box-shadow: none;
        border: none;
        max-width: 100%;
      }}
    }}
  </style>
</head>
<body>
  <div class="container">
    <h1>eSim Diagnostic Watchmaker's Dial</h1>
    <p class="subtitle">Mechanical dependency balance and functional integrity visualization</p>
    <div class="svg-wrapper">
      <svg viewBox="0 0 1000 1000" xmlns="http://www.w3.org/2000/svg">
        {svg_content}
      </svg>
    </div>
  </div>
</body>
</html>
"""
    return html_template
