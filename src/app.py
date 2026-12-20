"""FastAPI server and offline-capable interactive RakshakRoute-108 workbench."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse

from src.cad_export import (
    export_108_cad_csv,
    export_108_cad_geojson,
    render_laminated_rule_card_html,
)
from src.config import (
    AmbulanceTier,
    ClinicalState,
    DEFAULT_DRIVE_LIMITS,
    DEFAULT_POLICY,
    TimeOfDay,
    WeatherCondition,
)
from src.corridor_graph import CorridorGraph
from src.counterfactual import (
    evaluate_corridor_scenarios,
    load_blackspots,
    nearest_corridor_ambulance,
    sweep_fleet_depletion_pareto,
    sweep_theta_delta,
)
from src.hospital_audit import SensitivityMode, load_hospitals, summarize_audit_coverage
from src.optimizer import decide_dispatch

app = FastAPI(title="RakshakRoute-108 — NH-55 2 AM Trauma Capability Workbench", version="3.0.0")


def _load_state():
    return CorridorGraph(), load_hospitals(), load_blackspots()


@app.get("/api/health")
def health() -> dict[str, Any]:
    graph, hospitals, blackspots = _load_state()
    return {
        "status": "ok",
        "corridor": graph.corridor_name,
        "nodes": len(graph.nodes),
        "edges": len(graph.edges),
        "blackspots": len(blackspots),
        "audit_summary": summarize_audit_coverage(hospitals),
    }


@app.get("/api/corridor")
def get_corridor() -> dict[str, Any]:
    graph, hospitals, blackspots = _load_state()
    return {
        "corridor": graph.corridor_name,
        "nodes": list(graph.nodes.values()),
        "edges": graph.edges,
        "blackspots": blackspots,
        "audit_summary": summarize_audit_coverage(hospitals),
    }


@app.get("/api/decide")
def api_decide(
    crash_node: str = Query("BANARPAL"),
    clinical_state: ClinicalState = Query(ClinicalState.SEVERE_TBI),
    ambulance_tier: AmbulanceTier = Query(AmbulanceTier.ALS),
    time_of_day: TimeOfDay = Query(TimeOfDay.NIGHT_2AM),
    weather: WeatherCondition = Query(WeatherCondition.DRY),
    sensitivity: SensitivityMode = Query("baseline"),
    theta: float = Query(DEFAULT_POLICY.theta_capability, ge=0.2, le=0.95),
    delta_bls: float = Query(DEFAULT_POLICY.delta_extra_drive_bls_min, ge=5.0, le=60.0),
) -> dict[str, Any]:
    graph, hospitals, _ = _load_state()
    amb = nearest_corridor_ambulance(crash_node, ambulance_tier, graph, time_of_day, weather)
    policy = replace(
        DEFAULT_POLICY,
        theta_capability=theta,
        delta_extra_drive_bls_min=delta_bls,
        delta_extra_drive_als_min=delta_bls + 15.0,
    )
    return decide_dispatch(
        crash_node=crash_node,
        hospitals=hospitals,
        graph=graph,
        amb=amb,
        clinical_state=clinical_state,
        time_of_day=time_of_day,
        weather=weather,
        sensitivity=sensitivity,
        policy=policy,
        limits=DEFAULT_DRIVE_LIMITS,
    )


@app.get("/api/evaluate")
def api_evaluate(
    sensitivity: SensitivityMode = Query("baseline"),
    theta: float = Query(DEFAULT_POLICY.theta_capability, ge=0.2, le=0.95),
    delta_bls: float = Query(DEFAULT_POLICY.delta_extra_drive_bls_min, ge=5.0, le=60.0),
) -> dict[str, Any]:
    graph, hospitals, _ = _load_state()
    policy = replace(
        DEFAULT_POLICY,
        theta_capability=theta,
        delta_extra_drive_bls_min=delta_bls,
        delta_extra_drive_als_min=delta_bls + 15.0,
    )
    summary = evaluate_corridor_scenarios(hospitals=hospitals, graph=graph, policy=policy, sensitivity=sensitivity)
    summary.pop("records", None)
    summary["fleet_pareto"] = sweep_fleet_depletion_pareto(hospitals=hospitals, graph=graph, theta=theta)
    summary["pareto_sweep"] = sweep_theta_delta(hospitals=hospitals, graph=graph)
    return summary


@app.get("/api/export/cad.geojson")
def api_export_geojson() -> JSONResponse:
    graph, hospitals, _ = _load_state()
    payload = export_108_cad_geojson(hospitals, graph, DEFAULT_POLICY)
    return JSONResponse(
        content=payload,
        headers={"Content-Disposition": "attachment; filename=nh55_nightcap_cad.geojson"},
    )


@app.get("/api/export/cad.csv")
def api_export_csv() -> PlainTextResponse:
    _, hospitals, _ = _load_state()
    csv_text = export_108_cad_csv(hospitals, DEFAULT_POLICY)
    return PlainTextResponse(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=nh55_nightcap_cad.csv"},
    )


@app.get("/rule-card", response_class=HTMLResponse)
def rule_card() -> HTMLResponse:
    graph, hospitals, _ = _load_state()
    html = render_laminated_rule_card_html(hospitals, graph, DEFAULT_POLICY, DEFAULT_DRIVE_LIMITS)
    return HTMLResponse(content=html)


FAVICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <rect width="64" height="64" rx="14" fill="#0f172a"/>
  <path d="M32 7 L51 15 V31 C51 44 42.5 53.5 32 57 C21.5 53.5 13 44 13 31 V15 Z" fill="#0284c7" stroke="#38bdf8" stroke-width="2.5"/>
  <rect x="28" y="19" width="8" height="22" rx="2" fill="#ffffff"/>
  <rect x="21" y="26" width="22" height="8" rx="2" fill="#ffffff"/>
  <circle cx="48" cy="48" r="7" fill="#22c55e" stroke="#0f172a" stroke-width="2"/>
</svg>"""


