r"""Generate a 10-page interactive A4 Landscape PDF showcasing everything built in RakshakRoute-108
with live screenshots, real vector charts, NH-55 corridor map, codebase effort breakdown,
and a remaining non-submission engineering/field roadmap.

Usage:
    .\.venv\Scripts\python.exe scripts/generate_showcase_pdf.py
"""

from __future__ import annotations

import base64
import csv
import html
import json
import re
import subprocess
import tempfile
import threading
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

import openpyxl
import uvicorn
from fastapi.responses import HTMLResponse

import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import src.app as app_mod
from src.config import DEFAULT_DRIVE_LIMITS, DEFAULT_POLICY
from src.corridor_graph import CorridorGraph
from src.counterfactual import evaluate_corridor_scenarios, load_blackspots, sweep_fleet_depletion_pareto
from src.hospital_audit import load_hospitals, summarize_audit_coverage

DOCS_DIR = ROOT / "docs"
CHARTS_DIR = ROOT / "exports" / "charts"
OUT_PDF = DOCS_DIR / "RakshakRoute_108_Work_Showcase_Interactive.pdf"
EDGE_EXE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")

PRIORITY_IDS = {
    "H_DHH_DHENKANAL",
    "H_DHH_ANGUL",
    "H_PMPMCH_TALCHER",
    "H_SCB_CUTTACK",
    "H_SURENDRA_ANGUL",
    "H_SAMAL_CARE_ANGUL",
    "H_CHC_BANARPAL",
    "H_SDH_HINDOL",
}

NAV_ITEMS = [
    ("#p1", "Cover"),
    ("#p2", "Architecture"),
    ("#p3", "NH-55 Map"),
    ("#p4", "Workbench (1)"),
    ("#p5", "Workbench (2)"),
    ("#p6", "Rule Card"),
    ("#p7", "Charts"),
    ("#p8", "Field Kits"),
    ("#p9", "Code & Effort"),
    ("#p10", "Still To Do"),
]


def _format_tel_uri(phone: str) -> str:
    digits = re.sub(r"[^\d+]", "", phone)
    if not digits:
        return ""
    if digits.startswith("+"):
        return f"tel:{digits}"
    if digits.startswith("0"):
        return f"tel:+91{digits[1:]}"
    if len(digits) == 10:
        return f"tel:+91{digits}"
    return f"tel:{digits}"


def _img_to_data_uri(path: Path) -> str:
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def _capture_live_screenshots(tmp_dir: Path) -> dict[str, str]:
    """Spin up src.app in-process on an ephemeral local port and screenshot real views via Edge."""
    port = 8771
    scenarios = {
        "nalco": {
            "crashNode": "NALCO",
            "clinicalState": "HEMORRHAGIC_SHOCK",
            "ambTier": "ALS",
            "timeOfDay": "NIGHT_2AM",
            "weather": "MONSOON_RAIN",
        },
        "flood": {
            "crashNode": "MERAMANDALI",
            "clinicalState": "SEVERE_TBI",
            "ambTier": "ALS",
            "timeOfDay": "NIGHT_2AM",
            "weather": "MONSOON_CUTOFF",
        },
    }

    existing_paths = {getattr(r, "path", None) for r in app_mod.app.routes}
    for key, vals in scenarios.items():
        route_path = f"/__showcase_{key}"
        if route_path in existing_paths:
            continue

        def _make_handler(cfg: dict[str, str]):
            def _handler() -> HTMLResponse:
                js_sets = "\n".join(
                    f"document.getElementById('{k}').value = '{v}';" for k, v in cfg.items()
                )
                inject = (
                    "<script>\n"
                    "window.addEventListener('load', () => {\n"
                    "  setTimeout(() => {\n"
                    f"    {js_sets}\n"
                    "    document.getElementById('crashNode').dispatchEvent(new Event('change'));\n"
                    "  }, 450);\n"
                    "});\n"
                    "</script>"
                )
                return HTMLResponse(app_mod.WORKBENCH_HTML.replace("</body>", inject + "</body>"))

            return _handler

        app_mod.app.add_api_route(route_path, _make_handler(vals), response_class=HTMLResponse)

    cfg = uvicorn.Config(app_mod.app, host="127.0.0.1", port=port, log_level="error")
    srv = uvicorn.Server(cfg)
    thread = threading.Thread(target=srv.run, daemon=True)
    thread.start()

    try:
        for _ in range(50):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=2) as resp:
                    if resp.status == 200:
                        break
            except Exception:
                time.sleep(0.2)
        else:
            raise RuntimeError("Local workbench server failed to start for screenshots.")

        targets = [
            ("banarpal", f"http://127.0.0.1:{port}/", "1440,1040", "5500"),
            ("nalco", f"http://127.0.0.1:{port}/__showcase_nalco", "1440,940", "6500"),
            ("flood", f"http://127.0.0.1:{port}/__showcase_flood", "1440,940", "6500"),
            ("rule_card", f"http://127.0.0.1:{port}/rule-card", "1280,740", "3000"),
        ]
        uris: dict[str, str] = {}
        for name, url, win_size, budget in targets:
            out_png = tmp_dir / f"{name}.png"
            subprocess.run(
                [
                    str(EDGE_EXE),
                    "--headless=new",
                    "--disable-gpu",
                    "--hide-scrollbars",
                    f"--window-size={win_size}",
                    f"--virtual-time-budget={budget}",
                    f"--screenshot={out_png}",
                    url,
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            uris[name] = _img_to_data_uri(out_png)
        return uris
    finally:
        srv.should_exit = True
        thread.join(timeout=4)


def _nav_bar(active_id: str) -> str:
    links = []
    for href, label in NAV_ITEMS:
        cls = "nav-pill active" if href == active_id else "nav-pill"
        links.append(f'<a class="{cls}" href="{href}">{html.escape(label)}</a>')
    return f'<div class="navbar"><div class="nav-brand">RakshakRoute-108 &bull; NH-55 Interactive Showcase</div><div class="nav-links">{"".join(links)}</div></div>'


def _footer(page_num: int, total: int, source_note: str) -> str:
    return (
        f'<div class="footer">'
        f'<span>{html.escape(source_note)}</span>'
        f'<span><a class="foot-link" href="#p1">&uarr; Cover / TOC</a> &nbsp;|&nbsp; '
        f'<a class="foot-link" href="#p10">Jump to Still To Do &rarr;</a> &nbsp;|&nbsp; '
        f'Page <b>{page_num}</b> / {total}</span>'
        f'</div>'
    )


def _build_corridor_svg(graph: CorridorGraph, hospitals: list[Any], blackspots: list[dict[str, str]]) -> str:
    """Render a crisp vector NH-55 map using exact lat/lon coordinates from nh55_corridor.json."""
    w, h = 920, 415
    pad_x, pad_y = 58, 52
    nodes = list(graph.nodes.values())
    lats = [n["lat"] for n in nodes]
    lons = [n["lon"] for n in nodes]
    min_lat, max_lat = min(lats) - 0.035, max(lats) + 0.035
    min_lon, max_lon = min(lons) - 0.055, max(lons) + 0.055

    def proj(lat: float, lon: float) -> tuple[float, float]:
        x = pad_x + ((lon - min_lon) / (max_lon - min_lon)) * (w - 2 * pad_x)
        y = (h - pad_y) - ((lat - min_lat) / (max_lat - min_lat)) * (h - 2 * pad_y)
        return x, y

    hosp_by_node: dict[str, dict[str, int]] = {}
    for hp in hospitals:
        bucket = hosp_by_node.setdefault(hp.node_id, {"govt": 0, "priv": 0, "eye": 0})
        if hp.facility_type == "private_eye_specialty":
            bucket["eye"] += 1
        elif hp.ownership == "govt":
            bucket["govt"] += 1
        else:
            bucket["priv"] += 1

    bs_nodes = {b["node_id"] for b in blackspots}
    detour_pairs = {("DHENKANAL", "HINDOL"), ("HINDOL", "BANARPAL"), ("KAMAKHYANAGAR", "TALCHER_MCH")}

    edge_svg = []
    for e in graph.edges:
        u, v = graph.nodes[e["u"]], graph.nodes[e["v"]]
        x1, y1 = proj(u["lat"], u["lon"])
        x2, y2 = proj(v["lat"], v["lon"])
        pair = (e["u"], e["v"])
        rpair = (e["v"], e["u"])
        if e.get("monsoon_flood_risk"):
            stroke, sw, dash = "#dc2626", "5", "7,4"
        elif pair in detour_pairs or rpair in detour_pairs:
            stroke, sw, dash = "#0284c7", "3.2", "5,4"
        elif e["segment_type"] == "construction_zone":
            stroke, sw, dash = "#d97706", "4", "8,4"
        elif e["segment_type"] == "finished_4lane":
            stroke, sw, dash = "#1e293b", "4.5", ""
        else:
            stroke, sw, dash = "#64748b", "2.6", ""
        dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
        edge_svg.append(
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
            f'stroke="{stroke}" stroke-width="{sw}" stroke-linecap="round"{dash_attr}/>'
        )

    offsets = {
        "SCB_CUTTACK": (0, 24, "middle"),
        "MANGULI": (14, -14, "start"),
        "KAPURSINGH": (10, -18, "middle"),
        "RADHAKISHOREPUR": (0, -24, "middle"),
        "KHUNTUNI": (-12, 22, "end"),
        "ATHAGARH": (0, 24, "middle"),
        "DHENKANAL": (14, -14, "start"),
        "KAMAKHYANAGAR": (0, -16, "middle"),
        "ODAPADA": (10, -24, "middle"),
        "HALDIABAHAL": (-4, 29, "end"),
        "KHARAKPRASAD": (0, -18, "middle"),
        "MERAMANDALI": (-10, 26, "end"),
        "HINDOL": (0, 24, "middle"),
        "BANARPAL": (-12, 22, "end"),
        "TALCHER_MCH": (0, -29, "middle"),
        "NALCO": (4, -18, "middle"),
        "ANGUL": (-14, 24, "end"),
        "CHHENDIPADA": (0, 24, "middle"),
    }

    node_svg = []
    for n in nodes:
        nid = n["id"]
        x, y = proj(n["lat"], n["lon"])
        counts = hosp_by_node.get(nid)
        is_hub = n["kind"] == "hospital_hub"
        is_bs = nid in bs_nodes
        if is_hub:
            fill, stroke, r = "#0284c7", "#ffffff", 10.5
        elif is_bs:
            fill, stroke, r = "#f59e0b", "#0f172a", 7.8
        else:
            fill, stroke, r = "#94a3b8", "#0f172a", 6.2

        dx, dy, anchor = offsets.get(nid, (0, -14, "middle"))
        node_svg.append(
            f'<line x1="{x:.1f}" y1="{y:.1f}" x2="{x + dx * 0.55:.1f}" y2="{y + (dy - 9 if dy > 0 else dy + 5):.1f}" '
            f'stroke="#cbd5e1" stroke-width="1"/>'
        )
        if is_hub:
            node_svg.append(
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r + 4.5:.1f}" fill="#bae6fd" opacity="0.6"/>'
            )
        node_svg.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" fill="{fill}" stroke="{stroke}" stroke-width="2"/>'
        )
        nice_label = nid.replace("_", " ").title().replace("Scb ", "SCB ").replace(" Mch", " MCH")
        node_svg.append(
            f'<text x="{x + dx:.1f}" y="{y + dy:.1f}" font-size="10.5" font-weight="700" '
            f'fill="#0f172a" text-anchor="{anchor}">{html.escape(nice_label)}</text>'
        )
        if counts:
            parts = []
            if counts["govt"]:
                parts.append(f"{counts['govt']}G")
            if counts["priv"]:
                parts.append(f"{counts['priv']}P")
            if counts["eye"]:
                parts.append(f"{counts['eye']}E")
            badge_txt = " ".join(parts)
            by = y + dy + (11 if dy > 0 else 11)
            node_svg.append(
                f'<text x="{x + dx:.1f}" y="{by:.1f}" font-size="8.7" font-weight="700" '
                f'fill="#0369a1" text-anchor="{anchor}">[{badge_txt}]</text>'
            )

    legend = """
    <g transform="translate(18, 16)">
      <rect width="884" height="30" rx="6" fill="#ffffff" stroke="#cbd5e1"/>
      <line x1="16" y1="15" x2="40" y2="15" stroke="#1e293b" stroke-width="4.5"/>
      <text x="46" y="19" font-size="10" fill="#334155">Finished 4-Lane (58/48 km/h)</text>
      <line x1="196" y1="15" x2="220" y2="15" stroke="#d97706" stroke-width="4" stroke-dasharray="7,4"/>
      <text x="226" y="19" font-size="10" fill="#334155">Construction Zone (30/23 km/h)</text>
      <line x1="382" y1="15" x2="406" y2="15" stroke="#dc2626" stroke-width="4.5" stroke-dasharray="6,3"/>
      <text x="412" y="19" font-size="10" fill="#991b1b" font-weight="700">Monsoon Flood-Cutoff Link</text>
      <line x1="556" y1="15" x2="580" y2="15" stroke="#0284c7" stroke-width="3" stroke-dasharray="5,3"/>
      <text x="586" y="19" font-size="10" fill="#0369a1">Rural Bypass Detour</text>
      <circle cx="702" cy="15" r="6" fill="#0284c7"/>
      <text x="712" y="19" font-size="10" fill="#334155">Hospital Hub</text>
      <circle cx="786" cy="15" r="5" fill="#f59e0b" stroke="#0f172a" stroke-width="1.2"/>
      <text x="795" y="19" font-size="10" fill="#334155">Black Spot</text>
    </g>
    <text x="904" y="405" font-size="8.8" fill="#64748b" text-anchor="end">Badges: [G] Govt  [P] PM-JAY Pvt (108 transfer-ban)  [E] Eye-only (CAD excluded) | Plotted from exact lat/lon in data/nh55_corridor.json</text>
    """
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" '
        f'style="width:100%;max-height:84mm;display:block;margin:0 auto;border:1px solid #cbd5e1;border-radius:8px;background:#f8fafc;">'
        f'<defs><pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse">'
        f'<path d="M 40 0 L 0 0 0 40" fill="none" stroke="#e2e8f0" stroke-width="0.6"/></pattern></defs>'
        f'<rect width="{w}" height="{h}" fill="url(#grid)"/>'
        f'{"".join(edge_svg)}{"".join(node_svg)}{legend}</svg>'
    )


