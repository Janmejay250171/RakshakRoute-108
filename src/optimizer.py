"""Unified RakshakRoute-108 optimization & policy-trap decision engine (Equations 1-3)."""

from __future__ import annotations

import math
from dataclasses import dataclass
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
from src.hospital_audit import HospitalFacility, SensitivityMode


@dataclass(frozen=True)
class AmbulanceDispatchInfo:
    ambulance_id: str
    base_node: str
    tier: AmbulanceTier
    dispatch_drive_min: float


def max_drive_limit_min(
    tier: AmbulanceTier,
    state: ClinicalState,
    limits: ClinicalDriveLimits = DEFAULT_DRIVE_LIMITS,
) -> float:
    """Separate drive-time tolerances for Severe TBI vs Hemorrhagic Shock by BLS/ALS."""
    if state == ClinicalState.SEVERE_TBI:
        return limits.als_tbi_max_drive_min if tier == AmbulanceTier.ALS else limits.bls_tbi_max_drive_min
    if state == ClinicalState.HEMORRHAGIC_SHOCK:
        return limits.als_shock_max_drive_min if tier == AmbulanceTier.ALS else limits.bls_shock_max_drive_min
    return 60.0


def extra_drive_tolerance_min(
    tier: AmbulanceTier,
    state: ClinicalState,
    policy: BypassPolicyParams = DEFAULT_POLICY,
) -> float:
    base = policy.delta_extra_drive_als_min if tier == AmbulanceTier.ALS else policy.delta_extra_drive_bls_min
    if state == ClinicalState.HEMORRHAGIC_SHOCK and tier == AmbulanceTier.BLS:
        return min(base, 15.0)
    return base


def exceedance_probability(
    p_capable: float,
    t_ok: float,
    t_trap: float,
    threshold_min: int,
    sigma_min: float = 8.0,
) -> float:
    """Compute P(T_definitive > T*) under Bernoulli facility failure & lognormal-like travel noise."""
    def normal_tail(mean: float) -> float:
        z = (threshold_min - mean) / max(sigma_min, 1.0)
        cdf = 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))
        return 1.0 - cdf

    p_tail_ok = normal_tail(t_ok)
    p_tail_trap = normal_tail(t_trap)
    return round(p_capable * p_tail_ok + (1.0 - p_capable) * p_tail_trap, 3)


def evaluate_hospital_option(
    crash_node: str,
    hospital: HospitalFacility,
    definitive_hub: HospitalFacility,
    amb: AmbulanceDispatchInfo,
    graph: CorridorGraph,
    time_of_day: TimeOfDay,
    weather: WeatherCondition,
    clinical_state: ClinicalState,
    sensitivity: SensitivityMode,
    policy: BypassPolicyParams,
) -> dict[str, Any]:
    """Compute Unified Equations 1 & 2 for a candidate hospital h relative to definitive hub h*."""
    route_c_h = graph.shortest_route(crash_node, hospital.node_id, time_of_day, weather)
    t_drive_ch = round(route_c_h["travel_min"] + hospital.access_spur_min, 2)
    t_door_h = hospital.door_to_ct_min(time_of_day)
    t_ok = amb.dispatch_drive_min + t_drive_ch + t_door_h

    p_cap = hospital.effective_capability_prob(time_of_day, clinical_state, sensitivity)

    # Secondary-transfer path if hospital h fails 2 AM trauma readiness
    if hospital.facility_id == definitive_hub.facility_id:
        t_trap = t_ok
        transfer_route_min = 0.0
        trap_type = "NONE_DEFINITIVE_HUB"
    else:
        route_h_hstar = graph.shortest_route(hospital.node_id, definitive_hub.node_id, time_of_day, weather)
        transfer_route_min = route_h_hstar["travel_min"]
        t_door_star = definitive_hub.door_to_ct_min(time_of_day)

        if hospital.is_transfer_ban_locked:
            # Dec 2026 Odisha 108 Transfer-Ban Violation: 108 cannot shift patient afterward
            wait_penalty = policy.private_transfer_ban_penalty_min
            trap_type = "PRIVATE_108_TRANSFER_BAN_TRAP"
        else:
            wait_penalty = policy.govt_second_amb_wait_min
            trap_type = "GOVT_CHC_2ND_AMB_TRAP"

        t_trap = t_ok + policy.govt_stabilization_min + wait_penalty + transfer_route_min + t_door_star

    expected_definitive_min = round(p_cap * t_ok + (1.0 - p_cap) * t_trap, 1)

    # Fleet opportunity cost: total time local ambulance is removed from its block
    route_return = graph.shortest_route(hospital.node_id, amb.base_node, time_of_day, weather)
    t_out_of_service = round(
        amb.dispatch_drive_min
        + t_drive_ch
        + policy.handover_turnaround_min
        + route_return["travel_min"]
        + hospital.access_spur_min,
        1,
    )
    fleet_depletion_warning = t_out_of_service > policy.fleet_depletion_alert_min

    tail_probs = {
        f"p_gt_{t_star}m": exceedance_probability(p_cap, t_ok, t_trap, t_star)
        for t_star in policy.target_thresholds_min
    }

    return {
        "facility_id": hospital.facility_id,
        "name": hospital.name,
        "node_id": hospital.node_id,
        "district": hospital.district,
        "ownership": hospital.ownership,
        "facility_type": hospital.facility_type,
        "pmjay_gjay_empanelled": hospital.pmjay_gjay_empanelled,
        "transfer_ban_locked": hospital.is_transfer_ban_locked,
        "is_night_audited": hospital.is_night_audited,
        "audit_line_limitation": hospital.is_audit_line_limitation,
        "phone_line_type": hospital.phone_line_type,
        "night_audit_status": hospital.night_audit_status,
        "p_capable": p_cap,
        "distance_km": route_c_h["distance_km"],
        "drive_min": t_drive_ch,
        "door_to_ct_min": t_door_h,
        "t_ok_min": round(t_ok, 1),
        "t_trap_min": round(t_trap, 1),
        "expected_definitive_min": expected_definitive_min,
        "trap_type": trap_type,
        "transfer_route_min": round(transfer_route_min, 1),
        "out_of_service_min": t_out_of_service,
        "fleet_depletion_warning": fleet_depletion_warning,
        "flood_detour_used": route_c_h["flood_detour_used"],
        "path": route_c_h["path"],
        **tail_probs,
    }