@app.get("/favicon.svg", include_in_schema=False)
@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> HTMLResponse:
    return HTMLResponse(content=FAVICON_SVG, media_type="image/svg+xml")


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    return HTMLResponse(content=WORKBENCH_HTML)


WORKBENCH_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>RakshakRoute-108 — NH-55 2 AM Trauma Capability Workbench</title>
<link rel="icon" type="image/svg+xml" href="/favicon.svg">
<script>
  (function() {
    try {
      if (localStorage.getItem('rr108_theme') === 'light') {
        document.documentElement.setAttribute('data-theme', 'light');
      }
    } catch (e) {}
  })();
</script>
<style>
  :root {
    --bg:#0b1220; --header-bg:#0f172a; --card:#131c2e; --subcard:#0f172a; --input-bg:#0f172a;
    --btn-bg:#1e293b; --btn-hover:#334155; --border:#24324b; --text:#e2e8f0; --muted:#cbd5e1;
    --red:#ef4444; --green:#22c55e; --amber:#f59e0b; --blue:#38bdf8;
    --tag-red-bg:rgba(239,68,68,.20); --tag-red-fg:#fca5a5;
    --tag-green-bg:rgba(34,197,94,.20); --tag-green-fg:#86efac;
    --tag-amber-bg:rgba(245,158,11,.20); --tag-amber-fg:#fde047;
    --note-bg:rgba(245,158,11,.12); --note-border:rgba(245,158,11,.45); --note-fg:#fef08a;
    --svg-bg:#09101d; --svg-edge:#475569; --svg-constr:#94a3b8; --svg-flood:#b91c1c;
    --svg-nearest:#ef4444; --svg-win:#22c55e; --svg-leader:#475569; --svg-node:#94a3b8;
    --svg-hub:#38bdf8; --svg-blackspot:#f59e0b; --svg-node-stroke:#0f172a; --svg-label:#e2e8f0;
  }
  [data-theme="light"] {
    --bg:#f8fafc; --header-bg:#ffffff; --card:#ffffff; --subcard:#f8fafc; --input-bg:#ffffff;
    --btn-bg:#f1f5f9; --btn-hover:#e2e8f0; --border:#cbd5e1; --text:#0f172a; --muted:#475569;
    --red:#dc2626; --green:#16a34a; --amber:#d97706; --blue:#0369a1;
    --tag-red-bg:#fee2e2; --tag-red-fg:#991b1b;
    --tag-green-bg:#dcfce7; --tag-green-fg:#166534;
    --tag-amber-bg:#fef3c7; --tag-amber-fg:#92400e;
    --note-bg:#fffbeb; --note-border:#fcd34d; --note-fg:#78350f;
    --svg-bg:#f1f5f9; --svg-edge:#94a3b8; --svg-constr:#64748b; --svg-flood:#991b1b;
    --svg-nearest:#dc2626; --svg-win:#16a34a; --svg-leader:#94a3b8; --svg-node:#64748b;
    --svg-hub:#0284c7; --svg-blackspot:#d97706; --svg-node-stroke:#ffffff; --svg-label:#0f172a;
  }
  * { box-sizing:border-box; }
  body { margin:0; font-family:Inter,system-ui,Arial,sans-serif; background:var(--bg); color:var(--text); }
  header { padding:14px 20px; border-bottom:1px solid var(--border); display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px; background:var(--header-bg); }
  header h1 { margin:0; font-size:18px; }
  .sub { color:var(--muted); font-size:12px; }
  .btns { display:flex; align-items:center; flex-wrap:wrap; gap:8px; }
  .btns a, .btns button { display:inline-block; padding:7px 11px; border-radius:6px; text-decoration:none; font-size:12px; font-weight:600; font-family:inherit; background:var(--btn-bg); color:var(--text); border:1px solid var(--border); cursor:pointer; }
  .btns a:hover, .btns button:hover { background:var(--btn-hover); }
  .btns a.primary { background:#0284c7; border-color:#0284c7; color:#fff; }
  .btns a.primary:hover { background:#0369a1; }
  .wrap { display:grid; grid-template-columns:320px 1fr; gap:14px; padding:14px; max-width:1440px; margin:0 auto; }
  @media(max-width:960px){ .wrap{ grid-template-columns:1fr; } }
  .panel { background:var(--card); border:1px solid var(--border); border-radius:10px; padding:14px; }
  .panel h2 { margin:0 0 10px 0; font-size:14px; text-transform:uppercase; letter-spacing:0.04em; color:var(--blue); }
  label { display:block; font-size:12px; color:var(--muted); margin:9px 0 4px; }
  select, input[type=range] { width:100%; padding:7px; border-radius:6px; border:1px solid var(--border); background:var(--input-bg); color:var(--text); }
  .grid2 { display:grid; grid-template-columns:1fr 1fr; gap:12px; margin-bottom:12px; }
  .card { background:var(--subcard); border:1.5px solid var(--border); border-radius:8px; padding:12px; }
  .card.trap { border-color:var(--red); }
  .card.win { border-color:var(--green); }
  .card.fallback { border-color:var(--amber); }
  .tag { display:inline-block; padding:2px 7px; border-radius:4px; font-size:11px; font-weight:700; margin-bottom:6px; }
  .tag.red { background:var(--tag-red-bg); color:var(--tag-red-fg); }
  .tag.green { background:var(--tag-green-bg); color:var(--tag-green-fg); }
  .tag.amber { background:var(--tag-amber-bg); color:var(--tag-amber-fg); }
  .kpi { font-size:22px; font-weight:700; margin:4px 0; }
  svg { width:100%; height:310px; background:var(--svg-bg); border:1px solid var(--border); border-radius:8px; margin-bottom:12px; }
  table { width:100%; border-collapse:collapse; font-size:12px; }
  th, td { border-bottom:1px solid var(--border); padding:6px 8px; text-align:left; }
  th { color:var(--muted); font-weight:600; }
  .note { background:var(--note-bg); border:1px solid var(--note-border); padding:8px 10px; border-radius:6px; font-size:12px; margin-top:8px; color:var(--note-fg); }
</style>
</head>
<body>
<header>
  <div>
    <h1>RakshakRoute-108 — NH-55 (Cuttack–Dhenkanal–Angul–Talcher) Trauma Dispatch Workbench</h1>
    <div class="sub" id="auditBanner">Loading corridor audit metadata...</div>
  </div>
  <div class="btns">
    <button id="themeToggle" type="button">Light Mode</button>
    <a href="/api/export/cad.geojson">Export 108 CAD GeoJSON</a>
    <a href="/api/export/cad.csv">Export 108 CAD CSV</a>
    <a class="primary" href="/rule-card" target="_blank">1-Page EMT Rule Card</a>
  </div>
</header>

<div class="wrap">
  <div class="panel">
    <h2>On-Scene EMT + ERCP Inputs</h2>
    <label>Crash Location (NH-55 Black Spot)</label>
    <select id="crashNode"></select>

    <label>EMT Vitals / Clinical Gate</label>
    <select id="clinicalState">
      <option value="SEVERE_TBI">Severe TBI (GCS &le; 13, Patent Airway)</option>
      <option value="HEMORRHAGIC_SHOCK">Hemorrhagic Shock (SBP &lt; 90, Patent Airway)</option>
      <option value="AIRWAY_UNSTABLE">Airway Compromised / Imminent Arrest</option>
      <option value="MINOR">Minor / Stable Vitals</option>
    </select>

    <label>Dispatched 108 Ambulance Tier</label>
    <select id="ambTier">
      <option value="ALS">ALS (411 Fleet — Advanced Airway/IV)</option>
      <option value="BLS">BLS (449 Fleet — Basic Support)</option>
    </select>

    <label>Time of Day</label>
    <select id="timeOfDay">
      <option value="NIGHT_2AM">Night (2:00 AM Audit Profile)</option>
      <option value="DAY">Daytime (2:00 PM)</option>
    </select>

    <label>Road / Monsoon Condition</label>
    <select id="weather">
      <option value="DRY">Dry (w/ NH-55 Construction Delays)</option>
      <option value="MONSOON_RAIN">Heavy Monsoon Rain (0.65x Speed)</option>
      <option value="MONSOON_CUTOFF">Monsoon Waterlogging Cutoff (Haldiabahal/Meramandali)</option>
    </select>

    <label>Audit Missingness Sensitivity</label>
    <select id="sensitivity">
      <option value="baseline">Baseline (Layer-1 Prior + Verified Calls)</option>
      <option value="pessimistic">Pessimistic (Unanswered/Refused = 0.0)</option>
      <option value="optimistic">Optimistic (Unanswered/Refused = 1.0)</option>
    </select>

    <label>Capability Threshold &theta;: <b id="thetaVal">0.65</b></label>
    <input type="range" id="theta" min="0.35" max="0.90" step="0.05" value="0.65">

    <label>BLS Extra Drive Limit &delta;: <b id="deltaVal">25</b> min</label>
    <input type="range" id="deltaBls" min="10" max="45" step="5" value="25">

    <div class="note" id="auditPendingNote"></div>
  </div>

  <div class="panel">
    <h2>Live Corridor Graph & Route Comparison</h2>
    <svg id="mapSvg" viewBox="0 0 900 310"></svg>

    <div class="grid2" id="comparisonCards"></div>
    <div class="note" id="ruleReasonBox" style="margin-bottom:12px;"></div>

    <h2>Top Ranked Trauma Destinations (Equations 1–3)</h2>
    <table>
      <thead>
        <tr>
          <th>Facility</th><th>Ownership / Policy</th><th>2 AM Cap.</th><th>Drive</th><th>Expected Def.</th><th>P(&gt;60m)</th><th>Return Outage</th>
        </tr>
      </thead>
      <tbody id="rankBody"></tbody>
    </table>

    <h2 style="margin-top:16px;">Corridor Counterfactual Summary & Honest Loss Cases</h2>
    <div id="evalBox" class="sub">Loading corridor benchmark...</div>
  </div>
</div>

<script>
let corridorData = null;

async function init() {
  const res = await fetch('/api/corridor');
  corridorData = await res.json();
  const sel = document.getElementById('crashNode');
  corridorData.blackspots.forEach(bs => {
    const opt = document.createElement('option');
    opt.value = bs.node_id;
    opt.textContent = `${bs.name} (${bs.district})`;
    sel.appendChild(opt);
  });
  sel.value = 'BANARPAL';
  const a = corridorData.audit_summary;
  document.getElementById('auditBanner').textContent =
    `Audit 2026-12-19 | Facilities: ${a.total_facilities} | Answered: ${a.night_audited_count} | No Answer/Invalid #: ${a.no_answer_or_refused_count} | Partial: ${a.pending_audit_count} | PM-JAY Private Sites: ${a.pmjay_private_transfer_ban_count}`;
  document.getElementById('auditPendingNote').textContent =
    `2026-12-19 audit: ${a.night_audited_count}/${a.total_facilities} answered, ${a.no_answer_or_refused_count} unreachable/invalid public # (71.4% non-response), ${a.pending_audit_count} partial (admin line). Unanswered rows use Layer-1 priors in Baseline and strict [0, 1] bounds in Sensitivity.`;

  ['crashNode','clinicalState','ambTier','timeOfDay','weather','sensitivity','theta','deltaBls'].forEach(id => {
    document.getElementById(id).addEventListener('change', updateAll);
  });
  document.getElementById('theta').addEventListener('input', e => document.getElementById('thetaVal').textContent = e.target.value);
  document.getElementById('deltaBls').addEventListener('input', e => document.getElementById('deltaVal').textContent = e.target.value);
  const themeBtn = document.getElementById('themeToggle');
  function syncThemeLabel() {
    const isLight = document.documentElement.getAttribute('data-theme') === 'light';
    themeBtn.textContent = isLight ? 'Dark Mode' : 'Light Mode';
  }
  syncThemeLabel();
  themeBtn.addEventListener('click', () => {
    const isLight = document.documentElement.getAttribute('data-theme') === 'light';
    const next = isLight ? 'dark' : 'light';
    if (next === 'light') {
      document.documentElement.setAttribute('data-theme', 'light');
    } else {
      document.documentElement.removeAttribute('data-theme');
    }
    try { localStorage.setItem('rr108_theme', next); } catch (e) {}
    syncThemeLabel();
  });

  await updateAll();
}

function project(lat, lon) {
  const lats = corridorData.nodes.map(n => n.lat);
  const lons = corridorData.nodes.map(n => n.lon);
  const minLat = Math.min(...lats) - 0.04, maxLat = Math.max(...lats) + 0.04;
  const minLon = Math.min(...lons) - 0.06, maxLon = Math.max(...lons) + 0.06;
  const x = ((lon - minLon) / (maxLon - minLon)) * 820 + 40;
  const y = 275 - ((lat - minLat) / (maxLat - minLat)) * 235;
  return [x, y];
}

function drawMap(decision) {
  const svg = document.getElementById('mapSvg');
  const nodeMap = Object.fromEntries(corridorData.nodes.map(n => [n.id, n]));
  const nearestEdges = new Set();
  const winEdges = new Set();
  const addPath = (p, s) => { for(let i=0;i<p.length-1;i++){ s.add(`${p[i]}-${p[i+1]}`); s.add(`${p[i+1]}-${p[i]}`); } };
  addPath(decision.nearest_default.path, nearestEdges);
  addPath(decision.nightcap_choice.path, winEdges);

  let html = '';
  corridorData.edges.forEach(e => {
    const [x1,y1] = project(nodeMap[e.u].lat, nodeMap[e.u].lon);
    const [x2,y2] = project(nodeMap[e.v].lat, nodeMap[e.v].lon);
    const key = `${e.u}-${e.v}`;
    let stroke = 'var(--svg-edge)', width = 2.5, dash = '';
    if (e.segment_type === 'construction_zone') { dash = '6,4'; stroke = 'var(--svg-constr)'; }
    if (e.monsoon_flood_risk && document.getElementById('weather').value === 'MONSOON_CUTOFF') { stroke = 'var(--svg-flood)'; dash = '3,3'; }
    if (nearestEdges.has(key)) { stroke = 'var(--svg-nearest)'; width = 4.5; }
    if (winEdges.has(key)) { stroke = 'var(--svg-win)'; width = 5; dash = ''; }
    html += `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${stroke}" stroke-width="${width}" stroke-dasharray="${dash}" />`;
  });

  const labelOffsets = {
    SCB_CUTTACK: [0, 17, 'middle'],
    MANGULI: [6, -11, 'start'],
    KAPURSINGH: [14, -12, 'start'],
    RADHAKISHOREPUR: [4, -22, 'middle'],
    KHUNTUNI: [-6, 18, 'end'],
    ATHAGARH: [0, 17, 'middle'],
    DHENKANAL: [10, -11, 'start'],
    KAMAKHYANAGAR: [0, -11, 'middle'],
    ODAPADA: [0, -12, 'middle'],
    HALDIABAHAL: [8, 18, 'start'],
    KHARAKPRASAD: [-6, -15, 'middle'],
    MERAMANDALI: [-8, 18, 'end'],
    HINDOL: [0, 17, 'middle'],
    BANARPAL: [8, 18, 'start'],
    TALCHER_MCH: [0, -11, 'middle'],
    NALCO: [4, -13, 'middle'],
    ANGUL: [-8, 18, 'end'],
    CHHENDIPADA: [0, 17, 'middle'],
  };

  corridorData.nodes.forEach(n => {
    const [x,y] = project(n.lat, n.lon);
    let fill = 'var(--svg-node)', r = 5;
    if (n.kind === 'hospital_hub') { fill = 'var(--svg-hub)'; r = 7; }
    if (n.kind === 'blackspot') { fill = 'var(--svg-blackspot)'; r = 5.5; }
    if (n.id === decision.crash_node) { fill = 'var(--svg-nearest)'; r = 9; }
    if (n.id === decision.nightcap_choice.node_id) { fill = 'var(--svg-win)'; r = 9; }
    const [dx, dy, anchor] = labelOffsets[n.id] || [0, -11, 'middle'];
    html += `<line x1="${x}" y1="${y}" x2="${x + dx*0.6}" y2="${y + (dy > 0 ? dy - 8 : dy + 4)}" stroke="var(--svg-leader)" stroke-width="1"/>`;
    html += `<circle cx="${x}" cy="${y}" r="${r}" fill="${fill}" stroke="var(--svg-node-stroke)" stroke-width="1.5"/>`;
    html += `<text x="${x + dx}" y="${y + dy}" font-size="9.5" fill="var(--svg-label)" text-anchor="${anchor}">${n.id}</text>`;
  });
  svg.innerHTML = html;
}

async function updateAll() {
  const q = new URLSearchParams({
    crash_node: document.getElementById('crashNode').value,
    clinical_state: document.getElementById('clinicalState').value,
    ambulance_tier: document.getElementById('ambTier').value,
    time_of_day: document.getElementById('timeOfDay').value,
    weather: document.getElementById('weather').value,
    sensitivity: document.getElementById('sensitivity').value,
    theta: document.getElementById('theta').value,
    delta_bls: document.getElementById('deltaBls').value,
  });
  const [decRes, evRes] = await Promise.all([fetch(`/api/decide?${q}`), fetch(`/api/evaluate?${q}`)]);
  const d = await decRes.json();
  const ev = await evRes.json();
  drawMap(d);

  const n = d.nearest_default, w = d.nightcap_choice;
  const distLabel = r => r.distance_km === 0 ? 'local spur' : `${r.distance_km} km`;
  const banAlert = n.transfer_ban_locked && n.p_capable < parseFloat(document.getElementById('theta').value);
  const isFallbackOrLoss = d.decision_code.includes('FALLBACK') || d.expected_minutes_saved < 0;
  const ncCardCls = isFallbackOrLoss ? 'fallback' : 'win';
  const ncTagCls = isFallbackOrLoss ? 'amber' : 'green';
  const ncDeltaColor = isFallbackOrLoss ? 'var(--tag-amber-fg)' : 'var(--tag-green-fg)';

  document.getElementById('comparisonCards').innerHTML = `
    <div class="card trap">
      <span class="tag red">DEFAULT NEAREST-PIN (${n.trap_type})</span>
      <div><b>${n.name}</b></div>
      <div class="kpi">${n.expected_definitive_min} min <small style="font-size:12px;color:var(--muted);">Expected Def. Care</small></div>
      <div class="sub">Drive: ${n.drive_min} min (${distLabel(n)}) | 2 AM Cap: ${n.p_capable} | P(&gt;60m): ${n.p_gt_60m}</div>
      ${banAlert ? '<div class="tag red" style="margin-top:6px;">ODISHA 108 TRANSFER-BAN TRAP (One-way drop-off!)</div>' : ''}
    </div>
    <div class="card ${ncCardCls}">
      <span class="tag ${ncTagCls}">RAKSHAKROUTE-108 (${d.decision_code})</span>
      <div><b>${w.name}</b></div>
      <div class="kpi">${w.expected_definitive_min} min <small style="font-size:12px;color:${ncDeltaColor};">(${d.expected_minutes_saved >= 0 ? 'Saves ' + d.expected_minutes_saved : 'Adds ' + Math.abs(d.expected_minutes_saved)} min)</small></div>
      <div class="sub">Drive: ${w.drive_min} min (${distLabel(w)}) | 2 AM Cap: ${w.p_capable} | P(&gt;60m): ${w.p_gt_60m}</div>
      ${w.fleet_depletion_warning ? `<div class="tag amber" style="margin-top:6px;">FLEET OUTAGE WARNING: ${w.out_of_service_min} min round-trip</div>` : ''}
    </div>`;

  document.getElementById('ruleReasonBox').textContent =
    `[${d.ambulance.id} | ${d.ambulance.tier} max drive = ${d.ambulance.max_drive_limit_min}m] ${d.rule_reason}` +
    (d.cad_hygiene_excluded_non_trauma.length ? ` | CAD Hygiene Pre-Filter excluded ${d.cad_hygiene_excluded_non_trauma.length} non-trauma eye clinics.` : '');

  document.getElementById('rankBody').innerHTML = d.ranked_candidates.map(r => `
    <tr>
      <td><b>${r.name}</b></td>
      <td>${r.ownership}${r.transfer_ban_locked ? ' (108 Ban)' : ''}</td>
      <td>${r.p_capable} (${r.night_audit_status}${r.audit_line_limitation ? ' / admin-line' : ''})</td>
      <td>${r.drive_min}m</td>
      <td><b>${r.expected_definitive_min}m</b></td>
      <td>${r.p_gt_60m}</td>
      <td>${r.out_of_service_min}m${r.fleet_depletion_warning ? ' [HIGH]' : ''}</td>
    </tr>`).join('');

  const dry = ev.tier3_affected_dry_night, rain = ev.tier3_affected_monsoon_rain, cut = ev.tier3_affected_monsoon_cutoff;
  document.getElementById('evalBox').innerHTML = `
    <div><b>Affected Tier-3 Dry Night:</b> Base ${dry.mean_base_min}m &rarr; NC ${dry.mean_nightcap_min}m (Saved ${dry.mean_min_saved}m mean / ${dry.median_min_saved}m median) |
    <b>Rain:</b> ${rain.mean_base_min}m &rarr; ${rain.mean_nightcap_min}m |
    <b>Flood Cutoff:</b> ${cut.mean_base_min}m &rarr; ${cut.mean_nightcap_min}m |
    <b>Private Transfer-Ban Traps Avoided:</b> ${ev.private_transfer_ban_traps_avoided}/${ev.total_scenarios} |
    <b>Fleet &gt;120m:</b> Base ${ev.baseline_fleet_depletion_alert_pct}% &rarr; NC ${ev.fleet_depletion_alert_pct}% (${ev.delta_fleet_depletion_pct >= 0 ? '+' : ''}${ev.delta_fleet_depletion_pct}%) |
    <b>D1 Wins / D2 Loss-Neutral:</b> ${ev.policy_fallback_wins_count} / ${ev.loss_or_fallback_cases_count}</div>
    <div style="margin-top:6px;"><i>${ev.mortality_literature_note}</i></div>`;
}

init();
</script>
</body>
</html>"""