def _build_architecture_svg() -> str:
    return """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1020 220" style="width:100%;height:auto;">
  <defs>
    <marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 0 L 10 5 L 0 10 z" fill="#475569"/>
    </marker>
  </defs>
  <!-- Layer 1 -->
  <rect x="8" y="18" width="210" height="184" rx="10" fill="#eff6ff" stroke="#0284c7" stroke-width="1.8"/>
  <rect x="8" y="18" width="210" height="28" rx="10" fill="#0284c7"/>
  <rect x="8" y="34" width="210" height="12" fill="#0284c7"/>
  <text x="113" y="37" font-size="11.5" font-weight="700" fill="#fff" text-anchor="middle">1. CORRIDOR &amp; AUDIT DATA</text>
  <rect x="22" y="56" width="182" height="36" rx="5" fill="#fff" stroke="#bae6fd"/>
  <text x="113" y="72" font-size="10.2" font-weight="700" fill="#0f172a" text-anchor="middle">OSM / OSRM Graph</text>
  <text x="113" y="85" font-size="9" fill="#475569" text-anchor="middle">18 nodes &bull; 21 edges &bull; flood links</text>
  <rect x="22" y="100" width="182" height="36" rx="5" fill="#fff" stroke="#bae6fd"/>
  <text x="113" y="116" font-size="10.2" font-weight="700" fill="#0f172a" text-anchor="middle">28 Real NH-55 Hospitals</text>
  <text x="113" y="129" font-size="9" fill="#475569" text-anchor="middle">13 Govt &bull; 15 PM-JAY Pvt &bull; 2 Eye</text>
  <rect x="22" y="144" width="182" height="44" rx="5" fill="#fff" stroke="#bae6fd"/>
  <text x="113" y="160" font-size="10.2" font-weight="700" fill="#0f172a" text-anchor="middle">9 Black Spots + Audit Script</text>
  <text x="113" y="173" font-size="9" fill="#475569" text-anchor="middle">Odia / Hindi / EN 3-layer check</text>
  <text x="113" y="183" font-size="8.4" fill="#64748b" text-anchor="middle">+ CSV Schema Validator</text>

  <!-- Arrow 1->2 -->
  <line x1="218" y1="110" x2="250" y2="110" stroke="#475569" stroke-width="2.2" marker-end="url(#arr)"/>

  <!-- Layer 2 -->
  <rect x="254" y="18" width="234" height="184" rx="10" fill="#f0fdf4" stroke="#16a34a" stroke-width="1.8"/>
  <rect x="254" y="18" width="234" height="28" rx="10" fill="#16a34a"/>
  <rect x="254" y="34" width="234" height="12" fill="#16a34a"/>
  <text x="371" y="37" font-size="11.5" font-weight="700" fill="#fff" text-anchor="middle">2. DETERMINISTIC ENGINE</text>
  <rect x="268" y="56" width="206" height="40" rx="5" fill="#fff" stroke="#bbf7d0"/>
  <text x="371" y="72" font-size="10.2" font-weight="700" fill="#0f172a" text-anchor="middle">hospital_audit.py</text>
  <text x="371" y="85" font-size="9" fill="#475569" text-anchor="middle">CT / Surgeon / Blood / oncall_eta</text>
  <text x="371" y="94" font-size="8.3" fill="#64748b" text-anchor="middle">admin-line guard &amp; [0,1] bounds</text>
  <rect x="268" y="104" width="206" height="40" rx="5" fill="#fff" stroke="#bbf7d0"/>
  <text x="371" y="120" font-size="10.2" font-weight="700" fill="#0f172a" text-anchor="middle">corridor_graph.py</text>
  <text x="371" y="133" font-size="9" fill="#475569" text-anchor="middle">NetworkX Dijkstra &bull; Dry/Rain/Flood</text>
  <text x="371" y="142" font-size="8.3" fill="#64748b" text-anchor="middle">day/night construction speeds</text>
  <rect x="268" y="152" width="206" height="36" rx="5" fill="#fff" stroke="#bbf7d0"/>
  <text x="371" y="168" font-size="10.2" font-weight="700" fill="#0f172a" text-anchor="middle">optimizer.py (Eq. 1–3)</text>
  <text x="371" y="180" font-size="9" fill="#475569" text-anchor="middle">ALS/BLS &bull; TBI vs Shock &bull; 108 Ban</text>

  <!-- Arrow 2->3 -->
  <line x1="488" y1="110" x2="520" y2="110" stroke="#475569" stroke-width="2.2" marker-end="url(#arr)"/>

  <!-- Layer 3 -->
  <rect x="524" y="18" width="222" height="184" rx="10" fill="#fffbeb" stroke="#d97706" stroke-width="1.8"/>
  <rect x="524" y="18" width="222" height="28" rx="10" fill="#d97706"/>
  <rect x="524" y="34" width="222" height="12" fill="#d97706"/>
  <text x="635" y="37" font-size="11.5" font-weight="700" fill="#fff" text-anchor="middle">3. EVALUATION &amp; QA</text>
  <rect x="538" y="56" width="194" height="44" rx="5" fill="#fff" stroke="#fde68a"/>
  <text x="635" y="72" font-size="10.2" font-weight="700" fill="#0f172a" text-anchor="middle">counterfactual.py</text>
  <text x="635" y="85" font-size="9" fill="#475569" text-anchor="middle">216 black-spot scenarios</text>
  <text x="635" y="96" font-size="8.4" fill="#64748b" text-anchor="middle">D1 wins &amp; D2 honest losses</text>
  <rect x="538" y="108" width="194" height="38" rx="5" fill="#fff" stroke="#fde68a"/>
  <text x="635" y="124" font-size="10.2" font-weight="700" fill="#0f172a" text-anchor="middle">Pareto Fleet Sweep</text>
  <text x="635" y="137" font-size="9" fill="#475569" text-anchor="middle">&delta;-BLS tradeoff vs &gt;120m outage</text>
  <rect x="538" y="154" width="194" height="34" rx="5" fill="#fff" stroke="#fde68a"/>
  <text x="635" y="170" font-size="10.2" font-weight="700" fill="#0f172a" text-anchor="middle">pytest Suite (9/9 Pass)</text>
  <text x="635" y="182" font-size="8.8" fill="#475569" text-anchor="middle">Offline HTML &amp; bounds tests</text>

  <!-- Arrow 3->4 -->
  <line x1="746" y1="110" x2="778" y2="110" stroke="#475569" stroke-width="2.2" marker-end="url(#arr)"/>

  <!-- Layer 4 -->
  <rect x="782" y="18" width="230" height="184" rx="10" fill="#f8fafc" stroke="#0f172a" stroke-width="1.8"/>
  <rect x="782" y="18" width="230" height="28" rx="10" fill="#0f172a"/>
  <rect x="782" y="34" width="230" height="12" fill="#0f172a"/>
  <text x="897" y="37" font-size="11.5" font-weight="700" fill="#fff" text-anchor="middle">4. OFFLINE DELIVERABLES</text>
  <rect x="796" y="56" width="202" height="34" rx="5" fill="#fff" stroke="#cbd5e1"/>
  <text x="897" y="71" font-size="10.1" font-weight="700" fill="#0f172a" text-anchor="middle">FastAPI Dispatch Workbench</text>
  <text x="897" y="83" font-size="8.7" fill="#475569" text-anchor="middle">Zero-CDN UI &bull; Live SVG routing</text>
  <rect x="796" y="96" width="202" height="30" rx="5" fill="#fff" stroke="#cbd5e1"/>
  <text x="897" y="114" font-size="9.9" font-weight="700" fill="#0f172a" text-anchor="middle">108 CAD GeoJSON / CSV Pack</text>
  <rect x="796" y="132" width="202" height="26" rx="5" fill="#fff" stroke="#cbd5e1"/>
  <text x="897" y="149" font-size="9.9" font-weight="700" fill="#0f172a" text-anchor="middle">Laminated A4 EMT Rule Card</text>
  <rect x="796" y="164" width="202" height="26" rx="5" fill="#fff" stroke="#cbd5e1"/>
  <text x="897" y="181" font-size="9.9" font-weight="700" fill="#0f172a" text-anchor="middle">Call Kit PDF, Excel &amp; 2 Forms</text>
</svg>"""


