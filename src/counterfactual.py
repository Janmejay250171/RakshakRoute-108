"""Stratified NH-55 counterfactual evaluator, fleet-depletion Pareto table, and D1/D2 reporting."""

from __future__ import annotations

import csv
import statistics
from dataclasses import replace
from pathlib import Path
from typing import Any

from src.config import (
    AmbulanceTier,
    BypassPolicyParams,
    ClinicalState,
    DEFAULT_POLICY,
    TimeOfDay,
    WeatherCondition,
)
from src.corridor_graph import CorridorGraph
from src.hospital_audit import HospitalFacility, SensitivityMode, load_hospitals
from src.optimizer import AmbulanceDispatchInfo, decide_dispatch

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# Representative NH-55 108 ambulance staging bases along Cuttack-Dhenkanal-Angul-Talcher
CORRIDOR_AMBULANCES: list[AmbulanceDispatchInfo] = [
    AmbulanceDispatchInfo("108-CTK-ALS-01", "MANGULI", AmbulanceTier.ALS, 7.0),
    AmbulanceDispatchInfo("108-CTK-BLS-02", "KHUNTUNI", AmbulanceTier.BLS, 6.0),
    AmbulanceDispatchInfo("108-DKL-ALS-03", "DHENKANAL", AmbulanceTier.ALS, 8.0),
    AmbulanceDispatchInfo("108-DKL-BLS-04", "ODAPADA", AmbulanceTier.BLS, 6.0),
    AmbulanceDispatchInfo("108-ANG-BLS-05", "BANARPAL", AmbulanceTier.BLS, 6.0),
    AmbulanceDispatchInfo("108-ANG-ALS-06", "ANGUL", AmbulanceTier.ALS, 9.0),
    AmbulanceDispatchInfo("108-TAL-ALS-07", "TALCHER_MCH", AmbulanceTier.ALS, 10.0),
]


