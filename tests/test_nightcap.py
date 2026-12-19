"""Verification tests for RakshakRoute-108 deterministic audit, validator, exports, and offline integrity."""

from __future__ import annotations

import csv
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

from fastapi.testclient import TestClient

from src.app import app
from src.cad_export import (
    export_108_cad_csv,
    export_108_cad_geojson,
    export_all_artifacts,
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
    nearest_corridor_ambulance,
    sweep_fleet_depletion_pareto,
    sweep_theta_delta,
)
from src.hospital_audit import HospitalFacility, load_hospitals, validate_audit_csv
from src.optimizer import decide_dispatch


def _sample_facility(**overrides) -> HospitalFacility:
    base = HospitalFacility(
        facility_id="H_TEST",
        name="Test Hospital",
        district="Angul",
        node_id="BANARPAL",
        ownership="govt",
        facility_type="dhh",
        access_spur_min=2.0,
        pmjay_gjay_empanelled=True,
        govt_blood_bank_listed=True,
        phone="06764-000000",
        phone_line_type="casualty_24x7",
        night_direct_number="06764-000000",
        day_audit_status="verified_onsite",
        night_audit_status="verified_onsite",
        ct_24x7_mode="onsite",
        surgeon_night_mode="onsite",
        oncall_eta_min=0.0,
        blood_storage_night="1",
        ventilator_icu="1",
        stabilization_capable=True,
        pre_audit_night_prob=0.50,
        night_respondent_role="casualty_nurse",
        audit_timestamp_ist="2026-12-12 01:30",
        notes="",
    )
    return replace(base, **overrides)


def test_corridor_graph_includes_talcher_and_monsoon_detour() -> None:
    graph = CorridorGraph()
    assert "TALCHER_MCH" in graph.nodes
    dry_route = graph.shortest_route("DHENKANAL", "BANARPAL", TimeOfDay.NIGHT_2AM, WeatherCondition.DRY)
    cutoff_route = graph.shortest_route("DHENKANAL", "BANARPAL", TimeOfDay.NIGHT_2AM, WeatherCondition.MONSOON_CUTOFF)
    assert cutoff_route["flood_detour_used"] is True
    assert cutoff_route["travel_min"] > dry_route["travel_min"]


def test_clean_round_drive_limits_and_tbi_shock_split() -> None:
    assert DEFAULT_DRIVE_LIMITS.bls_tbi_max_drive_min == 30.0
    assert DEFAULT_DRIVE_LIMITS.bls_shock_max_drive_min == 10.0  # Updated 2026-12-19 per AIIMS Rishikesh review
    assert DEFAULT_DRIVE_LIMITS.als_tbi_max_drive_min == 60.0
    assert DEFAULT_DRIVE_LIMITS.als_shock_max_drive_min == 30.0
    assert DEFAULT_DRIVE_LIMITS.airway_direct_trauma_override_min == 15.0  # Updated 2026-12-19 per review

    graph = CorridorGraph()
    hospitals = load_hospitals()
    amb_bls = nearest_corridor_ambulance("ODAPADA", AmbulanceTier.BLS, graph, TimeOfDay.NIGHT_2AM, WeatherCondition.DRY)
    tbi_res = decide_dispatch("ODAPADA", hospitals, graph, amb_bls, ClinicalState.SEVERE_TBI, TimeOfDay.NIGHT_2AM, WeatherCondition.DRY)
    shock_res = decide_dispatch("ODAPADA", hospitals, graph, amb_bls, ClinicalState.HEMORRHAGIC_SHOCK, TimeOfDay.NIGHT_2AM, WeatherCondition.DRY)
    assert tbi_res["ambulance"]["max_drive_limit_min"] == 30.0
    assert shock_res["ambulance"]["max_drive_limit_min"] == 10.0