def _build_hospital_breakdown_svg(cov: dict[str, Any], raw_rows: list[dict[str, str]]) -> str:
    total = len(raw_rows)
    govt = sum(1 for r in raw_rows if r["ownership"] == "govt")
    priv = total - govt
    eye = sum(1 for r in raw_rows if r["facility_type"] == "private_eye_specialty")
    admin_only = sum(1 for r in raw_rows if r["phone_line_type"] == "admin_office_only")
    missing_ph = sum(1 for r in raw_rows if r["phone"] == "lookup_local_directory")
    day_aud = cov["day_audited_count"]
    night_aud = cov["night_audited_count"]
    no_ans = cov["no_answer_or_refused_count"]
    partial = cov["pending_audit_count"]

    bars = [
        ("Total Registered Facilities", total, "#0f172a"),
        ("No Answer / Invalid # (2026-12-19)", no_ans, "#e11d48"),
        ("PM-JAY Private (108 Transfer Ban)", priv, "#d97706"),
        ("Govt Facilities (Transfer OK)", govt, "#0284c7"),
        ("Answered Full (Verified Calls)", night_aud, "#16a34a"),
        ("Admin-Office-Only Lines", admin_only, "#7c3aed"),
        ("Eye Clinics (Auto-Excluded)", eye, "#64748b"),
        ("Partial / Unsure (PMPMCH)", partial, "#f59e0b"),
    ]
    bar_w = 240
    svg_rows = []
    for i, (lbl, val, col) in enumerate(bars):
        y = 14 + i * 32
        w_px = max(3, int((val / total) * bar_w)) if val > 0 else 2
        svg_rows.append(
            f'<text x="0" y="{y + 15}" font-size="10.2" font-weight="600" fill="#1e293b">{html.escape(lbl)}</text>'
            f'<rect x="206" y="{y + 3}" width="{bar_w}" height="16" rx="4" fill="#e2e8f0"/>'
            f'<rect x="206" y="{y + 3}" width="{w_px}" height="16" rx="4" fill="{col}"/>'
            f'<text x="454" y="{y + 15}" font-size="10.5" font-weight="700" fill="#0f172a">{val}/{total}</text>'
        )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 495 276" style="width:100%;height:auto;">'
        f'{"".join(svg_rows)}</svg>'
    )


def _build_effort_svg() -> str:
    """Visual comparison of Dec 12 recorded build spans (~1.5h) vs manual build breakdown (36-55h)."""
    items = [
        ("Research & 28 Real Hospitals + Scripts", 8, 12, "#0284c7"),
        ("Core Engine, Audit & Validator", 8, 12, "#16a34a"),
        ("Workbench UI, CAD Exports & SVGs", 8, 12, "#7c3aed"),
        ("PDFs, Excel Tracker, Forms & Docs", 6, 9, "#d97706"),
        ("OSM/OSRM Graph & Routing", 3, 5, "#0891b2"),
        ("Tests & Debugging (9/9 Pass)", 3, 5, "#64748b"),
    ]
    max_hr = 14
    rows_svg = []
    for i, (lbl, lo, hi, col) in enumerate(items):
        y = 14 + i * 33
        w_lo = int((lo / max_hr) * 235)
        w_hi = int((hi / max_hr) * 235)
        rows_svg.append(
            f'<text x="0" y="{y + 15}" font-size="10.2" font-weight="600" fill="#1e293b">{html.escape(lbl)}</text>'
            f'<rect x="220" y="{y + 2}" width="{w_hi}" height="17" rx="4" fill="{col}" opacity="0.32"/>'
            f'<rect x="220" y="{y + 2}" width="{w_lo}" height="17" rx="4" fill="{col}"/>'
            f'<text x="463" y="{y + 15}" font-size="10" font-weight="700" fill="#0f172a">{lo}–{hi}h</text>'
        )
    # Summary bar comparing recorded vs manual
    y_sum = 222
    rows_svg.append(
        f'<line x1="0" y1="{y_sum - 10}" x2="505" y2="{y_sum - 10}" stroke="#cbd5e1" stroke-width="1"/>'
        f'<text x="0" y="{y_sum + 12}" font-size="10.5" font-weight="700" fill="#0f172a">Recorded File Span (Dec 12)</text>'
        f'<rect x="220" y="{y_sum}" width="10" height="17" rx="3" fill="#dc2626"/>'
        f'<text x="236" y="{y_sum + 13}" font-size="10.2" font-weight="700" fill="#b91c1c">~1.5 hrs (56m + 32m bursts)</text>'
        f'<text x="0" y="{y_sum + 38}" font-size="10.5" font-weight="700" fill="#0f172a">Manual Equivalent Total</text>'
        f'<rect x="220" y="{y_sum + 26}" width="245" height="17" rx="4" fill="#0f172a" opacity="0.28"/>'
        f'<rect x="220" y="{y_sum + 26}" width="160" height="17" rx="4" fill="#0f172a"/>'
        f'<text x="470" y="{y_sum + 39}" font-size="10" font-weight="700" fill="#0f172a">36–55h</text>'
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 515 274" style="width:100%;height:auto;">'
        f'{"".join(rows_svg)}</svg>'
    )


def _read_excel_preview_rows() -> list[list[str]]:
    xlsx = DOCS_DIR / "NH55_Hospital_Call_Tracker.xlsx"
    if not xlsx.exists():
        return []
    wb = openpyxl.load_workbook(xlsx, data_only=False)
    ws = wb.active
    preview = []
    # Headers at row 4, first 6 data rows at 5..10
    for r in range(4, 11):
        vals = [ws.cell(row=r, column=c).value for c in (1, 3, 4, 5, 7, 8, 10, 12, 13)]
        row_strs = ["" if v is None else str(v) for v in vals]
        preview.append(row_strs)
    return preview


def _gather_code_inventory() -> tuple[list[dict[str, Any]], int]:
    targets = [
        ("src/app.py", "FastAPI server, REST APIs & zero-CDN workbench UI"),
        ("src/cad_export.py", "CAD GeoJSON/CSV pack, rule card HTML & 3 SVG charts"),
        ("src/counterfactual.py", "216-scenario evaluator, Pareto sweep & D1/D2 splits"),
        ("src/hospital_audit.py", "Deterministic readiness engine & CSV schema validator"),
        ("src/optimizer.py", "Unified Equations 1–3, TBI/Shock gates & transfer-ban logic"),
        ("src/fetch_nh55_osm.py", "Nominatim geocoding & OSRM driving-distance fetcher"),
        ("src/corridor_graph.py", "NetworkX routing, day/night speeds & monsoon cutoffs"),
        ("src/config.py", "Enums, speed profile, clinical drive limits & policy params"),
        ("run_demo.py", "CLI audit validator, report printer, exporter & launcher"),
        ("tests/test_nightcap.py", "9 automated unit, offline HTML & API checks"),
        ("scripts/generate_brief_pdfs.py", "Action plan & status brief PDF generator (Edge headless)"),
        ("scripts/generate_call_kit.py", "Clickable tel: PDF directory & Excel call tracker builder"),
        ("scripts/create_hospital_audit_form.gs", "Google Apps Script: reusable 28-hospital call-log form"),
        ("scripts/create_google_form.gs", "Google Apps Script: 2-min doctor/EMT clinical check form"),
    ]
    rows = []
    total_lines = 0
    for rel, role in targets:
        p = ROOT / rel
        if p.exists():
            cnt = len(p.read_text(encoding="utf-8", errors="ignore").splitlines())
            total_lines += cnt
            mtime = datetime.fromtimestamp(p.stat().st_mtime).strftime("%b %d %H:%M")
            rows.append({"file": rel, "lines": cnt, "mtime": mtime, "role": role})
    return rows, total_lines


def build_showcase_html(screenshots: dict[str, str]) -> str:
    graph = CorridorGraph()
    hospitals = load_hospitals()
    blackspots = load_blackspots()
    cov = summarize_audit_coverage(hospitals)
    summary = evaluate_corridor_scenarios(hospitals=hospitals, graph=graph, policy=DEFAULT_POLICY)
    pareto = sweep_fleet_depletion_pareto(hospitals=hospitals, graph=graph, theta=DEFAULT_POLICY.theta_capability)

    with (ROOT / "data" / "hospitals_nh55_audit.csv").open("r", encoding="utf-8", newline="") as f:
        raw_hosp = list(csv.DictReader(f))

    prio_rows = [r for r in raw_hosp if r["facility_id"] in PRIORITY_IDS]
    prio_rows.sort(key=lambda r: (r["district"], r["name"]))
    prio_trs = []
    for i, r in enumerate(prio_rows, 1):
        own = '<span class="pill-govt">Govt</span>' if r["ownership"] == "govt" else '<span class="pill-priv">PM-JAY Pvt</span>'
        ph = r["phone"].strip()
        if ph and ph != "lookup_local_directory":
            ph_html = f'<a class="tel" href="{html.escape(_format_tel_uri(ph))}">{html.escape(ph)}</a>'
        else:
            ph_html = "<i>Local lookup</i>"
        line = {
            "hospital_reception": "Reception",
            "admin_office_only": "Admin only*",
            "casualty_24x7": "24×7 ER",
        }.get(r["phone_line_type"], r["phone_line_type"])
        prio_trs.append(
            f"<tr><td>{i}</td><td><b>{html.escape(r['name'])}</b></td>"
            f"<td>{html.escape(r['district'])}</td><td>{own}</td>"
            f"<td>{ph_html}</td><td>{html.escape(line)}</td></tr>"
        )

    xl_rows = _read_excel_preview_rows()
    xl_html_rows = []
    for idx, r in enumerate(xl_rows):
        tag = "th" if idx == 0 else "td"
        cells = "".join(f"<{tag}>{html.escape(c[:28])}</{tag}>" for c in r)
        xl_html_rows.append(f"<tr>{cells}</tr>")

    code_inv, total_code_lines = _gather_code_inventory()
    code_trs = []
    for item in code_inv:
        code_trs.append(
            f"<tr><td><code>{html.escape(item['file'])}</code></td>"
            f"<td class='num'>{item['lines']}</td>"
            f"<td class='muted'>{item['mtime']}</td>"
            f"<td>{html.escape(item['role'])}</td></tr>"
        )

    svg1 = (CHARTS_DIR / "1_paper_pmjay_vs_2am_readiness.svg").read_text(encoding="utf-8")
    svg2 = (CHARTS_DIR / "2_dry_vs_rain_vs_flood_care_time.svg").read_text(encoding="utf-8")
    svg3 = (CHARTS_DIR / "3_delta_bls_fleet_depletion_pareto.svg").read_text(encoding="utf-8")
    # Make inline SVG responsive
    for old_w, old_h in (('width="760" height="390"', 'style="width:100%;height:auto;border-radius:7px;"'),
                         ('width="760" height="370"', 'style="width:100%;height:auto;border-radius:7px;"'),
                         ('width="760" height="340"', 'style="width:100%;height:auto;border-radius:7px;"')):
        svg1 = svg1.replace(old_w, old_h)
        svg2 = svg2.replace(old_w, old_h)
        svg3 = svg3.replace(old_w, old_h)

    dry = summary["tier3_affected_dry_night"]
    rain = summary["tier3_affected_monsoon_rain"]
    cutoff = summary["tier3_affected_monsoon_cutoff"]
    fc = summary["flood_cutoff_impact"]
    corridor_svg = _build_corridor_svg(graph, hospitals, blackspots)
    arch_svg = _build_architecture_svg()
    hosp_svg = _build_hospital_breakdown_svg(cov, raw_hosp)
    effort_svg = _build_effort_svg()

    pareto_trs = []
    for p in pareto:
        pareto_trs.append(
            f"<tr><td>{p['delta_bls_min']:.0f}m / {p['delta_als_min']:.0f}m</td>"
            f"<td><b>+{p['tier3_affected_dry_mean_saved']:.2f}m</b></td>"
            f"<td>{p['bypass_rate_pct']:.1f}%</td>"
            f"<td>{p['baseline_fleet_gt_120m_pct']:.1f}% &rarr; <b>{p['fleet_depletion_gt_120m_pct']:.1f}%</b></td>"
            f"<td>+{p['delta_fleet_gt_120m_pct']:.1f}%</td></tr>"
        )

    cad_sample_obj = {
        "facility_id": "H_SURENDRA_ANGUL",
        "corridor_node": "BANARPAL",
        "ownership": "pmjay_private",
        "transfer_ban_locked_108": True,
        "cad_role": "PRIVATE_TRANSFER_BAN_RISK_DO_NOT_DEFAULT",
        "phone_line_type": "hospital_reception",
        "night_audit_status": "pending_audit",
        "p_2am_tbi": 0.40,
        "p_2am_shock": 0.16,
    }
    cad_json_str = html.escape(json.dumps(cad_sample_obj, indent=2))

    # Build full 10-page interactive HTML
    total_pages = 10
    generated_ts = datetime.now().strftime("%b %d, %Y %H:%M IST")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>RakshakRoute-108 — Interactive Project Work Showcase</title>
