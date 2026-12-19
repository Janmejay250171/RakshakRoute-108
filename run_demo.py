"""One-command reproducible CLI, validator, exporter, and workbench launcher for RakshakRoute-108."""

from __future__ import annotations

import argparse
import sys
import webbrowser

import uvicorn

from src.cad_export import export_all_artifacts
from src.config import DEFAULT_POLICY
from src.corridor_graph import CorridorGraph
from src.counterfactual import evaluate_corridor_scenarios, sweep_fleet_depletion_pareto
from src.hospital_audit import load_hospitals, summarize_audit_coverage, validate_audit_csv


def print_audit_validation() -> int:
    result = validate_audit_csv()
    print("=" * 88)
    print("RakshakRoute-108 — Hospital Audit CSV Validator (data/hospitals_nh55_audit.csv)")
    print("=" * 88)
    if result["errors"]:
        print(f"VALIDATION FAILED ({len(result['errors'])} error(s)):")
        for err in result["errors"]:
            print(f"  [ERROR] {err}")
    else:
        print("VALIDATION PASSED: 0 schema, enum, numeric, or timestamp errors.")

    if result["warnings"]:
        print(f"\nWarnings ({len(result['warnings'])}):")
        for warn in result["warnings"]:
            print(f"  [WARN]  {warn}")

    p = result["progress"]
    if p:
        print(
            f"\nAudit Progress: {p['day_audited_count']}/{p['total_facilities']} day-audited | "
            f"{p['night_audited_count']}/{p['total_facilities']} night-audited | "
            f"{p['admin_line_limitation_count']} admin-line-limited | "
            f"{p['no_answer_or_refused_count']} no_answer/refused"
        )
    print("=" * 88)
    return 0 if result["valid"] else 1