def test_deterministic_capability_mapping_and_oncall_eta() -> None:
    onsite = _sample_facility(ct_24x7_mode="onsite", surgeon_night_mode="onsite", oncall_eta_min=0.0)
    oncall = _sample_facility(
        night_audit_status="verified_oncall",
        ct_24x7_mode="oncall_eta",
        surgeon_night_mode="oncall_eta",
        oncall_eta_min=35.0,
    )
    no_blood = _sample_facility(blood_storage_night="0", govt_blood_bank_listed=False)
    unavail = _sample_facility(night_audit_status="unavailable", ct_24x7_mode="unavailable")

    assert onsite.effective_capability_prob(TimeOfDay.NIGHT_2AM, ClinicalState.SEVERE_TBI) == 0.95
    assert oncall.effective_capability_prob(TimeOfDay.NIGHT_2AM, ClinicalState.SEVERE_TBI) == 0.85
    assert oncall.door_to_ct_min(TimeOfDay.NIGHT_2AM) == 50.0
    assert no_blood.effective_capability_prob(TimeOfDay.NIGHT_2AM, ClinicalState.HEMORRHAGIC_SHOCK) == 0.15
    assert unavail.effective_capability_prob(TimeOfDay.NIGHT_2AM, ClinicalState.SEVERE_TBI) == 0.0


def test_unanswered_bounds_and_admin_office_only_handling() -> None:
    admin_no_answer = _sample_facility(
        phone_line_type="admin_office_only",
        night_audit_status="no_answer",
        ct_24x7_mode="no_answer",
        pre_audit_night_prob=0.25,
    )
    assert admin_no_answer.is_audit_line_limitation is True
    assert admin_no_answer.is_night_audited is False
    assert admin_no_answer.effective_capability_prob(TimeOfDay.NIGHT_2AM, ClinicalState.SEVERE_TBI, "baseline") == 0.25
    assert admin_no_answer.effective_capability_prob(TimeOfDay.NIGHT_2AM, ClinicalState.SEVERE_TBI, "pessimistic") == 0.0
    assert admin_no_answer.effective_capability_prob(TimeOfDay.NIGHT_2AM, ClinicalState.SEVERE_TBI, "optimistic") == 1.0


def test_airway_unstable_never_routes_to_unverified_private_transfer_ban() -> None:
    graph = CorridorGraph()
    hospitals = load_hospitals()
    for node in ("BANARPAL", "ODAPADA", "MANGULI", "MERAMANDALI"):
        amb = nearest_corridor_ambulance(node, AmbulanceTier.BLS, graph, TimeOfDay.NIGHT_2AM, WeatherCondition.DRY)
        res = decide_dispatch(node, hospitals, graph, amb, ClinicalState.AIRWAY_UNSTABLE, TimeOfDay.NIGHT_2AM, WeatherCondition.DRY)
        chosen = res["nightcap_choice"]
        if chosen["transfer_ban_locked"]:
            assert chosen["p_capable"] >= DEFAULT_POLICY.theta_capability


def test_flood_cutoff_consistency_and_d1_d2_split_integrity() -> None:
    summary = evaluate_corridor_scenarios()
    assert summary["total_scenarios"] == 9 * 3 * 2 * 4
    rain = summary["tier3_affected_monsoon_rain"]
    cutoff = summary["tier3_affected_monsoon_cutoff"]

    # Flood cutoff must strictly degrade (never improve) mean absolute definitive-care time vs Monsoon Rain
    assert cutoff["mean_base_min"] > rain["mean_base_min"]
    assert cutoff["mean_nightcap_min"] > rain["mean_nightcap_min"]
    assert summary["flood_cutoff_impact"]["mean_hub_reroute_delta_min"] > 0.0

    # D1 (Saved > 0) and D2 (Saved <= 0) must be disjoint and strictly obey sign partition
    wins = summary["policy_fallback_wins"]
    losses = summary["loss_cases"]
    assert len(wins) > 0 and len(losses) > 0
    assert all(w["expected_minutes_saved"] > 0 for w in wins)
    assert all(l["expected_minutes_saved"] <= 0 for l in losses)
    assert len(summary["cad_hygiene_excluded_non_trauma"]) == 2
    assert summary["private_transfer_ban_traps_avoided"] > 0

    pareto = sweep_fleet_depletion_pareto()
    assert len(pareto) == 6
    assert "baseline_fleet_gt_120m_pct" in pareto[0]
    assert "fleet_depletion_gt_120m_pct" in pareto[0]
    assert "delta_fleet_gt_120m_pct" in pareto[0]
    assert len(sweep_theta_delta()) == 15