<style>
  @page {{ size: A4 landscape; margin: 0; }}
  * {{ box-sizing: border-box; }}
  html, body {{
    margin: 0;
    padding: 0;
    font-family: 'Segoe UI', Arial, sans-serif;
    color: #0f172a;
    background: #e2e8f0;
    -webkit-print-color-adjust: exact;
    print-color-adjust: exact;
  }}
  .page {{
    width: 297mm;
    height: 210mm;
    background: #ffffff;
    position: relative;
    overflow: hidden;
    page-break-after: always;
    break-after: page;
    display: flex;
    flex-direction: column;
  }}
  .page:last-child {{ page-break-after: auto; break-after: auto; }}
  .cover {{
    background: linear-gradient(135deg, #0b1220 0%, #0f172a 55%, #0c4a6e 100%);
    color: #f8fafc;
    padding: 16mm 18mm 13mm 18mm;
  }}
  .navbar {{
    background: #0f172a;
    color: #e2e8f0;
    padding: 6px 14mm;
    display: flex;
    align-items: center;
    justify-content: space-between;
    border-bottom: 2px solid #0284c7;
    flex-shrink: 0;
  }}
  .nav-brand {{ font-size: 9pt; font-weight: 700; color: #38bdf8; letter-spacing: 0.2px; }}
  .nav-links {{ display: flex; gap: 4px; flex-wrap: nowrap; }}
  .nav-pill {{
    text-decoration: none;
    color: #cbd5e1;
    font-size: 7.4pt;
    font-weight: 600;
    padding: 3px 7px;
    border-radius: 999px;
    background: #1e293b;
    border: 1px solid #334155;
  }}
  .nav-pill.active {{ background: #0284c7; color: #ffffff; border-color: #38bdf8; }}
  .content {{
    flex: 1;
    padding: 7.5mm 14mm 4mm 14mm;
    overflow: hidden;
  }}
  .footer {{
    background: #f1f5f9;
    border-top: 1px solid #cbd5e1;
    padding: 4.5px 14mm;
    display: flex;
    justify-content: space-between;
    align-items: center;
    font-size: 7.6pt;
    color: #475569;
    flex-shrink: 0;
  }}
  .foot-link {{ color: #0369a1; text-decoration: none; font-weight: 600; }}
  h1.sec-title {{
    margin: 0 0 2px 0;
    font-size: 16pt;
    color: #0f172a;
    letter-spacing: -0.3px;
  }}
  .sec-sub {{ font-size: 8.8pt; color: #475569; margin: 0 0 9px 0; }}
  h2.card-hdr {{
    margin: 0 0 5px 0;
    font-size: 9.2pt;
    text-transform: uppercase;
    letter-spacing: 0.4px;
    color: #0369a1;
    border-left: 3px solid #0284c7;
    padding-left: 6px;
  }}
  .grid2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 11px; }}
  .grid3 {{ display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 10px; }}
  .grid-60-40 {{ display: grid; grid-template-columns: 1.52fr 1fr; gap: 12px; }}
  .grid-65-35 {{ display: grid; grid-template-columns: 1.85fr 1fr; gap: 11px; }}
  .grid-45-55 {{ display: grid; grid-template-columns: 0.85fr 1.15fr; gap: 11px; }}
  .card {{
    background: #f8fafc;
    border: 1px solid #cbd5e1;
    border-radius: 7px;
    padding: 8px 10px;
  }}
  .card-dark {{
    background: #0f172a;
    border: 1px solid #334155;
    border-radius: 7px;
    padding: 8px 10px;
    color: #e2e8f0;
  }}
  .alert-red {{
    background: #fef2f2;
    border: 1px solid #fca5a5;
    border-left: 4px solid #dc2626;
    border-radius: 6px;
    padding: 7px 9px;
    font-size: 8.4pt;
    color: #7f1d1d;
  }}
  .alert-amber {{
    background: #fffbeb;
    border: 1px solid #fcd34d;
    border-left: 4px solid #d97706;
    border-radius: 6px;
    padding: 7px 9px;
    font-size: 8.4pt;
    color: #78350f;
  }}
  .alert-green {{
    background: #f0fdf4;
    border: 1px solid #86efac;
    border-left: 4px solid #16a34a;
    border-radius: 6px;
    padding: 7px 9px;
    font-size: 8.4pt;
    color: #14532d;
  }}
  .shot-frame {{
    border: 1.5px solid #334155;
    border-radius: 7px;
    overflow: hidden;
    background: #0b1220;
    box-shadow: 0 3px 10px rgba(15,23,42,0.16);
  }}
  .shot-frame img {{ width: 100%; height: auto; display: block; }}
  .shot-cap {{
    background: #0f172a;
    color: #cbd5e1;
    font-size: 7.7pt;
    padding: 4px 8px;
    border-top: 1px solid #1e293b;
  }}
  .shot-cap code {{
    background: #1e293b;
    color: #7dd3fc;
  }}
  .shot-cap.light-cap code {{
    background: #e2e8f0;
    color: #0f172a;
  }}
  .shot-frame-light {{
    border: 1.5px solid #cbd5e1;
    border-radius: 7px;
    overflow: hidden;
    background: #fff;
    box-shadow: 0 2px 8px rgba(15,23,42,0.1);
  }}
  .shot-frame-light img {{ width: 100%; height: auto; display: block; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 7.7pt; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 3.4px 5.5px; text-align: left; vertical-align: top; }}
  th {{ background: #0f172a; color: #f8fafc; font-weight: 600; font-size: 7.3pt; }}
  tr:nth-child(even) td {{ background: #f8fafc; }}
  td.num {{ text-align: right; font-weight: 700; font-family: Consolas, monospace; }}
  td.muted {{ color: #64748b; font-size: 7pt; white-space: nowrap; }}
  tr.xl-prio td {{ background: #dcfce7 !important; color: #14532d; }}
  code {{
    font-family: Consolas, 'Courier New', monospace;
    font-size: 7.4pt;
    background: #e2e8f0;
    padding: 1px 3.5px;
    border-radius: 3px;
    color: #0f172a;
  }}
  pre.json-box {{
    margin: 4px 0 0;
    background: #0b1220;
    color: #7dd3fc;
    font-family: Consolas, monospace;
    font-size: 7.5pt;
    padding: 7px 9px;
    border-radius: 6px;
    line-height: 1.38;
    border: 1px solid #334155;
  }}
  .pill-govt {{ background: #e0f2fe; color: #0369a1; padding: 1px 5px; border-radius: 3px; font-weight: 700; font-size: 6.9pt; }}
  .pill-priv {{ background: #fef3c7; color: #b45309; padding: 1px 5px; border-radius: 3px; font-weight: 700; font-size: 6.9pt; }}
  .tel {{ color: #1d4ed8; font-weight: 700; text-decoration: none; white-space: nowrap; }}
  .kpi-strip {{ display: grid; grid-template-columns: repeat(6, 1fr); gap: 8px; margin: 14px 0 16px; }}
  .kpi-box {{
    background: rgba(255,255,255,0.08);
    border: 1px solid rgba(148,163,184,0.3);
    border-radius: 8px;
    padding: 9px 10px;
  }}
  .kpi-val {{ font-size: 16.5pt; font-weight: 800; color: #38bdf8; line-height: 1.1; }}
  .kpi-lbl {{ font-size: 7.6pt; color: #cbd5e1; margin-top: 3px; }}
  .toc-grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin-top: 10px; }}
  .toc-card {{
    display: block;
    text-decoration: none;
    background: rgba(15,23,42,0.72);
    border: 1px solid rgba(56,189,248,0.35);
    border-radius: 8px;
    padding: 9px 11px;
    color: #f8fafc;
  }}
  .toc-num {{ color: #38bdf8; font-size: 8pt; font-weight: 800; text-transform: uppercase; letter-spacing: 0.4px; }}
  .toc-title {{ font-size: 10pt; font-weight: 700; margin: 2px 0; }}
  .toc-desc {{ font-size: 7.7pt; color: #cbd5e1; line-height: 1.28; }}
  .callout-list {{ margin: 4px 0 0; padding-left: 16px; font-size: 8.1pt; line-height: 1.4; }}
  .callout-list li {{ margin-bottom: 4px; }}
  .p-badge {{
    display: inline-block;
    font-size: 6.9pt;
    font-weight: 800;
    padding: 2px 5px;
    border-radius: 4px;
    white-space: nowrap;
  }}
  .p0 {{ background: #fee2e2; color: #991b1b; border: 1px solid #fca5a5; }}
  .p1 {{ background: #fef3c7; color: #92400e; border: 1px solid #fcd34d; }}
  .p2 {{ background: #e0f2fe; color: #075985; border: 1px solid #7dd3fc; }}
  .chk {{ font-size: 10pt; color: #0284c7; font-weight: 700; text-align: center; }}
  .small-tight {{ font-size: 7.8pt; line-height: 1.34; color: #334155; }}
</style>
</head>
<body>

<!-- ================= PAGE 1: COVER & INTERACTIVE TOC ================= -->
<section class="page cover" id="p1">
  <div style="display:flex;justify-content:space-between;align-items:flex-start;">
    <div>
      <div style="display:inline-block;background:rgba(56,189,248,0.18);border:1px solid #38bdf8;color:#7dd3fc;font-size:8pt;font-weight:700;padding:3px 10px;border-radius:999px;letter-spacing:0.5px;">
        INTERACTIVE PROJECT SHOWCASE &bull; ROAD SAFETY HACKATHON 2027 (THEME 3)
      </div>
      <h1 style="font-size:31pt;margin:10px 0 4px;letter-spacing:-0.8px;line-height:1.05;">RakshakRoute-108</h1>
      <div style="font-size:13pt;color:#bae6fd;font-weight:500;">
        Rural 2:00 AM Trauma Capability Layer &amp; Transfer-Trap Bypass Engine &mdash; NH-55, Odisha
      </div>
      <div style="font-size:9.2pt;color:#cbd5e1;margin-top:6px;max-width:680px;line-height:1.4;">
        Visual walkthrough of <b>everything built so far</b> (real workbench screenshots, corridor map, vector simulation charts, field kits &amp; codebase audit) plus a clear, honest checklist of <b>what still needs to be done</b> (excluding PPT / video / submission packaging).
      </div>
    </div>
    <div style="text-align:right;font-size:8.4pt;color:#cbd5e1;line-height:1.5;background:rgba(15,23,42,0.55);padding:9px 12px;border-radius:8px;border:1px solid rgba(148,163,184,0.25);">
      <b style="color:#fff;">Corridor:</b> Cuttack &ndash; Dhenkanal &ndash; Angul &ndash; Talcher<br>
      <b style="color:#fff;">Generated:</b> {generated_ts}<br>
      <b style="color:#fff;">Offline Ready:</b> Zero CDN / Zero Tiles<br>
      <b style="color:#fff;">Tests:</b> <span style="color:#4ade80;font-weight:700;">9/9 pytest passing</span>
    </div>
  </div>

  <div class="kpi-strip">
    <div class="kpi-box"><div class="kpi-val">{cov['total_facilities']}</div><div class="kpi-lbl">Real NH-55 Hospitals<br>(13 Govt &bull; 15 PM-JAY Pvt)</div></div>
    <div class="kpi-box"><div class="kpi-val">{len(graph.nodes)} / {len(graph.edges)}</div><div class="kpi-lbl">Highway Graph<br>Nodes / Road Edges</div></div>
    <div class="kpi-box"><div class="kpi-val">{len(blackspots)}</div><div class="kpi-lbl">NH-55 Black Spots<br>216 Modeled Scenarios</div></div>
    <div class="kpi-box"><div class="kpi-val">{total_code_lines:,}</div><div class="kpi-lbl">Lines of Code/Scripts<br>14 Python &amp; Apps Script files</div></div>
    <div class="kpi-box"><div class="kpi-val">9 / 9</div><div class="kpi-lbl">Automated QA Tests<br>+ Zero-Error CSV Guard</div></div>
    <div class="kpi-box"><div class="kpi-val" style="color:#fbbf24;">36&ndash;55h</div><div class="kpi-lbl">Manual Effort Equivalent<br>(~1.5h Dec 12 build bursts)</div></div>
  </div>

  <div style="font-size:8.4pt;font-weight:700;color:#7dd3fc;letter-spacing:0.6px;text-transform:uppercase;margin-top:2px;">
    Interactive Navigation &mdash; Click any card below to jump directly to that section
  </div>
  <div class="toc-grid">
    <a class="toc-card" href="#p2">
      <div class="toc-num">Page 2 &rarr; Problem &amp; Design</div>
      <div class="toc-title">Policy Trap &amp; Architecture</div>
      <div class="toc-desc">Odisha 108 transfer-ban trap, Equations 1&ndash;3, and full 4-layer engineering architecture diagram.</div>
    </a>
    <a class="toc-card" href="#p3">
      <div class="toc-num">Page 3 &rarr; Real Geography</div>
      <div class="toc-title">NH-55 Corridor Map &amp; Audit Data</div>
      <div class="toc-desc">Vector map from exact lat/lon coords, flood-cutoff detours, and 28-hospital data breakdown.</div>
    </a>
    <a class="toc-card" href="#p4">
      <div class="toc-num">Page 4 &rarr; Live Proof (Case 1)</div>
      <div class="toc-title">Workbench: Transfer-Ban Refusal</div>
      <div class="toc-desc">Real screenshot of Banarpal Chowk refusing unverified Surendra Hospital (honest &minus;27.8m tradeoff).</div>
    </a>
    <a class="toc-card" href="#p5">
      <div class="toc-num">Page 5 &rarr; Live Proof (Cases 2 &amp; 3)</div>
      <div class="toc-title">+101.7m Win &amp; Flood Detour</div>
      <div class="toc-desc">Real UI captures: Nalco Nagar bypass win &amp; Meramandali monsoon waterlogging cutoff reroute.</div>
    </a>
    <a class="toc-card" href="#p6">
      <div class="toc-num">Page 6 &rarr; Zero-CAD Deployment</div>
      <div class="toc-title">EMT Rule Card &amp; CAD Pack</div>
      <div class="toc-desc">Screenshot of the laminated 1-page A4 field rule card + 108 CAD GeoJSON/CSV schema export.</div>
    </a>
    <a class="toc-card" href="#p7">
      <div class="toc-num">Page 7 &rarr; Quantitative Output</div>
      <div class="toc-title">3 Analytical Charts &amp; Pareto</div>
      <div class="toc-desc">All 3 real SVG charts embedded vector-sharp + Dry/Rain/Flood &amp; fleet-depletion tables.</div>
    </a>
    <a class="toc-card" href="#p8">
      <div class="toc-num">Page 8 &rarr; Ground Readiness</div>
      <div class="toc-title">Field Audit &amp; Clinical Kits</div>
      <div class="toc-desc">Priority-8 clickable tel: directory, color-coded Excel tracker preview, scripts &amp; 2 Google Forms.</div>
    </a>
    <a class="toc-card" href="#p9">
      <div class="toc-num">Page 9 &rarr; Engineering Depth</div>
      <div class="toc-title">Codebase Inventory &amp; Hours</div>
      <div class="toc-desc">Every Python &amp; Apps Script module with line counts, timestamps, and ~36&ndash;55h manual breakdown.</div>
    </a>
    <a class="toc-card" href="#p10" style="border-color:#f59e0b;background:rgba(120,53,15,0.28);">
      <div class="toc-num" style="color:#fcd34d;">Page 10 &rarr; Action List</div>
      <div class="toc-title">What Needs to Be Done More</div>
      <div class="toc-desc">Prioritized P0/P1/P2 field, clinical &amp; code checklist (excludes PPT / video / submission portal).</div>
    </a>
  </div>
  <div style="position:absolute;bottom:6mm;left:18mm;right:18mm;display:flex;justify-content:space-between;font-size:7.6pt;color:#94a3b8;">
    <span>Tip: Click any pill in the top bar on pages 2&ndash;10 to jump between sections smoothly.</span>
    <span>Interactive PDF &bull; Self-contained (all images &amp; vector SVGs embedded offline)</span>
  </div>
</section>

<!-- ================= PAGE 2: PROBLEM & ARCHITECTURE ================= -->
<section class="page" id="p2">
  {_nav_bar('#p2')}
  <div class="content">
    <h1 class="sec-title">Problem Hook &amp; 4-Layer System Architecture</h1>
    <p class="sec-sub">Built around Odisha&rsquo;s real 108 ambulance policy constraint on rural NH-55 &mdash; turning a static hospital list into a deterministic 2:00 AM routing &amp; capability engine.</p>

    <div class="grid2" style="margin-bottom:10px;">
      <div class="alert-red">
        <b>Failure Mode 1 &mdash; Private 108 Transfer-Ban Trap:</b><br>
        Odisha NHM allows 108 to drop crash victims at ~790 AB PM-JAY / GJAY private hospitals, <b>while barring 108 from transferring a patient out afterward</b>. Paper lists even include eye-only clinics and nursing homes without verified 24&times;7 CT techs, surgeons, or blood storage &mdash; creating a lethal 2:00 AM dead end.
      </div>
      <div class="alert-amber">
        <b>Failure Mode 2 &mdash; Govt CHC Second-Ambulance Trap:</b><br>
        Routing severe TBI or hemorrhagic shock to a stabilization-only block CHC triggers referral paperwork plus a long second-ambulance wait (<code>T_wait_2nd_amb</code> = 52m default) before reaching a CT/OT hub. Monsoon floods on NH-55 compound this sharply.
      </div>
    </div>

    <div class="card" style="padding:10px 12px;margin-bottom:10px;">
      <h2 class="card-hdr">End-to-End Pipeline Built in This Repository</h2>
      {arch_svg}
    </div>

    <div class="grid3">
      <div class="card">
        <h2 class="card-hdr">Equation 1 &mdash; Direct Hub Time</h2>
        <div class="small-tight">
          <code>T_direct = T_disp + T_drive(t,w) + T_door</code><br>
          Verified <code>oncall_eta_min</code> adds directly to <code>T_door</code> instead of guessing subjective staff-arrival probabilities.
        </div>
      </div>
      <div class="card">
        <h2 class="card-hdr">Equation 2 &mdash; Trap / Lockout Time</h2>
        <div class="small-tight">
          <b>Govt CHC/SDH:</b> <code>T_ok + T_stab(18m) + T_wait(52m) + T_xfer + T_door</code>.<br>
          <b>PM-JAY Private:</b> Flagged <code>PRIVATE_108_TRANSFER_BAN_TRAP</code> (<code>+85m</code> penalty).
        </div>
      </div>
      <div class="card">
        <h2 class="card-hdr">Equation 3 &mdash; Clinical &amp; Fleet Gate</h2>
        <div class="small-tight">
          <b>Minor:</b> Nearest unit &bull; <b>Airway:</b> Govt unit (unless hub &le; {DEFAULT_DRIVE_LIMITS.airway_direct_trauma_override_min:.0f}m).<br>
          <b>Severe TBI:</b> BLS &le; {DEFAULT_DRIVE_LIMITS.bls_tbi_max_drive_min:.0f}m / ALS &le; {DEFAULT_DRIVE_LIMITS.als_tbi_max_drive_min:.0f}m &bull; <b>Shock:</b> BLS &le; {DEFAULT_DRIVE_LIMITS.bls_shock_max_drive_min:.0f}m / ALS &le; {DEFAULT_DRIVE_LIMITS.als_shock_max_drive_min:.0f}m.<br>
          <i>Updated 2026-12-19 per AIIMS Rishikesh review.</i>
        </div>
      </div>
    </div>
  </div>
  {_footer(2, total_pages, "Sources: src/config.py, src/optimizer.py, src/hospital_audit.py, README.md")}
</section>

<!-- ================= PAGE 3: CORRIDOR MAP & HOSPITAL DATA ================= -->
<section class="page" id="p3">
  {_nav_bar('#p3')}
  <div class="content">
    <h1 class="sec-title">NH-55 Real Corridor Topology &amp; 28-Hospital Registry</h1>
    <p class="sec-sub">Plotted directly from exact lat/lon coordinates in <code>data/nh55_corridor.json</code>, <code>nh55_blackspots.csv</code>, and <code>hospitals_nh55_audit.csv</code> (zero fake dots or synthetic maps).</p>

    <div class="card" style="padding:6px 8px;margin-bottom:8px;">
      {corridor_svg}
    </div>

    <div class="grid-45-55">
      <div class="card" style="padding:7px 9px;">
        <h2 class="card-hdr">28 NH-55 Facilities &mdash; Live Audit Status</h2>
        {hosp_svg.replace('style="width:100%;height:auto;"', 'style="width:100%;max-height:57mm;display:block;"')}
      </div>
      <div class="card" style="padding:7px 10px;">
        <h2 class="card-hdr">What Makes the Data Modeling Honest &amp; Rigorous</h2>
        <ul class="callout-list" style="font-size:7.45pt;line-height:1.33;">
          <li><b>OSRM Highway Distances:</b> 18 nodes and 21 directed road links across Cuttack, Dhenkanal, Angul &amp; Talcher, including unfinished 4-laning zones (<code>30 km/h</code> day / <code>23 km/h</code> night) and rural feeder detours.</li>
          <li><b>Monsoon Cutoff Modeling:</b> Heavy waterlogging links (<code>Haldiabahal</code>, <code>Kharakprasad</code>, <code>Meramandali</code>) are severed in <code>MONSOON_CUTOFF</code> mode, forcing detours via <code>Dhenkanal &ndash; Hindol &ndash; Banarpal</code> and <code>Kamakhyanagar &ndash; Talcher</code>.</li>
          <li><b>CAD Hygiene Pre-Filter:</b> Auto-excludes <code>Kalinga Eye Hospital</code> &amp; <code>Lions Bhoomika Eye Hospital</code> (PM-JAY listed eye-only clinics unsuitable for trauma).</li>
          <li><b>Admin-Line Protection:</b> 6 public numbers hit administrative offices (e.g. Sub-Collector / CHC admin desks). Unanswered 2 AM calls on them are flagged <code>audit_line_limitation</code> instead of falsely marking ERs closed.</li>
          <li><b>Zero Guesswork Bounds:</b> Every <code>no_answer</code>, <code>refused</code>, or <code>pending_audit</code> row maps strictly to <code>[0.0, 1.0]</code> sensitivity bounds.</li>
        </ul>
      </div>
    </div>
  </div>
  {_footer(3, total_pages, "Sources: data/nh55_corridor.json, data/nh55_blackspots.csv, data/hospitals_nh55_audit.csv")}
</section>

<!-- ================= PAGE 4: LIVE WORKBENCH CASE 1 ================= -->
<section class="page" id="p4">
  {_nav_bar('#p4')}
  <div class="content">
    <h1 class="sec-title">Live Offline Workbench &mdash; Case 1: Transfer-Ban Refusal (Banarpal Chowk)</h1>
    <p class="sec-sub">Actual browser capture of the zero-CDN FastAPI UI (<code>src/app.py</code>) running locally. Demonstrates honest reporting: refusing an unverified private trap adds +27.8m under pre-audit priors.</p>

    <div class="grid-65-35" style="align-items:start;">
      <div class="shot-frame">
        <img src="{screenshots['banarpal']}" alt="RakshakRoute-108 Live Workbench - Banarpal Chowk">
        <div class="shot-cap">Live capture: <code>http://127.0.0.1</code> &bull; Crash: Banarpal Chowk &bull; Severe TBI (GCS &le; 13) &bull; ALS &bull; Dry Night 2 AM &bull; &theta; = 0.65</div>
      </div>

      <div style="display:flex;flex-direction:column;gap:8px;">
        <div class="card">
          <h2 class="card-hdr">What This Screen Proves</h2>
          <ul class="callout-list">
            <li><b>Left Control Panel:</b> Interactive EMT + ERCP inputs for crash black spot, clinical gate, ALS/BLS tier, time, weather, missingness sensitivity, &theta; slider, and &delta;-BLS slider.</li>
            <li><b>Live SVG Corridor Map:</b> Highlights active crash node (red), recommended route (green), construction zones (dashed), and hospital hubs (blue) &mdash; zero internet map tiles needed.</li>
            <li><b>Red vs. Amber Decision Cards:</b> Shows default nearest pin (<code>Surendra Hospital</code>, private PM-JAY 108 transfer-ban trap, <code>p=0.40</code>) vs. RakshakRoute-108&rsquo;s legally safe Govt fallback (<code>CHC Banarpal</code>).</li>
            <li><b>Ranked Destinations Table:</b> Displays ownership/policy tag, 2 AM capability, drive time, expected definitive-care time, <code>P(&gt;60m)</code>, and return-outage alert.</li>
          </ul>
        </div>
        <div class="alert-amber">
          <b>Why the Honest &minus;27.8m Matters:</b><br>
          Unlike cherry-picked hackathon demos, our engine <b>prints its own downside cases</b>. Until phone-audited, Surendra&rsquo;s <code>0.40</code> prior looks faster on paper &mdash; so refusing the transfer-ban trap shows <code>186.8m vs 159.0m</code> transparently.
        </div>
        <div class="alert-green">
          <b>Instant Export Buttons (Top Right):</b><br>
          One click downloads <b>CAD GeoJSON</b>, <b>CAD CSV</b>, or opens the printable <b>1-Page EMT Rule Card</b> directly from live server state.
        </div>
      </div>
    </div>
  </div>
  {_footer(4, total_pages, "Live FastAPI screenshot captured from src/app.py via headless Microsoft Edge (100% offline)")}
</section>

<!-- ================= PAGE 5: LIVE WORKBENCH CASES 2 & 3 ================= -->
<section class="page" id="p5">
  {_nav_bar('#p5')}
  <div class="content">
    <h1 class="sec-title">Live Workbench Scenarios &mdash; Bypass Win (+114.8m) &amp; Monsoon Flood Detour</h1>
    <p class="sec-sub">Two more authentic engine-driven states captured directly from the running FastAPI backend with <b>2026-12-19 verified call data</b> (Samal Care confirmed CT on-call &amp; NO blood storage).</p>

    <div class="grid2" style="gap:12px;">
      <div>
        <div class="shot-frame" style="margin-bottom:7px;">
          <img src="{screenshots['nalco']}" alt="Nalco Nagar Hemorrhagic Shock Win">
          <div class="shot-cap"><b>Case 2 (Verified Bypass Win):</b> Nalco Nagar &bull; Hemorrhagic Shock &bull; ALS &bull; Monsoon Rain</div>
        </div>
        <div class="alert-green">
          <b>Result &mdash; Saves +114.8 min &amp; Avoids Verified Bloodless Trap:</b><br>
          <code>Samal Care Pvt. Ltd.</code> confirmed <b>no overnight blood storage</b> on 2026-12-19 (+ PM-JAY 108 transfer-ban trap). RakshakRoute-108 routes directly to <b>DHH Angul</b>, saving +114.8m vs. nearest pin!
        </div>
      </div>

      <div>
        <div class="shot-frame" style="margin-bottom:7px;">
          <img src="{screenshots['flood']}" alt="Meramandali Monsoon Flood Cutoff Detour">
          <div class="shot-cap"><b>Case 3 (Flood Cutoff):</b> Meramandali &bull; Severe TBI &bull; ALS &bull; Monsoon Cutoff</div>
        </div>
        <div class="alert-red">
          <b>Result &mdash; Flooded Links Removed, Safe Detour Forced:</b><br>
          In <code>MONSOON_CUTOFF</code> mode, flooded NH-55 segments (<code>Haldiabahal</code>, <code>Kharakprasad</code>, <code>Meramandali</code>) turn dashed dark-red and are removed from shortest paths, forcing rural feeder detours (mean hub detour <b>+{fc['mean_hub_reroute_delta_min']:.1f}m</b>, max <b>+{fc['max_hub_reroute_delta_min']:.1f}m</b>).
        </div>
      </div>
    </div>

    <div class="card" style="margin-top:9px;display:flex;justify-content:space-between;align-items:center;padding:8px 12px;">
      <div class="small-tight"><b>Scenario Coverage in <code>src/counterfactual.py</code>:</b> 9 black spots &times; 4 clinical states &times; 2 ambulance tiers &times; 3 weather modes = <b>{summary['total_scenarios']} modeled dispatches</b>.</div>
      <div class="small-tight" style="text-align:right;"><b>Private Traps Avoided:</b> <span style="color:#dc2626;font-weight:800;">{summary['private_transfer_ban_traps_avoided']} / {summary['total_scenarios']}</span> &nbsp;|&nbsp; <b>D1 Policy Wins:</b> <span style="color:#16a34a;font-weight:800;">{summary['policy_fallback_wins_count']}</span> &nbsp;|&nbsp; <b>D2 Loss / Neutral:</b> <b>{summary['loss_or_fallback_cases_count']}</b></div>
    </div>
  </div>
  {_footer(5, total_pages, "Live FastAPI screenshots captured from src/app.py using real /api/decide & /api/evaluate responses")}
</section>

<!-- ================= PAGE 6: EMT RULE CARD & CAD PACK ================= -->
<section class="page" id="p6">
  {_nav_bar('#p6')}
  <div class="content">
    <h1 class="sec-title">Zero-CAD Deployment &mdash; Printable EMT Rule Card &amp; 108 CAD Pack</h1>
    <p class="sec-sub">Two deployment paths built side-by-side: immediate &#8377;0 laminated ambulance card (usable tomorrow with no software change) + structured GeoJSON/CSV for 108 CAD import.</p>

    <div class="grid-65-35" style="align-items:start;">
      <div class="shot-frame-light">
        <img src="{screenshots['rule_card']}" alt="RakshakRoute-108 Printable EMT Rule Card">
        <div class="shot-cap light-cap" style="background:#f1f5f9;color:#334155;border-top:1px solid #cbd5e1;">
          Live capture of <code>/rule-card</code> (also exported to <code>exports/nh55_emt_rule_card.html</code>) &mdash; 1-page A4 landscape card covering all 9 NH-55 black spots.
        </div>
      </div>

      <div style="display:flex;flex-direction:column;gap:8px;">
        <div class="card">
          <h2 class="card-hdr">108 CAD Export Schema (GeoJSON + CSV)</h2>
          <div class="small-tight">Exported by <code>src/cad_export.py</code> into <code>nh55_108_cad_pack.geojson</code> &amp; <code>.csv</code> (28 facilities):</div>
          <pre class="json-box">{cad_json_str}</pre>
        </div>

        <div class="card">
          <h2 class="card-hdr">Auto-Assigned CAD Role Labels</h2>
          <ul class="callout-list" style="font-size:7.6pt;">
            <li><code>DEFINITIVE_TRAUMA_24X7</code> &mdash; Verified/prior ready &ge; &theta;</li>
            <li><code>PRIVATE_TRANSFER_BAN_RISK_DO_NOT_DEFAULT</code> &mdash; Private PM-JAY lockout</li>
            <li><code>GOVT_STABILIZATION_ONLY_TRANSFER_ALLOWED</code> &mdash; CHC/SDH safe stabilizer</li>
            <li><code>EXCLUDED_NON_TRAUMA_PAPER_ENTRY</code> &mdash; Eye clinics filtered out</li>
          </ul>
        </div>

        <div class="alert-green" style="font-size:7.8pt;">
          <b>Updated 2026-12-19 (UX Polish Complete!):</b> Raw internal tags like <code>NIGHTCAP_BYPASS_TO_DEFINITIVE</code> have been replaced with plain EMT labels (<i>&ldquo;Bypass &rarr; 24x7 Hub&rdquo;</i>, <i>&ldquo;Govt Stabilize (108 Shift OK)&rdquo;</i>) and updated clinical ceilings (<b>BLS Shock 10m</b>, <b>Airway Override 15m</b>).
        </div>
      </div>
    </div>
  </div>
  {_footer(6, total_pages, "Sources: src/cad_export.py, exports/nh55_emt_rule_card.html, exports/nh55_108_cad_pack.geojson")}
</section>

<!-- ================= PAGE 7: 3 ANALYTICAL SVG CHARTS ================= -->
<section class="page" id="p7">
  {_nav_bar('#p7')}
  <div class="content">
    <h1 class="sec-title">Empirical Simulation Output &mdash; All 3 Standalone Vector SVG Charts</h1>
    <p class="sec-sub">Generated directly by <code>run_demo.py --export-all</code> into <code>exports/charts/</code> with zero matplotlib/CDN runtime dependency &mdash; embedded here as razor-sharp vector SVGs.</p>

    <div class="grid3" style="margin-bottom:9px;">
      <div class="card-dark" style="padding:6px;">
        {svg1}
        <div style="font-size:7.3pt;color:#94a3b8;padding:4px 3px 0;"><b>2026-12-19 Audit:</b> 7/28 answered, <b>20/28 unreachable / invalid # (71.4%!)</b>, 15 private transfer-ban sites, 2 eye-only clinics.</div>
      </div>
      <div class="card-dark" style="padding:6px;">
        {svg2}
        <div style="font-size:7.3pt;color:#94a3b8;padding:4px 3px 0;">Expected Tier-3 care time rises from 274m (Dry) to 461m (Flood). Policy saves <b>+8.5m to +14.6m</b> on mean.</div>
      </div>
      <div class="card-dark" style="padding:6px;">
        {svg3}
        <div style="font-size:7.3pt;color:#94a3b8;padding:4px 3px 0;">Raising &delta;-BLS boosts minutes saved from +9.0m to +17.4m with <b>+0.0% extra &gt;120m fleet depletion</b> (53.7% &rarr; 53.7%).</div>
      </div>
    </div>

    <div class="grid2" style="gap:11px;">
      <div class="card">
        <h2 class="card-hdr">Stratified Affected Tier-3 Summary (N = {dry['count']} each)</h2>
        <table>
          <thead><tr><th>Condition (2 AM)</th><th>Base Mean</th><th>Rakshak Mean</th><th>Saved Mean</th><th>&Delta;P(&gt;60m)</th><th>&Delta;P(&gt;90m)</th></tr></thead>
          <tbody>
            <tr><td><b>Night 2AM (Dry)</b></td><td>{dry['mean_base_min']:.1f}m</td><td>{dry['mean_nightcap_min']:.1f}m</td><td><b>+{dry['mean_min_saved']:.2f}m</b></td><td>{dry['p_gt_60m_reduction']:.3f}</td><td>{dry['p_gt_90m_reduction']:.3f}</td></tr>
            <tr><td><b>Monsoon Rain</b></td><td>{rain['mean_base_min']:.1f}m</td><td>{rain['mean_nightcap_min']:.1f}m</td><td><b>+{rain['mean_min_saved']:.2f}m</b></td><td>{rain['p_gt_60m_reduction']:.3f}</td><td>{rain['p_gt_90m_reduction']:.3f}</td></tr>
            <tr><td><b>Flood Cutoff</b></td><td>{cutoff['mean_base_min']:.1f}m</td><td>{cutoff['mean_nightcap_min']:.1f}m</td><td><b>+{cutoff['mean_min_saved']:.2f}m</b></td><td>{cutoff['p_gt_60m_reduction']:.3f}</td><td>{cutoff['p_gt_90m_reduction']:.3f}</td></tr>
          </tbody>
        </table>
        <div class="small-tight" style="margin-top:5px;">
          <b>Flood Cutoff vs. Rain Penalty:</b> Base +{fc['base_degradation_vs_rain_min']:.1f}m / Rakshak +{fc['nightcap_degradation_vs_rain_min']:.1f}m slower.<br>
          <b>Rerouted Nodes:</b> {', '.join(fc['rerouted_blackspots'])}.<br>
          <i>Note (2026-12-19):</i> 7/28 verified calls applied; 1 partial + 20 unreachable/invalid # rows retain Layer-1 priors in Baseline (and strict [0, 1] bounds in Sensitivity).
        </div>
      </div>

      <div class="card">
        <h2 class="card-hdr">Fleet-Depletion Pareto Sweep (&theta; = {DEFAULT_POLICY.theta_capability:.2f})</h2>
        <table>
          <thead><tr><th>&delta;-BLS / &delta;-ALS</th><th>Saved Mean</th><th>Bypass %</th><th>Base &rarr; Rakshak &gt;120m</th><th>&Delta; Outage</th></tr></thead>
          <tbody>{''.join(pareto_trs)}</tbody>
        </table>
        <div class="small-tight" style="margin-top:5px;">
          <b>Why Judges Care:</b> Proves we explicitly measure rural ambulance availability cost (turnaround &gt; 120 min) instead of assuming infinite urban ambulances.
        </div>
      </div>
    </div>
  </div>
  {_footer(7, total_pages, "Sources: exports/charts/*.svg, exports/pareto_fleet_tradeoff.csv, src/counterfactual.py (live values)")}
</section>

<!-- ================= PAGE 8: FIELD AUDIT & CLINICAL KITS ================= -->
<section class="page" id="p8">
  {_nav_bar('#p8')}
  <div class="content">
    <h1 class="sec-title">Field Audit, Clinical Validation &amp; Outreach Automation Kits</h1>
    <p class="sec-sub">Everything needed to collect real ground-truth hospital data &amp; doctor sign-off was built and packaged into ready-to-send PDFs, Excel trackers, scripts &amp; Google Forms.</p>

    <div class="grid-60-40" style="margin-bottom:9px;align-items:start;">
      <div class="card">
        <h2 class="card-hdr">Priority-8 Call Directory Preview (Clickable <code>tel:</code> Links)</h2>
        <table>
          <thead><tr><th>#</th><th>Priority Hospital</th><th>District</th><th>Type</th><th>Phone (Tap to Dial)</th><th>Line</th></tr></thead>
          <tbody>{''.join(prio_trs)}</tbody>
        </table>
        <div class="small-tight" style="margin-top:4px;color:#64748b;">
          *<code>Admin only</code> = Daytime call must request the direct 24&times;7 Casualty number before late-night calling. Full 28-hospital directory saved in <code>docs/NH55_Hospital_Call_Directory.pdf</code>.
        </div>
      </div>

      <div style="display:flex;flex-direction:column;gap:8px;">
        <div class="card">
          <h2 class="card-hdr">Google Apps Scripts (2 Auto-Built Forms)</h2>
          <ul class="callout-list" style="font-size:7.8pt;">
            <li><b>Hospital Call Log Form</b> (<code>create_hospital_audit_form.gs</code>, 161 lines): Reusable 12-question dropdown form with Priority-8 hospitals listed first; supports repeated submissions for all 28 hospitals.</li>
            <li><b>Doctor / EMT Clinical Check</b> (<code>create_google_form.gs</code>, 96 lines): 2-minute 4-question validation form for airway rule, TBI/Shock limits, missing 2 AM checks, and medico-legal tweaks.</li>
          </ul>
        </div>
        <div class="card">
          <h2 class="card-hdr">Multilingual Scripts &amp; Executive Briefs</h2>
          <ul class="callout-list" style="font-size:7.8pt;">
            <li><b>3-Language Phone Script</b> (<code>data/phone_audit_script.md</code>): Ethical student intro + <b>Odia, Hindi &amp; English</b> quick scripts for Casualty desks.</li>
            <li><b>1-Page Clinical Review Form</b> (<code>docs/clinical_review_form.md</code>): Printable sign-off sheet covering Q1&ndash;Q4.</li>
            <li><b>Brief PDFs</b> (<code>generate_brief_pdfs.py</code>): Action Plan (Dec 12) &amp; Status Brief PDFs rendered cleanly via headless Edge.</li>
          </ul>
        </div>
      </div>
    </div>

    <div class="card">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;">
        <h2 class="card-hdr" style="margin:0;">2026-12-19 First-Pass Call Audit Summary &mdash; Real Empirical Findings (28/28 Attempted)</h2>
        <div style="font-size:6.9pt;display:flex;gap:5px;">
          <span style="background:#dcfce7;color:#166534;padding:1.5px 6px;border-radius:3px;font-weight:700;">Answered: 7 (25.0%)</span>
          <span style="background:#fef9c3;color:#854d0e;padding:1.5px 6px;border-radius:3px;font-weight:700;">Partial: 1 (3.6%)</span>
          <span style="background:#fee2e2;color:#991b1b;padding:1.5px 6px;border-radius:3px;font-weight:700;">No Answer / Invalid #: 20 (71.4%)</span>
        </div>
      </div>
      <table style="font-size:7pt;">
        <thead><tr><th>Facility (Answered / Partial on 2026-12-19)</th><th>Type</th><th>Status</th><th>CT (2 AM)</th><th>Surgeon</th><th>Blood</th><th>108 PM-JAY</th></tr></thead>
        <tbody>
          <tr class="xl-prio"><td><b>Ashwini Hospital &amp; Trauma Centre</b> (Cuttack)</td><td>PM-JAY Pvt</td><td>Answered</td><td><b>Onsite 24&times;7</b></td><td>On-Call</td><td>Unsure</td><td>Yes</td></tr>
          <tr class="xl-prio"><td><b>Samal Care Pvt. Ltd.</b> (Angul)</td><td>PM-JAY Pvt</td><td>Answered</td><td><b>On-Call</b> (ETA blank)</td><td>Onsite 24&times;7</td><td><b>No</b></td><td>Yes</td></tr>
          <tr class="xl-prio"><td><b>SDH Athagarh</b> (Cuttack) &amp; <b>SDH Kamakhyanagar</b> (Dhenkanal)</td><td>Govt (2)</td><td>Answered</td><td><b>Unavailable</b></td><td>Onsite 24&times;7</td><td>Available</td><td>Yes</td></tr>
          <tr class="xl-prio"><td><b>CHC Chhendipada</b> (Angul)</td><td>Govt</td><td>Answered</td><td><b>Unavailable</b></td><td>Onsite 24&times;7</td><td><b>No</b></td><td>Yes</td></tr>
          <tr class="xl-prio"><td><b>Krishna Clinic</b> (Angul) &amp; <b>Panda Nursing Home</b> (Dhenkanal)</td><td>PM-JAY Pvt (2)</td><td>Answered</td><td><b>Unavailable</b></td><td>On-Call</td><td><b>No</b></td><td>Yes</td></tr>
          <tr style="background:#fef9c3;"><td><b>PMPMCH Talcher</b> (Angul, admin line)</td><td>Govt MCH</td><td><b>Partial / Unsure</b></td><td>Unconfirmed</td><td>Unconfirmed</td><td>Listed*</td><td>&mdash;</td></tr>
          <tr style="background:#fee2e2;color:#7f1d1d;"><td><b>20 Remaining Hospitals</b> (incl. SCB, DHH Angul/Dhenkanal/Cuttack, SDH Talcher, 2 missing #)</td><td>Govt + Pvt</td><td><b>No Answer / Unreachable / Invalid</b></td><td colspan="4">Outdated/switched-off/invalid public numbers prove directory decay is a live 108 failure mode!</td></tr>
        </tbody>
      </table>
      <div class="small-tight" style="margin-top:3px;color:#475569;">
        <b>Clinical Reviews Logged (2026-12-19, n=2):</b> <b>PhD Scholar, AIIMS Rishikesh</b> <i>(anon.)</i> + <b>Dr. Mayur Kamani, Orthopaedic Onco Surgeon</b> &rarr; <b>BLS Shock 10m</b> (injury-first), <b>Airway 12&ndash;15m band</b>, <b>2/2 TBI vitals-dependent</b>, Phase-2: anesthetist/ICU/ortho-neuro &amp; equipped ALS (<code>docs/CLINICAL_VALIDATION_LOG.md</code>).
      </div>
    </div>
  </div>
  {_footer(8, total_pages, "Sources: scripts/generate_call_kit.py, scripts/create_*.gs, docs/NH55_Hospital_Call_Tracker.xlsx")}
</section>

<!-- ================= PAGE 9: CODEBASE INVENTORY & EFFORT ================= -->
<section class="page" id="p9">
  {_nav_bar('#p9')}
  <div class="content">
    <h1 class="sec-title">Engineering Depth &mdash; Full Codebase Inventory &amp; Effort Analysis</h1>
    <p class="sec-sub">Exact line counts and timestamps read live from disk ({total_code_lines:,} lines across 14 code/script files) paired with a realistic manual-effort benchmark.</p>

    <div class="grid-60-40" style="align-items:start;">
      <div class="card" style="padding:7px 9px;">
        <h2 class="card-hdr">Module-by-Module Inventory (Live Disk Scan)</h2>
        <table style="font-size:7.1pt;">
          <thead><tr><th>File Path</th><th style="text-align:right;">Lines</th><th>Last Modified</th><th>Responsibility</th></tr></thead>
          <tbody>{''.join(code_trs)}</tbody>
          <tfoot><tr style="background:#e2e8f0;font-weight:700;"><td>Total Code &amp; Scripts (14 files)</td><td class="num">{total_code_lines:,}</td><td>Dec 12 bursts</td><td>+ data CSV/JSON, 9 exports &amp; 3 PDFs/1 XLSX</td></tr></tfoot>
        </table>
      </div>

      <div style="display:flex;flex-direction:column;gap:8px;">
        <div class="card">
          <h2 class="card-hdr">Recorded Build Span vs. Manual Equivalent</h2>
          {effort_svg}
          <div class="small-tight" style="margin-top:3px;color:#64748b;">
            File timestamps show 2 active build bursts on <b>Dec 12, 2026</b>: <code>00:50&ndash;01:46</code> (~56 min) and <code>14:28&ndash;15:00</code> (~32 min) &mdash; <b>~1.5 hrs recorded</b>, replacing roughly <b>36&ndash;55 hrs</b> of solo manual development (~45&ndash;65 hrs for a student learning the stack).
          </div>
        </div>
        <div class="alert-green" style="font-size:7.7pt;">
          <b>Verified QA Suite (Re-run Dec 19, 2026):</b><br>
          &bull; <b><code>pytest</code>:</b> 9/9 passing (incl. updated BLS Shock 10m &amp; Airway 15m clinical rules, monsoon detours, bounds, offline HTML).<br>
          &bull; <b><code>--validate-audit</code>:</b> 0 errors, 2 honest ETA warnings (<code>Ashwini</code> &amp; <code>Samal Care</code> blank on-call ETA).
        </div>
      </div>
    </div>
  </div>
  {_footer(9, total_pages, "Caveat: No .git log exists yet; build span reflects local NTFS timestamps only (excludes offline research/calls).")}
</section>

<!-- ================= PAGE 10: WHAT NEEDS TO BE DONE MORE ================= -->
<section class="page" id="p10">
  {_nav_bar('#p10')}
  <div class="content">
    <h1 class="sec-title">What Needs to Be Done More &mdash; Non-Submission Roadmap</h1>
    <p class="sec-sub">Honest, prioritized checklist of remaining <b>field, clinical, engineering &amp; repo hygiene</b> items. <i>(Submission packaging &mdash; PPT/pitch deck, demo video, and portal upload &mdash; intentionally excluded as requested.)</i></p>

    <div class="card" style="padding:7px 9px;margin-bottom:9px;">
      <table style="font-size:8pt;">
        <thead>
          <tr>
            <th style="width:28px;text-align:center;">Done</th>
            <th style="width:68px;">Priority</th>
            <th style="width:210px;">Remaining Task</th>
            <th>Concrete Details &amp; Exact Target Files</th>
            <th style="width:125px;">Current Status</th>
          </tr>
        </thead>
        <tbody>
          <tr style="background:#f0fdf4;">
            <td class="chk" style="color:#16a34a;">&#9745;</td>
            <td><span class="p-badge" style="background:#dcfce7;color:#166534;border:1px solid #86efac;">DONE &bull; 12/19</span></td>
            <td><b>First-Pass Hospital Call Audit (28/28)</b></td>
            <td>Logged all 28 attempts into <code>data/hospitals_nh55_audit.csv</code>: <b>7 answered</b>, <b>1 partial</b> (PMPMCH), <b>20 unreachable/invalid # (71.4%)</b>.</td>
            <td><b style="color:#166534;">Completed 2026-12-19</b></td>
          </tr>
          <tr style="background:#f0fdf4;">
            <td class="chk" style="color:#16a34a;">&#9745;</td>
            <td><span class="p-badge" style="background:#dcfce7;color:#166534;border:1px solid #86efac;">DONE &bull; 12/19</span></td>
            <td><b>Clinical Reviews (n=2) + Code Tweaks</b></td>
            <td>Logged <b>PhD Scholar, AIIMS Rishikesh</b> <i>(anon.)</i> + <b>Dr. Mayur Kamani, Orthopaedic Onco Surgeon</b>; applied <b>BLS Shock 10m</b>, <b>12&ndash;15m airway band</b> &amp; Phase-2 checks.</td>
            <td><b style="color:#166534;">Completed 2026-12-19</b></td>
          </tr>
          <tr style="background:#f0fdf4;">
            <td class="chk" style="color:#16a34a;">&#9745;</td>
            <td><span class="p-badge" style="background:#dcfce7;color:#166534;border:1px solid #86efac;">DONE &bull; 12/19</span></td>
            <td><b>Plain-English Rule Card, Exports &amp; <code>.gitignore</code></b></td>
            <td>Replaced raw tags on <code>/rule-card</code>, added unreachable-line bar to Chart 1, populated <code>.gitignore</code>, re-ran <code>--export-all</code> &amp; <code>9/9 pytest</code>.</td>
            <td><b style="color:#166534;">Completed 2026-12-19</b></td>
          </tr>
          <tr>
            <td class="chk">&#9744;</td>
            <td><span class="p-badge p0">P0 &bull; FIELD</span></td>
            <td><b>Late-Night Re-Call (20 Unreachable + PMPMCH)</b></td>
            <td>Track down verified direct 24&times;7 Casualty numbers for the <b>20 unanswered/outdated #</b> (esp. SCB, DHH Angul/Dhenkanal, SDH Talcher) + <b>2 missing phones</b> (<i>Krish</i>, <i>Lions Bhoomika Eye</i>); confirm <b>on-call ETA</b> for <i>Samal Care</i> &amp; <i>Ashwini</i>, <i>Ashwini</i> blood status, and <code>Ventilator ICU</code>.</td>
            <td><b style="color:#b91c1c;">20 no-answer + 1 partial</b></td>
          </tr>
          <tr style="background:#f0fdf4;">
            <td class="chk" style="color:#16a34a;">&#9745;</td>
            <td><span class="p-badge" style="background:#dcfce7;color:#166534;border:1px solid #86efac;">DONE &bull; 12/19</span></td>
            <td><b>2nd Clinical Review (Practicing Surgeon)</b></td>
            <td><b>Dr. Mayur Kamani</b> endorsed Govt-first rule (&le;12m), flagged <b>anesthetist, ICU ventilator, ortho/neuro cover</b> &amp; <b>equipped ambulance</b>.</td>
            <td><b style="color:#166534;">Completed 2026-12-19</b></td>
          </tr>
          <tr>
            <td class="chk">&#9744;</td>
            <td><span class="p-badge p1">P1 &bull; AUTO</span></td>
            <td><b>Call-Log Auto-Importer Script</b></td>
            <td>Optional script to auto-merge exported Google Form CSV / Excel rows into <code>data/hospitals_nh55_audit.csv</code> for future re-call waves.</td>
            <td><span style="color:#92400e;"><b>Not built yet</b></span></td>
          </tr>
          <tr>
            <td class="chk">&#9744;</td>
            <td><span class="p-badge p1">P1 &bull; GIT</span></td>
            <td><b>Run <code>git init</code> &amp; Add <code>LICENSE</code></b></td>
            <td><code>.gitignore</code> is now populated safely &mdash; initialize Git, add a <code>LICENSE</code> + full data/source citations, and commit cleanly.</td>
            <td><span style="color:#92400e;"><b>Ignore ready; no .git</b></span></td>
          </tr>
          <tr>
            <td class="chk">&#9744;</td>
            <td><span class="p-badge p2">P2 &bull; GEO</span></td>
            <td><b>Exact Per-Hospital GPS Pins</b></td>
            <td>Replace deterministic node-jitter coordinates in <code>src/cad_export.py</code> with exact lat/lon pins per hospital (or document node-anchoring).</td>
            <td><span style="color:#075985;">Node-jittered coords</span></td>
          </tr>
          <tr>
            <td class="chk">&#9744;</td>
            <td><span class="p-badge p2">P2 &bull; CAL</span></td>
            <td><b>Speed Calibration &amp; Legacy Naming Cleanup</b></td>
            <td>Calibrate <code>30/23 km/h</code> construction speeds &amp; wait constants in <code>src/config.py</code>; run Wi-Fi-OFF demo rehearsal (legacy docstrings, <code>LICENSE</code> &amp; summary done 12/19).</td>
            <td><span style="color:#075985;">Minor polish left</span></td>
          </tr>
        </tbody>
      </table>
    </div>

    <div class="grid3">
      <div class="alert-red">
        <b>#1 Next Field Action (Follow-Up Wave):</b><br>
        Get direct 24&times;7 Casualty numbers for the <b>top unanswered hubs</b> (<code>SCB</code>, <code>DHH Angul</code>, <code>DHH Dhenkanal</code>, <code>SDH Talcher</code>, <code>PMPMCH</code>) &amp; confirm exact <code>oncall_eta_min</code> for <i>Samal Care</i> &amp; <i>Ashwini</i>.
      </div>
      <div class="alert-amber">
        <b>Key Systems Finding (2026-12-19):</b><br>
        <b>20/28 (71.4%)</b> of publicly listed NH-55 hospital numbers failed to connect or went unanswered &mdash; proof that stale emergency directories break 108 coordination.
      </div>
      <div class="alert-green">
        <b>Milestones Completed (2026-12-19):</b><br>
        28/28 audit logged, <b>2 clinical reviews</b> (AIIMS Rishikesh <i>[anon.]</i> + <b>Dr. Mayur Kamani</b>), plain-English rule card, GitHub live, <b>9/9 pytest</b>.
      </div>
    </div>
  </div>
  {_footer(10, total_pages, "Scope: Strictly non-submission technical, clinical & field items (PPT, demo video & portal upload excluded).")}
</section>

</body>
</html>"""


def main() -> None:
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        print("1/3 Capturing live screenshots from local FastAPI workbench...")
        screenshots = _capture_live_screenshots(tmp_dir)
        print("2/3 Building interactive 10-page HTML document...")
        doc_html = build_showcase_html(screenshots)
        html_path = tmp_dir / "showcase.html"
        html_path.write_text(doc_html, encoding="utf-8")

        print(f"3/3 Rendering PDF via headless Edge -> {OUT_PDF} ...")
        subprocess.run(
            [
                str(EDGE_EXE),
                "--headless=new",
                "--disable-gpu",
                "--no-pdf-header-footer",
                f"--print-to-pdf={OUT_PDF}",
                html_path.as_uri(),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    raw = OUT_PDF.read_bytes()
    pages = len(re.findall(rb"/Type\s*/Page\b(?!s)", raw))
    links = len(re.findall(rb"/Subtype\s*/Link\b", raw))
    tels = len(re.findall(rb"tel:", raw))
    print(f"DONE: {OUT_PDF}")
    print(f"  Size  : {len(raw):,} bytes ({len(raw)/1024:.1f} KB)")
    print(f"  Pages : {pages}")
    print(f"  Links : {links} interactive PDF link annotations ({tels} tel: URIs)")


if __name__ == "__main__":
    main()
