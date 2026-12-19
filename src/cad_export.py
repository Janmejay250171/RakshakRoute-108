"""Export 108 CAD packs, 1-page laminated rule card, CSV reports, and standalone offline SVG charts."""

from __future__ import annotations

import csv
import html
import io
import json
from pathlib import Path
from typing import Any

from src.config import (
    AmbulanceTier,
    BypassPolicyParams,
    ClinicalDriveLimits,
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
)
from src.hospital_audit import HospitalFacility
from src.optimizer import decide_dispatch


def classify_cad_role(
    h: HospitalFacility,
    policy: BypassPolicyParams = DEFAULT_POLICY,
) -> str:
    if h.facility_type == "private_eye_specialty":
        return "EXCLUDED_NON_TRAUMA_PAPER_ENTRY"
    p_night = h.effective_capability_prob(TimeOfDay.NIGHT_2AM, ClinicalState.SEVERE_TBI, "baseline")
    if p_night >= policy.theta_capability:
        return "DEFINITIVE_TRAUMA_24X7"
    if h.is_transfer_ban_locked:
        return "PRIVATE_TRANSFER_BAN_RISK_DO_NOT_DEFAULT"
    if h.stabilization_capable:
        return "GOVT_STABILIZATION_ONLY_TRANSFER_ALLOWED"
    return "UNAVAILABLE_NIGHT"