def test_validate_audit_passes_clean_csv_and_flags_bad_rows(tmp_path: Path) -> None:
    clean = validate_audit_csv()
    assert clean["valid"] is True
    assert clean["errors"] == []
    assert clean["progress"]["total_facilities"] == 28

    bad_csv = tmp_path / "bad_audit.csv"
    src_csv = Path(__file__).resolve().parent.parent / "data" / "hospitals_nh55_audit.csv"
    with src_csv.open("r", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fieldnames = list(rows[0].keys())
    rows[0]["ct_24x7_mode"] = "maybe_later"
    rows[1]["oncall_eta_min"] = "abc"
    rows[2]["audit_timestamp_ist"] = "not-a-date"
    with bad_csv.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)

    bad_res = validate_audit_csv(bad_csv)
    assert bad_res["valid"] is False
    assert any("Row 2" in e and "ct_24x7_mode" in e for e in bad_res["errors"])
    assert any("Row 3" in e and "oncall_eta_min" in e for e in bad_res["errors"])
    assert any("Row 4" in e and "audit_timestamp_ist" in e for e in bad_res["errors"])


def test_export_all_and_cli_flags(tmp_path: Path) -> None:
    graph = CorridorGraph()
    hospitals = load_hospitals()
    out_files = export_all_artifacts(hospitals=hospitals, graph=graph, output_dir=tmp_path)
    names = {p.name for p in out_files}
    expected = {
        "nh55_108_cad_pack.geojson",
        "nh55_108_cad_pack.csv",
        "nh55_emt_rule_card.html",
        "policy_fallback_wins.csv",
        "loss_cases.csv",
        "pareto_fleet_tradeoff.csv",
        "1_paper_pmjay_vs_2am_readiness.svg",
        "2_dry_vs_rain_vs_flood_care_time.svg",
        "3_delta_bls_fleet_depletion_pareto.svg",
    }
    assert expected.issubset(names)
    for p in out_files:
        assert p.exists() and p.stat().st_size > 0
        if p.suffix in {".html", ".svg"}:
            txt = p.read_text(encoding="utf-8").lower()
            # Offline SVG charts use standard SVG namespace http://www.w3.org/2000/svg only
            cleaned = txt.replace("http://www.w3.org/2000/svg", "")
            assert "http://" not in cleaned
            assert "https://" not in cleaned

    res = subprocess.run(
        [sys.executable, "run_demo.py", "--validate-audit"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0
    assert "VALIDATION PASSED" in res.stdout


def test_offline_html_integrity_and_cad_exports() -> None:
    graph = CorridorGraph()
    hospitals = load_hospitals()
    geojson = export_108_cad_geojson(hospitals, graph)
    assert geojson["type"] == "FeatureCollection"
    assert len(geojson["features"]) == len(hospitals)
    assert "phone_line_type" in geojson["features"][0]["properties"]

    csv_text = export_108_cad_csv(hospitals)
    assert "transfer_ban_locked_108" in csv_text
    assert "audit_line_limitation" in csv_text

    card_html = render_laminated_rule_card_html(hospitals, graph)
    assert "http://" not in card_html.lower()
    assert "https://" not in card_html.lower()
    assert "NIGHTCAP_BYPASS_TO_DEFINITIVE" not in card_html
    assert "DRIVE_LIMIT_FALLBACK_GOVT_STAB" not in card_html

    client = TestClient(app)
    home_resp = client.get("/")
    assert home_resp.status_code == 200
    assert "http://" not in home_resp.text.lower()
    assert "https://" not in home_resp.text.lower()

    assert client.get("/api/health").status_code == 200
    assert client.get("/api/decide?crash_node=BANARPAL&clinical_state=SEVERE_TBI").status_code == 200
    assert client.get("/api/evaluate").status_code == 200
    assert client.get("/api/export/cad.geojson").status_code == 200
    assert client.get("/api/export/cad.csv").status_code == 200
    assert client.get("/rule-card").status_code == 200