def load_blackspots(csv_path: Path | None = None) -> list[dict[str, str]]:
    path = csv_path or (DATA_DIR / "nh55_blackspots.csv")
    with path.open("r", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def nearest_corridor_ambulance(
    crash_node: str,
    tier: AmbulanceTier,
    graph: CorridorGraph,
    time_of_day: TimeOfDay,
    weather: WeatherCondition,
) -> AmbulanceDispatchInfo:
    candidates = [a for a in CORRIDOR_AMBULANCES if a.tier == tier]
    best = min(
        candidates,
        key=lambda a: graph.shortest_route(a.base_node, crash_node, time_of_day, weather)["travel_min"]
        + a.dispatch_drive_min,
    )
    drive = graph.shortest_route(best.base_node, crash_node, time_of_day, weather)["travel_min"]
    return AmbulanceDispatchInfo(
        ambulance_id=best.ambulance_id,
        base_node=best.base_node,
        tier=tier,
        dispatch_drive_min=round(max(best.dispatch_drive_min, drive + 4.0), 1),
    )


def _summarize_slice(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if not rows:
        return {
            "count": 0,
            "mean_base_min": 0.0,
            "mean_nightcap_min": 0.0,
            "mean_min_saved": 0.0,
            "median_min_saved": 0.0,
            "p_gt_60m_reduction": 0.0,
            "p_gt_90m_reduction": 0.0,
        }
    base_times = [r["nearest_expected_min"] for r in rows]
    nc_times = [r["chosen_expected_min"] for r in rows]
    mins = [r["expected_minutes_saved"] for r in rows]
    p60s = [r["p_gt_60m_reduction"] for r in rows]
    p90s = [r["p_gt_90m_reduction"] for r in rows]
    return {
        "count": len(rows),
        "mean_base_min": round(sum(base_times) / len(base_times), 1),
        "mean_nightcap_min": round(sum(nc_times) / len(nc_times), 1),
        "mean_min_saved": round(sum(mins) / len(mins), 2),
        "median_min_saved": round(statistics.median(mins), 2),
        "p_gt_60m_reduction": round(sum(p60s) / len(p60s), 3),
        "p_gt_90m_reduction": round(sum(p90s) / len(p90s), 3),
    }


def evaluate_corridor_scenarios(
    hospitals: list[HospitalFacility] | None = None,
    graph: CorridorGraph | None = None,
    policy: BypassPolicyParams = DEFAULT_POLICY,
    sensitivity: SensitivityMode = "baseline",
) -> dict[str, Any]:
    """Evaluate all NH-55 blackspots with strictly stratified Tier-3 metrics and D1/D2 splits."""
    hospitals = hospitals or load_hospitals()
    graph = graph or CorridorGraph()
    blackspots = load_blackspots()

    records: list[dict[str, Any]] = []
    policy_fallback_wins: list[dict[str, Any]] = []
    loss_and_neutral_cases: list[dict[str, Any]] = []
    cad_hygiene_excluded: list[str] = []

    for bs in blackspots:
        node_id = bs["node_id"]
        for weather in (WeatherCondition.DRY, WeatherCondition.MONSOON_RAIN, WeatherCondition.MONSOON_CUTOFF):
            for tier in (AmbulanceTier.ALS, AmbulanceTier.BLS):
                amb = nearest_corridor_ambulance(node_id, tier, graph, TimeOfDay.NIGHT_2AM, weather)
                for state in ClinicalState:
                    res = decide_dispatch(
                        crash_node=node_id,
                        hospitals=hospitals,
                        graph=graph,
                        amb=amb,
                        clinical_state=state,
                        time_of_day=TimeOfDay.NIGHT_2AM,
                        weather=weather,
                        sensitivity=sensitivity,
                        policy=policy,
                    )
                    if not cad_hygiene_excluded:
                        cad_hygiene_excluded = res["cad_hygiene_excluded_non_trauma"]

                    n_def = res["nearest_default"]
                    c_def = res["nightcap_choice"]
                    rec = {
                        "blackspot_id": bs["blackspot_id"],
                        "blackspot_name": bs["name"],
                        "node_id": node_id,
                        "weather": weather.value,
                        "ambulance_tier": tier.value,
                        "clinical_state": state.value,
                        "is_affected_blackspot": res["is_affected_blackspot"],
                        "nearest_name": n_def["name"],
                        "nearest_trap_type": n_def["trap_type"],
                        "nearest_drive_min": n_def["drive_min"],
                        "nearest_expected_min": n_def["expected_definitive_min"],
                        "nearest_flood_detour": n_def["flood_detour_used"],
                        "chosen_name": c_def["name"],
                        "chosen_drive_min": c_def["drive_min"],
                        "chosen_expected_min": c_def["expected_definitive_min"],
                        "hub_drive_min": res["definitive_hub"]["drive_min"],
                        "hub_flood_detour": res["definitive_hub"]["flood_detour_used"],
                        "decision_code": res["decision_code"],
                        "expected_minutes_saved": res["expected_minutes_saved"],
                        "p_gt_60m_reduction": res["p_gt_60m_reduction"],
                        "p_gt_90m_reduction": res["p_gt_90m_reduction"],
                        "extra_drive_min": res["extra_drive_min"],
                        "private_transfer_ban_avoided": res["private_transfer_ban_avoided"],
                        "flood_detour_used": c_def["flood_detour_used"],
                        "baseline_fleet_depletion_warning": n_def["fleet_depletion_warning"],
                        "fleet_depletion_warning": c_def["fleet_depletion_warning"],
                        "baseline_out_of_service_min": n_def["out_of_service_min"],
                        "out_of_service_min": c_def["out_of_service_min"],
                    }
                    records.append(rec)

                    row_summary = {
                        "blackspot": bs["name"],
                        "node_id": node_id,
                        "weather": weather.value,
                        "tier": tier.value,
                        "state": state.value,
                        "decision_code": res["decision_code"],
                        "nearest": n_def["name"],
                        "nearest_trap_type": n_def["trap_type"],
                        "chosen": c_def["name"],
                        "nearest_expected_min": n_def["expected_definitive_min"],
                        "chosen_expected_min": c_def["expected_definitive_min"],
                        "expected_minutes_saved": res["expected_minutes_saved"],
                        "reason": res["rule_reason"],
                    }
                    if res["decision_code"] == "DRIVE_LIMIT_FALLBACK_GOVT_STAB" and res["expected_minutes_saved"] > 0:
                        policy_fallback_wins.append(row_summary)
                    elif res["expected_minutes_saved"] < 0 or (
                        res["decision_code"] == "DRIVE_LIMIT_FALLBACK_GOVT_STAB" and res["expected_minutes_saved"] <= 0
                    ):
                        loss_and_neutral_cases.append(row_summary)

    tier3_affected = [
        r
        for r in records
        if r["clinical_state"] in {"SEVERE_TBI", "HEMORRHAGIC_SHOCK"} and r["is_affected_blackspot"]
    ]
    dry_affected = _summarize_slice([r for r in tier3_affected if r["weather"] == "DRY"])
    rain_affected = _summarize_slice([r for r in tier3_affected if r["weather"] == "MONSOON_RAIN"])
    cutoff_affected = _summarize_slice([r for r in tier3_affected if r["weather"] == "MONSOON_CUTOFF"])
    monsoon_combined = _summarize_slice([r for r in tier3_affected if r["weather"] != "DRY"])

    # Compute explicit Flood Cutoff vs Monsoon Rain degradation across affected Tier-3 scenarios
    rain_map = {
        (r["node_id"], r["ambulance_tier"], r["clinical_state"]): r
        for r in records
        if r["weather"] == "MONSOON_RAIN"
    }
    cutoff_rows = [r for r in records if r["weather"] == "MONSOON_CUTOFF"]
    reroute_deltas: list[float] = []
    extra_cutoff_fallbacks = 0
    rerouted_nodes: set[str] = set()
    for c_row in cutoff_rows:
        r_row = rain_map[(c_row["node_id"], c_row["ambulance_tier"], c_row["clinical_state"])]
        hub_delta = round(c_row["hub_drive_min"] - r_row["hub_drive_min"], 1)
        if c_row["hub_flood_detour"] or c_row["flood_detour_used"] or c_row["nearest_flood_detour"] or hub_delta > 0.0:
            rerouted_nodes.add(c_row["node_id"])
            if hub_delta > 0.0:
                reroute_deltas.append(hub_delta)
        if (
            c_row["decision_code"] == "DRIVE_LIMIT_FALLBACK_GOVT_STAB"
            and r_row["decision_code"] != "DRIVE_LIMIT_FALLBACK_GOVT_STAB"
        ):
            extra_cutoff_fallbacks += 1

    bypasses = [r for r in records if r["decision_code"] == "NIGHTCAP_BYPASS_TO_DEFINITIVE"]
    base_fleet_alerts = [r for r in records if r["baseline_fleet_depletion_warning"]]
    fleet_alerts = [r for r in records if r["fleet_depletion_warning"]]
    ban_traps_avoided = [r for r in records if r["private_transfer_ban_avoided"]]

    base_fleet_pct = round(100.0 * len(base_fleet_alerts) / len(records), 1)
    nightcap_fleet_pct = round(100.0 * len(fleet_alerts) / len(records), 1)
    delta_fleet_pct = round(nightcap_fleet_pct - base_fleet_pct, 1)

    mean_saved_t3 = dry_affected["mean_min_saved"]
    rel_risk_low = round(max(0.0, (mean_saved_t3 / 10.0) * 1.5), 1)
    rel_risk_high = round(max(0.0, (mean_saved_t3 / 10.0) * 4.0), 1)

    return {
        "sensitivity": sensitivity,
        "total_scenarios": len(records),
        "tier3_affected_dry_night": dry_affected,
        "tier3_affected_monsoon_rain": rain_affected,
        "tier3_affected_monsoon_cutoff": cutoff_affected,
        "tier3_affected_monsoon_combined": monsoon_combined,
        "flood_cutoff_impact": {
            "rerouted_blackspots": sorted(rerouted_nodes),
            "rerouted_scenarios": len(reroute_deltas),
            "mean_hub_reroute_delta_min": round(sum(reroute_deltas) / len(reroute_deltas), 1) if reroute_deltas else 0.0,
            "max_hub_reroute_delta_min": max(reroute_deltas) if reroute_deltas else 0.0,
            "base_degradation_vs_rain_min": round(cutoff_affected["mean_base_min"] - rain_affected["mean_base_min"], 1),
            "nightcap_degradation_vs_rain_min": round(cutoff_affected["mean_nightcap_min"] - rain_affected["mean_nightcap_min"], 1),
            "extra_cutoff_fallbacks": extra_cutoff_fallbacks,
        },
        "tier3_dry_night_mean_minutes_saved": dry_affected["mean_min_saved"],
        "tier3_monsoon_mean_minutes_saved": monsoon_combined["mean_min_saved"],
        "tier3_p_gt_60m_mean_reduction": dry_affected["p_gt_60m_reduction"],
        "cad_hygiene_excluded_non_trauma": cad_hygiene_excluded,
        "private_transfer_ban_traps_avoided": len(ban_traps_avoided),
        "bypass_rate_pct": round(100.0 * len(bypasses) / len(records), 1),
        "baseline_fleet_depletion_alert_pct": base_fleet_pct,
        "fleet_depletion_alert_pct": nightcap_fleet_pct,
        "delta_fleet_depletion_pct": delta_fleet_pct,
        "policy_fallback_wins_count": len(policy_fallback_wins),
        "policy_fallback_wins": policy_fallback_wins,
        "loss_or_fallback_cases_count": len(loss_and_neutral_cases),
        "loss_cases": loss_and_neutral_cases,
        "fallback_sign_note": (
            "Opposite-sign fallback behavior (computed dynamically from current CSV): "
            f"policy fallback wins range up to +{max((w['expected_minutes_saved'] for w in policy_fallback_wins), default=0.0):.1f}m "
            "(e.g., Nalco Nagar avoiding verified bloodless Samal Care to reach Govt DHH Angul), "
            f"while conservative transfer-ban refusals reach {min((l['expected_minutes_saved'] for l in loss_and_neutral_cases), default=0.0):.1f}m "
            "on E[T] when an unverified private facility retains a partial pre-audit prior."
        ),
        "mortality_literature_note": (
            f"Per Harmsen et al. (2015) & Newgard et al. (ROC), blunt trauma lacks a uniform 60-min threshold; "
            f"restricting strictly to affected Tier-3 acute TBI/hemorrhage cases, {mean_saved_t3:.1f} min earlier "
            f"definitive care corresponds to an illustrative ~{rel_risk_low:.1f}%–{rel_risk_high:.1f}% sensitivity band "
            "in preventable secondary-insult mortality odds (uncalibrated until clinical outcome validation)."
        ),
        "records": records,
    }


def sweep_fleet_depletion_pareto(
    hospitals: list[HospitalFacility] | None = None,
    graph: CorridorGraph | None = None,
    theta: float = DEFAULT_POLICY.theta_capability,
) -> list[dict[str, Any]]:
    """Trace how tightening delta balances Tier-3 minutes saved against incremental >120 min fleet depletion."""
    hospitals = hospitals or load_hospitals()
    graph = graph or CorridorGraph()
    results = []
    for delta_bls in (10.0, 15.0, 20.0, 25.0, 30.0, 35.0):
        policy = replace(
            DEFAULT_POLICY,
            theta_capability=theta,
            delta_extra_drive_bls_min=delta_bls,
            delta_extra_drive_als_min=delta_bls + 15.0,
        )
        summary = evaluate_corridor_scenarios(hospitals=hospitals, graph=graph, policy=policy)
        dry = summary["tier3_affected_dry_night"]
        results.append(
            {
                "theta": theta,
                "delta_bls_min": delta_bls,
                "delta_als_min": delta_bls + 15.0,
                "tier3_affected_dry_mean_saved": dry["mean_min_saved"],
                "tier3_affected_dry_median_saved": dry["median_min_saved"],
                "p_gt_60m_reduction": dry["p_gt_60m_reduction"],
                "p_gt_90m_reduction": dry["p_gt_90m_reduction"],
                "bypass_rate_pct": summary["bypass_rate_pct"],
                "baseline_fleet_gt_120m_pct": summary["baseline_fleet_depletion_alert_pct"],
                "fleet_depletion_gt_120m_pct": summary["fleet_depletion_alert_pct"],
                "delta_fleet_gt_120m_pct": summary["delta_fleet_depletion_pct"],
            }
        )
    return results


def sweep_theta_delta(
    hospitals: list[HospitalFacility] | None = None,
    graph: CorridorGraph | None = None,
) -> list[dict[str, Any]]:
    """Full 2D (theta, delta) sweep across capability threshold and drive tolerance."""
    hospitals = hospitals or load_hospitals()
    graph = graph or CorridorGraph()
    results = []
    for theta in (0.45, 0.55, 0.65, 0.75, 0.85):
        for delta_bls in (15.0, 25.0, 35.0):
            policy = replace(
                DEFAULT_POLICY,
                theta_capability=theta,
                delta_extra_drive_bls_min=delta_bls,
                delta_extra_drive_als_min=delta_bls + 15.0,
            )
            summary = evaluate_corridor_scenarios(hospitals=hospitals, graph=graph, policy=policy)
            dry = summary["tier3_affected_dry_night"]
            results.append(
                {
                    "theta": theta,
                    "delta_bls_min": delta_bls,
                    "delta_als_min": delta_bls + 15.0,
                    "tier3_dry_min_saved": dry["mean_min_saved"],
                    "tier3_dry_median_saved": dry["median_min_saved"],
                    "p_gt_60m_reduction": dry["p_gt_60m_reduction"],
                    "p_gt_90m_reduction": dry["p_gt_90m_reduction"],
                    "bypass_load_pct": summary["bypass_rate_pct"],
                    "baseline_fleet_gt_120m_pct": summary["baseline_fleet_depletion_alert_pct"],
                    "fleet_alert_pct": summary["fleet_depletion_alert_pct"],
                    "delta_fleet_gt_120m_pct": summary["delta_fleet_depletion_pct"],
                }
            )
    return results