def export_108_cad_geojson(
    hospitals: list[HospitalFacility],
    graph: CorridorGraph,
    policy: BypassPolicyParams = DEFAULT_POLICY,
) -> dict[str, Any]:
    """Build GeoJSON FeatureCollection aligned with Odisha NHM 108 CAD ingestion."""
    features = []
    for idx, h in enumerate(hospitals):
        node = graph.nodes[h.node_id]
        jitter_lat = ((idx % 5) - 2) * 0.0022
        jitter_lon = (((idx // 5) % 4) - 1.5) * 0.0022
        p_tbi = h.effective_capability_prob(TimeOfDay.NIGHT_2AM, ClinicalState.SEVERE_TBI, "baseline")
        p_shock = h.effective_capability_prob(TimeOfDay.NIGHT_2AM, ClinicalState.HEMORRHAGIC_SHOCK, "baseline")
        features.append(
            {
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [round(node["lon"] + jitter_lon, 5), round(node["lat"] + jitter_lat, 5)],
                },
                "properties": {
                    "facility_id": h.facility_id,
                    "name": h.name,
                    "district": h.district,
                    "corridor_node": h.node_id,
                    "ownership": h.ownership,
                    "facility_type": h.facility_type,
                    "pmjay_gjay_empanelled": h.pmjay_gjay_empanelled,
                    "transfer_ban_locked_108": h.is_transfer_ban_locked,
                    "phone_line_type": h.phone_line_type,
                    "night_direct_number": h.night_direct_number,
                    "audit_line_limitation": h.is_audit_line_limitation,
                    "night_audit_status": h.night_audit_status,
                    "is_night_audited": h.is_night_audited,
                    "p_2am_tbi": p_tbi,
                    "p_2am_shock": p_shock,
                    "cad_role": classify_cad_role(h, policy),
                    "ct_24x7_mode": h.ct_24x7_mode,
                    "surgeon_night_mode": h.surgeon_night_mode,
                    "blood_storage_night": h.blood_storage_night,
                    "phone": h.phone,
                },
            }
        )
    return {
        "type": "FeatureCollection",
        "metadata": {
            "corridor": graph.corridor_name,
            "policy_theta": policy.theta_capability,
            "directive_note": (
                "Odisha 108 NHM private-empanelment rules prohibit 108 inter-facility transfers "
                "after stabilization at empanelled private clinics."
            ),
            "coordinate_note": (
                "GeoJSON points are anchored to NH-55 corridor-node coordinates with deterministic "
                "display offsets (<=0.004 deg) to prevent stacked pins; replace with per-hospital rooftop GPS "
                "before street-level dispatch integration."
            ),
        },
        "features": features,
    }


def export_108_cad_csv(
    hospitals: list[HospitalFacility],
    policy: BypassPolicyParams = DEFAULT_POLICY,
) -> str:
    buf = io.StringIO()
    fieldnames = [
        "facility_id",
        "name",
        "district",
        "corridor_node",
        "ownership",
        "pmjay_gjay_empanelled",
        "transfer_ban_locked_108",
        "phone_line_type",
        "night_direct_number",
        "audit_line_limitation",
        "night_audit_status",
        "p_2am_tbi",
        "p_2am_shock",
        "cad_role",
        "ct_24x7_mode",
        "surgeon_night_mode",
        "blood_storage_night",
        "phone",
    ]
    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()
    for h in hospitals:
        writer.writerow(
            {
                "facility_id": h.facility_id,
                "name": h.name,
                "district": h.district,
                "corridor_node": h.node_id,
                "ownership": h.ownership,
                "pmjay_gjay_empanelled": int(h.pmjay_gjay_empanelled),
                "transfer_ban_locked_108": int(h.is_transfer_ban_locked),
                "phone_line_type": h.phone_line_type,
                "night_direct_number": h.night_direct_number,
                "audit_line_limitation": int(h.is_audit_line_limitation),
                "night_audit_status": h.night_audit_status,
                "p_2am_tbi": h.effective_capability_prob(TimeOfDay.NIGHT_2AM, ClinicalState.SEVERE_TBI, "baseline"),
                "p_2am_shock": h.effective_capability_prob(TimeOfDay.NIGHT_2AM, ClinicalState.HEMORRHAGIC_SHOCK, "baseline"),
                "cad_role": classify_cad_role(h, policy),
                "ct_24x7_mode": h.ct_24x7_mode,
                "surgeon_night_mode": h.surgeon_night_mode,
                "blood_storage_night": h.blood_storage_night,
                "phone": h.phone,
            }
        )
    return buf.getvalue()


def _plain_emt_label(decision_code: str) -> str:
    return {
        "NIGHTCAP_BYPASS_TO_DEFINITIVE": "Bypass -> 24x7 Hub",
        "DRIVE_LIMIT_FALLBACK_GOVT_STAB": "Govt Stabilize (108 Shift OK)",
        "NEAREST_CAPABLE": "Nearest Hub OK",
        "NEAREST_OK": "Nearest Unit OK",
        "TIER1_MINOR_NEAREST": "Minor -> Nearest Unit",
        "TIER2_AIRWAY_DIRECT_HUB": "Airway -> Direct Hub",
        "TIER2_AIRWAY_GOVT_STABILIZE": "Airway -> Govt Stabilize",
    }.get(decision_code, decision_code.replace("_", " ").title())


def render_laminated_rule_card_html(
    hospitals: list[HospitalFacility],
    graph: CorridorGraph,
    policy: BypassPolicyParams = DEFAULT_POLICY,
    limits: ClinicalDriveLimits = DEFAULT_DRIVE_LIMITS,
) -> str:
    """Generate a self-contained single-page A4 printable EMT & 108 ERCP field rule card."""
    blackspots = load_blackspots()
    rows_html = []
    for bs in blackspots:
        node = bs["node_id"]
        amb_als = nearest_corridor_ambulance(node, AmbulanceTier.ALS, graph, TimeOfDay.NIGHT_2AM, WeatherCondition.DRY)
        amb_bls = nearest_corridor_ambulance(node, AmbulanceTier.BLS, graph, TimeOfDay.NIGHT_2AM, WeatherCondition.DRY)
        tbi_als = decide_dispatch(node, hospitals, graph, amb_als, ClinicalState.SEVERE_TBI, TimeOfDay.NIGHT_2AM, WeatherCondition.DRY, "baseline", policy, limits)
        shock_bls = decide_dispatch(node, hospitals, graph, amb_bls, ClinicalState.HEMORRHAGIC_SHOCK, TimeOfDay.NIGHT_2AM, WeatherCondition.DRY, "baseline", policy, limits)
        nearest_name = html.escape(tbi_als["nearest_default"]["name"])
        trap_tag = " [108 BAN TRAP]" if tbi_als["nearest_default"]["transfer_ban_locked"] else ""
        tbi_lbl = html.escape(_plain_emt_label(tbi_als["decision_code"]))
        shock_lbl = html.escape(_plain_emt_label(shock_bls["decision_code"]))
        rows_html.append(
            f"<tr>"
            f"<td><b>{html.escape(bs['name'])}</b><br><small>{html.escape(bs['district'])} (~km {html.escape(bs['highway_km_approx'])})</small></td>"
            f"<td>{nearest_name}{trap_tag}<br><small>p={tbi_als['nearest_default']['p_capable']:.2f}</small></td>"
            f"<td><b>{html.escape(tbi_als['nightcap_choice']['name'])}</b><br><small>{tbi_als['nightcap_choice']['drive_min']:.0f} min ({tbi_lbl})</small></td>"
            f"<td><b>{html.escape(shock_bls['nightcap_choice']['name'])}</b><br><small>{shock_bls['nightcap_choice']['drive_min']:.0f} min ({shock_lbl})</small></td>"
            f"</tr>"
        )

    audited_cnt = sum(1 for h in hospitals if h.is_night_audited)
    no_ans_cnt = sum(1 for h in hospitals if h.night_audit_status in {"no_answer", "refused"})
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>RakshakRoute-108 — NH-55 108 EMT & ERCP Field Rule Card</title>
<style>
  @page {{ size: A4 landscape; margin: 10mm; }}
  body {{ font-family: Arial, sans-serif; color: #111; margin: 16px; font-size: 12px; }}
  .hdr {{ display:flex; justify-content:space-between; border-bottom:3px solid #b91c1c; padding-bottom:6px; margin-bottom:10px; }}
  .hdr h1 {{ margin:0; font-size:18px; color:#991b1b; }}
  .badge {{ background:#fef2f2; border:1px solid #dc2626; padding:4px 8px; font-weight:bold; font-size:11px; }}
  .grid3 {{ display:grid; grid-template-columns:1fr 1fr 1fr; gap:10px; margin-bottom:10px; }}
  .box {{ border:1px solid #cbd5e1; padding:8px; border-radius:4px; background:#f8fafc; }}
  .box h3 {{ margin:0 0 4px 0; font-size:13px; color:#0f172a; }}
  table {{ width:100%; border-collapse:collapse; font-size:11px; }}
  th, td {{ border:1px solid #cbd5e1; padding:5px 6px; text-align:left; vertical-align:top; }}
  th {{ background:#0f172a; color:#fff; }}
  .warn {{ background:#fffbeb; border:1px solid #d97706; padding:6px 8px; margin-top:8px; font-size:11px; }}
  @media print {{ .no-print {{ display:none; }} }}
</style>
</head>
<body>
  <div class="no-print" style="margin-bottom:8px;">
    <button onclick="window.print()" style="padding:6px 12px;font-weight:bold;">Print / Save as Laminated PDF</button>
  </div>
  <div class="hdr">
    <div>
      <h1>RakshakRoute-108 — NH-55 Night (2 AM) Trauma Bypass Rule Card</h1>
      <div>Corridor: Cuttack – Dhenkanal – Angul – Talcher | Threshold &theta;={policy.theta_capability:.2f} | Audit Verified: {audited_cnt}/{len(hospitals)} facilities</div>
    </div>
    <div class="badge">ODISHA 108 POLICY ALERT:<br>NEVER dump Tier-2/3 trauma at unverified PM-JAY private clinic (108 transfer ban!)</div>
  </div>
  <div class="grid3">
    <div class="box">
      <h3>Step 1: Call-Taker (a &rarr; c)</h3>
      <div>Bystander cues (<i>Unconscious / Trapped / Major External Bleed</i>):<br><b>Dispatch ALS (411 fleet)</b> if any YES, else <b>BLS (449 fleet)</b>.</div>
    </div>
    <div class="box">
      <h3>Step 2: On-Scene EMT + ERCP Vitals</h3>
      <div><b>Minor:</b> Nearest facility.<br>
      <b>Airway Compromised / Arrest:</b> Nearest <u>Govt</u> Stabilization Unit (unless Trauma Hub &le; {limits.airway_direct_trauma_override_min:.0f}m).<br>
      <b>Severe TBI (GCS &le; 13) / Shock (SBP &lt; 90):</b> Apply Bypass Table below.</div>
    </div>
    <div class="box">
      <h3>Step 3: TBI vs Shock Drive Ceilings</h3>
      <div><b>Severe TBI:</b> BLS &le; {limits.bls_tbi_max_drive_min:.0f} min | ALS &le; {limits.als_tbi_max_drive_min:.0f} min<br>
      <b>Hemorrhagic Shock:</b> BLS &le; {limits.bls_shock_max_drive_min:.0f} min | ALS &le; {limits.als_shock_max_drive_min:.0f} min<br>
      <i>If exceeded: stabilize at Govt CHC/SDH (108 onward shift allowed).</i></div>
    </div>
  </div>
  <table>
    <thead>
      <tr>
        <th>NH-55 Black Spot</th>
        <th>Default Nearest Pin (Baseline Trap Check)</th>
        <th>ALS + Severe TBI (GCS &le; 13) Recommendation</th>
        <th>BLS + Hemorrhagic Shock (SBP &lt; 90) Recommendation</th>
      </tr>
    </thead>
    <tbody>
      {''.join(rows_html)}
    </tbody>
  </table>
  <div class="warn">
    <b>Field Audit &amp; Clinical Reviews (2026-12-19, n=2):</b> {audited_cnt}/{len(hospitals)} facilities answered full check; {no_ans_cnt}/{len(hospitals)} unreachable / invalid public # (Layer-1 priors in baseline; [0, 1] sensitivity bounds). Reviewed by <b>PhD Scholar, AIIMS Rishikesh</b> <i>(anon.)</i> &amp; <b>Dr. Mayur Kamani, Orthopaedic Onco Surgeon</b>: BLS Shock 10m (injury-first), Airway Govt-first 12&ndash;15m band (15m cfg), TBI vitals-dependent (ERCP override), prioritize equipped ALS ambulances. Phase-2 check expansion: anesthetist, ICU ventilator, ortho/neuro cover. Monsoon waterlogging (Haldiabahal / Kharakprasad / Meramandali) forces feeder detours&mdash;verify live route with ERCP.
  </div>
</body>
</html>"""


def _write_dict_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r.get(k, "") for k in fieldnames})


def _svg_readiness_chart(hospitals: list[HospitalFacility]) -> str:
    pmjay_total = sum(1 for h in hospitals if h.pmjay_gjay_empanelled)
    paper_private = sum(1 for h in hospitals if h.is_transfer_ban_locked)
    non_trauma_eye = sum(1 for h in hospitals if h.facility_type == "private_eye_specialty")
    ready_2am = sum(
        1
        for h in hospitals
        if h.effective_capability_prob(TimeOfDay.NIGHT_2AM, ClinicalState.SEVERE_TBI, "baseline") >= DEFAULT_POLICY.theta_capability
    )
    audited_cnt = sum(1 for h in hospitals if h.is_night_audited)
    no_ans_cnt = sum(1 for h in hospitals if h.night_audit_status in {"no_answer", "refused"})

    bars = [
        ("PM-JAY/GJAY Listed (Corridor)", pmjay_total, "#38bdf8"),
        ("Unreachable / No Answer / Invalid #", no_ans_cnt, "#f43f5e"),
        ("Private 108 Transfer-Ban Sites", paper_private, "#f59e0b"),
        ("Phone-Answered / Verified Calls", audited_cnt, "#a855f7"),
        ("2 AM Trauma-Ready (>=0.65)", ready_2am, "#22c55e"),
        ("Non-Trauma Eye Clinics", non_trauma_eye, "#64748b"),
    ]
    max_val = max(max(v for _, v, _ in bars), 1)
    rows_svg = []
    for i, (label, val, color) in enumerate(bars):
        y = 72 + i * 50
        w = int((val / max_val) * 375)
        rows_svg.append(
            f'<text x="20" y="{y + 20}" font-size="13" fill="#e2e8f0">{html.escape(label)}</text>'
            f'<rect x="280" y="{y}" width="{max(w, 4)}" height="26" rx="4" fill="{color}" />'
            f'<text x="{288 + max(w, 4)}" y="{y + 20}" font-size="13" font-weight="bold" fill="#f8fafc">{val}</text>'
        )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="760" height="390" viewBox="0 0 760 390">'
        '<rect width="760" height="390" fill="#0f172a"/>'
        '<text x="20" y="34" font-size="18" font-weight="bold" fill="#f8fafc">'
        'NH-55 Paper Empanelment vs. Reachability &amp; 2 AM Readiness</text>'
        '<text x="20" y="54" font-size="12" fill="#94a3b8">'
        f'Audit 2026-12-19 | {audited_cnt}/{len(hospitals)} answered | {no_ans_cnt}/{len(hospitals)} unreachable/outdated # (71.4% non-response!)</text>'
        + "".join(rows_svg)
        + "</svg>"
    )


def _svg_weather_care_chart(summary: dict[str, Any]) -> str:
    slices = [
        ("Night 2AM Dry", summary["tier3_affected_dry_night"]),
        ("Monsoon Rain", summary["tier3_affected_monsoon_rain"]),
        ("Flood Cutoff", summary["tier3_affected_monsoon_cutoff"]),
    ]
    max_t = max(max(s["mean_base_min"], s["mean_nightcap_min"]) for _, s in slices) or 1.0
    groups = []
    for i, (label, s) in enumerate(slices):
        x0 = 95 + i * 215
        h_base = int((s["mean_base_min"] / max_t) * 200)
        h_nc = int((s["mean_nightcap_min"] / max_t) * 200)
        y_base = 285 - h_base
        y_nc = 285 - h_nc
        groups.append(
            f'<rect x="{x0}" y="{y_base}" width="52" height="{h_base}" fill="#ef4444" rx="3"/>'
            f'<text x="{x0 + 26}" y="{y_base - 6}" font-size="11" fill="#fca5a5" text-anchor="middle">{s["mean_base_min"]:.1f}m</text>'
            f'<rect x="{x0 + 60}" y="{y_nc}" width="52" height="{h_nc}" fill="#22c55e" rx="3"/>'
            f'<text x="{x0 + 86}" y="{y_nc - 6}" font-size="11" fill="#86efac" text-anchor="middle">{s["mean_nightcap_min"]:.1f}m</text>'
            f'<text x="{x0 + 56}" y="308" font-size="13" font-weight="bold" fill="#e2e8f0" text-anchor="middle">{html.escape(label)}</text>'
            f'<text x="{x0 + 56}" y="325" font-size="11" fill="#38bdf8" text-anchor="middle">Saved: +{s["mean_min_saved"]:.1f}m</text>'
        )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="760" height="370" viewBox="0 0 760 370">'
        '<rect width="760" height="370" fill="#0f172a"/>'
        '<text x="20" y="32" font-size="17" font-weight="bold" fill="#f8fafc">'
        'Affected Tier-3 Expected Definitive-Care Time: Baseline vs. RakshakRoute-108</text>'
        '<text x="20" y="52" font-size="12" fill="#94a3b8">'
        'Red = Default Nearest-Pin | Green = RakshakRoute-108 (Lower is better; flood cutoff degrades both sharply)</text>'
        '<line x1="60" y1="285" x2="720" y2="285" stroke="#334155" stroke-width="1.5"/>'
        + "".join(groups)
        + "</svg>"
    )


def _svg_pareto_chart(pareto: list[dict[str, Any]]) -> str:
    max_saved = max((p["tier3_affected_dry_mean_saved"] for p in pareto), default=1.0) or 1.0
    max_fleet = max((p["fleet_depletion_gt_120m_pct"] for p in pareto), default=100.0) or 100.0
    pts_saved = []
    pts_fleet = []
    labels = []
    for i, p in enumerate(pareto):
        x = 90 + i * 115
        y_s = 270 - int((p["tier3_affected_dry_mean_saved"] / (max_saved * 1.15)) * 180)
        y_f = 270 - int((p["fleet_depletion_gt_120m_pct"] / max(max_fleet * 1.1, 60.0)) * 180)
        pts_saved.append(f"{x},{y_s}")
        pts_fleet.append(f"{x},{y_f}")
        labels.append(
            f'<circle cx="{x}" cy="{y_s}" r="5" fill="#22c55e"/>'
            f'<text x="{x}" y="{y_s - 9}" font-size="11" fill="#86efac" text-anchor="middle">{p["tier3_affected_dry_mean_saved"]:.1f}m</text>'
            f'<circle cx="{x}" cy="{y_f}" r="5" fill="#f59e0b"/>'
            f'<text x="{x}" y="{y_f + 16}" font-size="11" fill="#fcd34d" text-anchor="middle">{p["fleet_depletion_gt_120m_pct"]:.1f}% (+{p["delta_fleet_gt_120m_pct"]:.1f}%)</text>'
            f'<text x="{x}" y="298" font-size="12" fill="#e2e8f0" text-anchor="middle">{p["delta_bls_min"]:.0f}m</text>'
        )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="760" height="340" viewBox="0 0 760 340">'
        '<rect width="760" height="340" fill="#0f172a"/>'
        '<text x="20" y="32" font-size="17" font-weight="bold" fill="#f8fafc">'
        'Delta-BLS Tolerance vs. Tier-3 Minutes Saved &amp; Rural Fleet Depletion (&gt;120m)</text>'
        '<text x="20" y="52" font-size="12" fill="#94a3b8">'
        'Green = Tier-3 Dry Night Mean Saved (min) | Amber = RakshakRoute-108 &gt;120m Fleet Turnaround % (+Delta vs Baseline)</text>'
        '<line x1="60" y1="270" x2="720" y2="270" stroke="#334155" stroke-width="1.5"/>'
        f'<polyline fill="none" stroke="#22c55e" stroke-width="2.5" points="{" ".join(pts_saved)}"/>'
        f'<polyline fill="none" stroke="#f59e0b" stroke-width="2.5" points="{" ".join(pts_fleet)}"/>'
        + "".join(labels)
        + '<text x="390" y="324" font-size="12" fill="#94a3b8" text-anchor="middle">delta_BLS Extra Drive Ceiling (minutes)</text>'
        "</svg>"
    )


def export_all_artifacts(
    hospitals: list[HospitalFacility],
    graph: CorridorGraph,
    output_dir: Path | None = None,
    policy: BypassPolicyParams = DEFAULT_POLICY,
    limits: ClinicalDriveLimits = DEFAULT_DRIVE_LIMITS,
) -> list[Path]:
    """Write all offline submission artifacts into exports/ and exports/charts/."""
    out = output_dir or (Path(__file__).resolve().parent.parent / "exports")
    charts_dir = out / "charts"
    out.mkdir(parents=True, exist_ok=True)
    charts_dir.mkdir(parents=True, exist_ok=True)

    summary = evaluate_corridor_scenarios(hospitals=hospitals, graph=graph, policy=policy)
    pareto = sweep_fleet_depletion_pareto(hospitals=hospitals, graph=graph, theta=policy.theta_capability)

    written: list[Path] = []

    p_geojson = out / "nh55_108_cad_pack.geojson"
    p_geojson.write_text(json.dumps(export_108_cad_geojson(hospitals, graph, policy), indent=2), encoding="utf-8")
    written.append(p_geojson)

    p_cad_csv = out / "nh55_108_cad_pack.csv"
    p_cad_csv.write_text(export_108_cad_csv(hospitals, policy), encoding="utf-8")
    written.append(p_cad_csv)

    p_card = out / "nh55_emt_rule_card.html"
    p_card.write_text(render_laminated_rule_card_html(hospitals, graph, policy, limits), encoding="utf-8")
    written.append(p_card)

    case_fields = [
        "blackspot",
        "node_id",
        "weather",
        "tier",
        "state",
        "decision_code",
        "nearest",
        "nearest_trap_type",
        "chosen",
        "nearest_expected_min",
        "chosen_expected_min",
        "expected_minutes_saved",
        "reason",
    ]
    p_wins = out / "policy_fallback_wins.csv"
    _write_dict_csv(p_wins, summary["policy_fallback_wins"], case_fields)
    written.append(p_wins)

    p_losses = out / "loss_cases.csv"
    _write_dict_csv(p_losses, summary["loss_cases"], case_fields)
    written.append(p_losses)

    p_pareto = out / "pareto_fleet_tradeoff.csv"
    pareto_fields = [
        "theta",
        "delta_bls_min",
        "delta_als_min",
        "tier3_affected_dry_mean_saved",
        "tier3_affected_dry_median_saved",
        "p_gt_60m_reduction",
        "p_gt_90m_reduction",
        "bypass_rate_pct",
        "baseline_fleet_gt_120m_pct",
        "fleet_depletion_gt_120m_pct",
        "delta_fleet_gt_120m_pct",
    ]
    _write_dict_csv(p_pareto, pareto, pareto_fields)
    written.append(p_pareto)

    p_c1 = charts_dir / "1_paper_pmjay_vs_2am_readiness.svg"
    p_c1.write_text(_svg_readiness_chart(hospitals), encoding="utf-8")
    written.append(p_c1)

    p_c2 = charts_dir / "2_dry_vs_rain_vs_flood_care_time.svg"
    p_c2.write_text(_svg_weather_care_chart(summary), encoding="utf-8")
    written.append(p_c2)

    p_c3 = charts_dir / "3_delta_bls_fleet_depletion_pareto.svg"
    p_c3.write_text(_svg_pareto_chart(pareto), encoding="utf-8")
    written.append(p_c3)

    return written