def print_cli_report() -> None:
    graph = CorridorGraph()
    hospitals = load_hospitals()
    audit = summarize_audit_coverage(hospitals)
    summary = evaluate_corridor_scenarios(hospitals=hospitals, graph=graph, policy=DEFAULT_POLICY)
    pareto = sweep_fleet_depletion_pareto(hospitals=hospitals, graph=graph, theta=DEFAULT_POLICY.theta_capability)

    dry = summary["tier3_affected_dry_night"]
    rain = summary["tier3_affected_monsoon_rain"]
    cutoff = summary["tier3_affected_monsoon_cutoff"]
    fc = summary["flood_cutoff_impact"]
    excluded = summary["cad_hygiene_excluded_non_trauma"]

    print("=" * 92)
    print(f"RakshakRoute-108 — {graph.corridor_name}")
    print("=" * 92)
    print(
        f"Facilities: {audit['total_facilities']} | Answered/day-audited: {audit['day_audited_count']} "
        f"| Night-verified: {audit['night_audited_count']} | Partial/pending: {audit['pending_audit_count']} "
        f"| No answer/invalid #: {audit['no_answer_or_refused_count']} | Admin-line limited: {audit['admin_line_limitation_count']}"
    )
    print(
        f"CAD Hygiene Pre-Filter: {len(excluded)} non-trauma clinics auto-excluded from raw PM-JAY list "
        f"({', '.join(excluded)})"
    )

    print("\n--- (A) STRATIFIED IMPACT: AFFECTED BLACK SPOTS (SEVERE TBI & HEMORRHAGIC SHOCK) ---")
    print(
        f"{'Condition':<24} {'N':>4} {'Base Mean':>10} {'NC Mean':>10} {'Saved Mean':>11} "
        f"{'Median':>8} {'dP(>60m)':>9} {'dP(>90m)':>9}"
    )
    for label, row in (
        ("Night 2AM (Dry)", dry),
        ("Night 2AM (Monsoon Rain)", rain),
        ("Night 2AM (Flood Cutoff)", cutoff),
    ):
        print(
            f"{label:<24} {row['count']:>4} {row['mean_base_min']:>9.1f}m {row['mean_nightcap_min']:>9.1f}m "
            f"{row['mean_min_saved']:>+10.2f}m {row['median_min_saved']:>+7.2f}m "
            f"{row['p_gt_60m_reduction']:>9.3f} {row['p_gt_90m_reduction']:>9.3f}"
        )
    print(
        f"Flood Cutoff Reroute Impact vs Rain: Base +{fc['base_degradation_vs_rain_min']:.1f}m / "
        f"RakshakRoute-108 +{fc['nightcap_degradation_vs_rain_min']:.1f}m slower | "
        f"Rerouted nodes: {', '.join(fc['rerouted_blackspots']) or 'None'} "
        f"(mean hub detour +{fc['mean_hub_reroute_delta_min']:.1f}m, max +{fc['max_hub_reroute_delta_min']:.1f}m; "
        f"extra drive-limit fallbacks: {fc['extra_cutoff_fallbacks']})"
    )

    print("\n--- (B) DEC 2026 ODISHA 108 PRIVATE TRANSFER-BAN DEAD ENDS AVOIDED ---")
    print(
        f"Plausible general/multispecialty PM-JAY private traps avoided: "
        f"{summary['private_transfer_ban_traps_avoided']} / {summary['total_scenarios']} scenarios"
    )

    print(f"\n--- (C) FLEET-DEPLETION PARETO TABLE (theta = {DEFAULT_POLICY.theta_capability:.2f}) ---")
    print(
        f"{'delta_BLS':>9} {'delta_ALS':>9} {'Saved Mean':>11} {'Median':>9} "
        f"{'Bypass %':>9} {'Base >120m':>11} {'Rakshak >120m':>15} {'Delta (+%)':>11}"
    )
    for p in pareto:
        print(
            f"{p['delta_bls_min']:>8.0f}m {p['delta_als_min']:>8.0f}m "
            f"{p['tier3_affected_dry_mean_saved']:>+10.2f}m {p['tier3_affected_dry_median_saved']:>+8.2f}m "
            f"{p['bypass_rate_pct']:>8.1f}% {p['baseline_fleet_gt_120m_pct']:>10.1f}% "
            f"{p['fleet_depletion_gt_120m_pct']:>14.1f}% {p['delta_fleet_gt_120m_pct']:>+10.1f}%"
        )

    print(f"\n--- (D1) POLICY FALLBACK WINS (Saved > 0; avoids Private 108 Transfer-Ban: {summary['policy_fallback_wins_count']} cases) ---")
    print(f"{'Black Spot':<30} {'Cond.':<15} {'Tier':<4} {'State':<18} {'Base->NC':>15} {'Saved':>7}  {'Chosen'}")
    for w in summary["policy_fallback_wins"]:
        print(
            f"{w['blackspot'][:29]:<30} {w['weather'][:14]:<15} {w['tier']:<4} "
            f"{w['state'][:17]:<18} {w['nearest_expected_min']:>6.1f}->{w['chosen_expected_min']:>5.1f}m "
            f"{w['expected_minutes_saved']:>+6.1f}m  {w['chosen'][:26]}"
        )

    print(f"\n--- (D2) TRUE LOSS & NEUTRAL CASES (Saved <= 0: {summary['loss_or_fallback_cases_count']} cases) ---")
    print(f"{'Black Spot':<30} {'Cond.':<15} {'Tier':<4} {'State':<18} {'Base->NC':>15} {'Saved':>7}  {'Code'}")
    for lc in summary["loss_cases"]:
        print(
            f"{lc['blackspot'][:29]:<30} {lc['weather'][:14]:<15} {lc['tier']:<4} "
            f"{lc['state'][:17]:<18} {lc['nearest_expected_min']:>6.1f}->{lc['chosen_expected_min']:>5.1f}m "
            f"{lc['expected_minutes_saved']:>+6.1f}m  {lc['decision_code']}"
        )

    print("-" * 92)
    print(summary["fallback_sign_note"])
    print(summary["mortality_literature_note"])
    print("=" * 92)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run RakshakRoute-108 CLI audit, export pipeline, and workbench.")
    parser.add_argument("--report-only", action="store_true", help="Print stratified corridor report and exit.")
    parser.add_argument("--validate-audit", action="store_true", help="Validate hospitals_nh55_audit.csv and exit.")
    parser.add_argument("--export-all", action="store_true", help="Export all offline submission files into exports/ and exit.")
    parser.add_argument("--port", type=int, default=8000, help="Workbench HTTP port.")
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open browser.")
    args = parser.parse_args()

    if args.validate_audit:
        sys.exit(print_audit_validation())

    if args.export_all:
        graph = CorridorGraph()
        hospitals = load_hospitals()
        files = export_all_artifacts(hospitals=hospitals, graph=graph, policy=DEFAULT_POLICY)
        print(f"Exported {len(files)} offline submission artifacts into exports/:")
        for f in files:
            print(f"  - {f}")
        return

    print_cli_report()
    if args.report_only:
        return

    url = f"http://127.0.0.1:{args.port}"
    print(f"\nLaunching offline-capable RakshakRoute-108 Workbench at {url} ...")
    print("  - Interactive Workbench : /")
    print("  - 108 CAD GeoJSON       : /api/export/cad.geojson")
    print("  - 108 CAD CSV           : /api/export/cad.csv")
    print("  - 1-Page EMT Rule Card  : /rule-card\n")
    if not args.no_browser:
        webbrowser.open(url)
    uvicorn.run("src.app:app", host="127.0.0.1", port=args.port, log_level="info")


if __name__ == "__main__":
    main()