def decide_dispatch(
    crash_node: str,
    hospitals: list[HospitalFacility],
    graph: CorridorGraph,
    amb: AmbulanceDispatchInfo,
    clinical_state: ClinicalState,
    time_of_day: TimeOfDay = TimeOfDay.NIGHT_2AM,
    weather: WeatherCondition = WeatherCondition.DRY,
    sensitivity: SensitivityMode = "baseline",
    policy: BypassPolicyParams = DEFAULT_POLICY,
    limits: ClinicalDriveLimits = DEFAULT_DRIVE_LIMITS,
) -> dict[str, Any]:
    """Run Unified Equations 1-3: compare default nearest-pin vs RakshakRoute-108 recommendation."""
    # CAD Hygiene Pre-Filter: exclude obvious non-trauma specialty clinics (e.g., Eye Hospitals)
    # before evaluating realistic Nearest-Pin vs RakshakRoute-108 baselines.
    cad_hygiene_excluded = [h.name for h in hospitals if not h.stabilization_capable]
    trauma_candidates = [h for h in hospitals if h.stabilization_capable]

    def drive_time_to(h: HospitalFacility) -> float:
        return graph.shortest_route(crash_node, h.node_id, time_of_day, weather)["travel_min"] + h.access_spur_min

    trauma_sorted_by_drive = sorted(trauma_candidates, key=drive_time_to)
    nearest_h0 = trauma_sorted_by_drive[0]

    # Definitive hub h* = nearest facility with p_capable >= theta (or highest capability center)
    capable_hubs = [
        h
        for h in trauma_sorted_by_drive
        if h.effective_capability_prob(time_of_day, clinical_state, sensitivity) >= policy.theta_capability
    ]
    definitive_hub = capable_hubs[0] if capable_hubs else max(
        trauma_sorted_by_drive,
        key=lambda h: h.effective_capability_prob(time_of_day, clinical_state, sensitivity),
    )

    evaluated_all = [
        evaluate_hospital_option(
            crash_node=crash_node,
            hospital=h,
            definitive_hub=definitive_hub,
            amb=amb,
            graph=graph,
            time_of_day=time_of_day,
            weather=weather,
            clinical_state=clinical_state,
            sensitivity=sensitivity,
            policy=policy,
        )
        for h in trauma_sorted_by_drive
    ]
    by_id = {row["facility_id"]: row for row in evaluated_all}
    nearest_eval = by_id[nearest_h0.facility_id]
    hub_eval = by_id[definitive_hub.facility_id]

    # Apply Unified Equation 3 (EMT + ERCP Clinical Gate + Transfer Ban Guard + TBI/Shock Drive Limits)
    t_max_drive = max_drive_limit_min(amb.tier, clinical_state, limits)
    delta_tol = extra_drive_tolerance_min(amb.tier, clinical_state, policy)
    extra_drive = round(hub_eval["drive_min"] - nearest_eval["drive_min"], 1)

    rule_reason = ""
    chosen = nearest_eval
    decision_code = "NEAREST_OK"

    if clinical_state == ClinicalState.MINOR:
        chosen = nearest_eval
        decision_code = "TIER1_MINOR_NEAREST"
        rule_reason = "Minor/stable vitals -> route to nearest stabilization facility to protect trauma-center capacity."
    elif clinical_state == ClinicalState.AIRWAY_UNSTABLE:
        if hub_eval["drive_min"] <= limits.airway_direct_trauma_override_min:
            chosen = hub_eval
            decision_code = "TIER2_AIRWAY_DIRECT_HUB"
            rule_reason = f"Airway compromised, but definitive trauma hub is <= {limits.airway_direct_trauma_override_min:.0f} min away."
        else:
            # Must NEVER route unstable patient to a private 108-transfer-banned clinic lacking definitive 24x7 care!
            govt_stab = [
                row
                for row in evaluated_all
                if row["ownership"] == "govt" or row["p_capable"] >= policy.theta_capability
            ]
            chosen = govt_stab[0] if govt_stab else nearest_eval
            decision_code = "TIER2_AIRWAY_GOVT_STABILIZE"
            rule_reason = (
                "Airway/imminent arrest -> nearest Govt CHC/SDH/Hub for immediate airway stabilization "
                "(avoids private PM-JAY 108 transfer-ban trap)."
            )
    else:
        # SEVERE_TBI or HEMORRHAGIC_SHOCK with patent airway
        if nearest_eval["p_capable"] >= policy.theta_capability:
            chosen = nearest_eval
            decision_code = "NEAREST_CAPABLE"
            rule_reason = f"Nearest facility meets capability threshold (p={nearest_eval['p_capable']:.2f} >= {policy.theta_capability:.2f})."
        elif extra_drive <= delta_tol and hub_eval["drive_min"] <= t_max_drive:
            chosen = hub_eval
            decision_code = "NIGHTCAP_BYPASS_TO_DEFINITIVE"
            rule_reason = (
                f"Bypass {nearest_eval['name']} (p={nearest_eval['p_capable']:.2f} < {policy.theta_capability:.2f}, "
                f"{nearest_eval['trap_type']}): extra drive +{extra_drive:.1f} min <= delta {delta_tol:.0f} min "
                f"and within {amb.tier.value} {clinical_state.value} drive limit ({t_max_drive:.0f} min)."
            )
        else:
            # Cannot safely bypass directly -> fallback ONLY to govt stabilization or capable center
            safe_fallback = [
                row
                for row in evaluated_all
                if row["ownership"] == "govt" or row["p_capable"] >= policy.theta_capability
            ]
            chosen = safe_fallback[0] if safe_fallback else nearest_eval
            decision_code = "DRIVE_LIMIT_FALLBACK_GOVT_STAB"
            rule_reason = (
                f"Direct drive ({hub_eval['drive_min']:.1f}m vs max {t_max_drive:.0f}m) or extra delta "
                f"(+{extra_drive:.1f}m vs max {delta_tol:.0f}m) exceeds {amb.tier.value} {clinical_state.value} limit; "
                "stop at nearest Govt stabilization unit so 108 inter-facility transfer remains legally allowed."
            )

    # Strict Dec 2026 Transfer-Ban count: only true when realistic Nearest-Pin baseline
    # (excluding eye clinics) IS a general/multispecialty pmjay_private clinic < theta and avoided.
    minutes_saved_expected = round(
        nearest_eval["expected_definitive_min"] - chosen["expected_definitive_min"], 1
    )
    p60_reduction = round(nearest_eval["p_gt_60m"] - chosen["p_gt_60m"], 3)
    p90_reduction = round(nearest_eval["p_gt_90m"] - chosen["p_gt_90m"], 3)
    is_affected_blackspot = nearest_eval["facility_id"] != hub_eval["facility_id"]

    return {
        "crash_node": crash_node,
        "time_of_day": time_of_day.value,
        "weather": weather.value,
        "clinical_state": clinical_state.value,
        "ambulance": {
            "id": amb.ambulance_id,
            "base_node": amb.base_node,
            "tier": amb.tier.value,
            "dispatch_drive_min": amb.dispatch_drive_min,
            "max_drive_limit_min": t_max_drive,
            "extra_drive_delta_min": delta_tol,
        },
        "sensitivity": sensitivity,
        "is_affected_blackspot": is_affected_blackspot,
        "nearest_default": nearest_eval,
        "definitive_hub": hub_eval,
        "nightcap_choice": chosen,
        "decision_code": decision_code,
        "rule_reason": rule_reason,
        "extra_drive_min": extra_drive,
        "expected_minutes_saved": minutes_saved_expected,
        "p_gt_60m_reduction": p60_reduction,
        "p_gt_90m_reduction": p90_reduction,
        "private_transfer_ban_avoided": (
            nearest_eval["transfer_ban_locked"]
            and nearest_eval["p_capable"] < policy.theta_capability
            and chosen["facility_id"] != nearest_eval["facility_id"]
        ),
        "cad_hygiene_excluded_non_trauma": cad_hygiene_excluded,
        "ranked_candidates": sorted(evaluated_all, key=lambda r: (r["p_gt_60m"], r["expected_definitive_min"]))[:6],
    }
