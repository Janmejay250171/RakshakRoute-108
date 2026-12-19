"""3-Layer NH-55 hospital capability audit loader and deterministic readiness engine."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from src.config import ClinicalState, TimeOfDay

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
SensitivityMode = Literal["baseline", "pessimistic", "optimistic"]

UNVERIFIED_STATUSES = {"pending_audit", "no_answer", "refused", "unknown"}


@dataclass
class HospitalFacility:
    facility_id: str
    name: str
    district: str
    node_id: str
    ownership: str  # "govt" | "pmjay_private"
    facility_type: str
    access_spur_min: float
    pmjay_gjay_empanelled: bool
    govt_blood_bank_listed: bool
    phone: str
    phone_line_type: str  # "casualty_24x7" | "hospital_reception" | "admin_office_only" | "unknown"
    night_direct_number: str
    day_audit_status: str
    night_audit_status: str
    ct_24x7_mode: str  # "onsite" | "oncall_eta" | "unavailable" | "no_answer" | "refused" | "none" | "unknown"
    surgeon_night_mode: str
    oncall_eta_min: float
    blood_storage_night: str
    ventilator_icu: str
    stabilization_capable: bool
    pre_audit_night_prob: float
    night_respondent_role: str
    audit_timestamp_ist: str
    notes: str

    @property
    def is_transfer_ban_locked(self) -> bool:
        """Odisha Dec 2026 directive bars 108 inter-facility transfer OUT of empanelled private clinics."""
        return self.ownership == "pmjay_private"

    @property
    def is_audit_line_limitation(self) -> bool:
        """True when a 2 AM non-answer hit an admin-only phone line rather than Casualty/ER."""
        return self.phone_line_type == "admin_office_only" and (
            self.night_audit_status in {"no_answer", "pending_audit"}
            or self.ct_24x7_mode == "no_answer"
        )

    @property
    def is_night_audited(self) -> bool:
        return (
            self.night_audit_status in {"verified_onsite", "verified_oncall", "stabilization_only", "unavailable"}
            and self.ct_24x7_mode not in {"no_answer", "refused", "unknown"}
        )

    def _is_missing_or_unanswered(self) -> bool:
        return (
            self.night_audit_status in UNVERIFIED_STATUSES
            or self.ct_24x7_mode in {"no_answer", "refused", "unknown"}
            or self.surgeon_night_mode in {"no_answer", "refused", "unknown"}
        )

    def _derive_audited_night_capability(self, clinical_state: ClinicalState) -> float:
        """Deterministically derive 2 AM trauma readiness from audited objective columns."""
        if self.night_audit_status == "unavailable":
            return 0.0
        if self.ct_24x7_mode == "unavailable" or self.surgeon_night_mode == "unavailable":
            return 0.0
        if (
            self.night_audit_status == "stabilization_only"
            or self.ct_24x7_mode == "none"
            or self.surgeon_night_mode == "none"
        ):
            return 0.0

        has_ct = self.ct_24x7_mode in {"onsite", "oncall_eta"}
        has_surgeon = self.surgeon_night_mode in {"onsite", "oncall_eta"}
        if not (has_ct and has_surgeon):
            return 0.0

        # Both CT and surgeon confirmed available; oncall_eta_min is added directly in door_to_ct_min
        base = 0.95 if (self.ct_24x7_mode == "onsite" and self.surgeon_night_mode == "onsite") else 0.85

        if clinical_state == ClinicalState.HEMORRHAGIC_SHOCK:
            has_blood = self.blood_storage_night == "1" or self.govt_blood_bank_listed
            if not has_blood:
                return 0.15
        return base

    def effective_capability_prob(
        self,
        time_of_day: TimeOfDay,
        clinical_state: ClinicalState,
        sensitivity: SensitivityMode = "baseline",
    ) -> float:
        """Return deterministic capability (or strict [0, 1] bounds for unverified/no_answer rows)."""
        if self.facility_type == "private_eye_specialty":
            return 0.0

        if clinical_state == ClinicalState.MINOR:
            return 0.98 if self.stabilization_capable else 0.0

        if clinical_state == ClinicalState.AIRWAY_UNSTABLE:
            if self.facility_type in {"tertiary_mch", "private_trauma", "medical_college", "dhh"}:
                return 0.95
            return 0.85 if self.stabilization_capable else 0.0

        # Severe TBI or Hemorrhagic Shock
        if time_of_day == TimeOfDay.DAY:
            if self.facility_type == "chc":
                return 0.10
            day_boost = 0.25 if self.facility_type in {"dhh", "medical_college", "private_multispecialty"} else 0.10
            return round(min(0.98, self.pre_audit_night_prob + day_boost), 3)

        # NIGHT_2AM
        if self.is_night_audited and not self._is_missing_or_unanswered():
            return round(self._derive_audited_night_capability(clinical_state), 3)

        # Unaudited, no_answer, or refused -> strict [0.0, 1.0] sensitivity bounds (never fake precision)
        if sensitivity == "pessimistic":
            return 0.0
        if sensitivity == "optimistic":
            return 1.0

        # Baseline uses transparent Layer-1 structural prior; admin_office_only non-answer
        # keeps its Layer-1 prior and flags audit_line_limitation rather than marking ER closed.
        p = self.pre_audit_night_prob
        if clinical_state == ClinicalState.HEMORRHAGIC_SHOCK:
            has_blood = self.blood_storage_night == "1" or self.govt_blood_bank_listed
            if not has_blood:
                p *= 0.40
        return round(min(max(p, 0.0), 1.0), 3)

    def door_to_ct_min(self, time_of_day: TimeOfDay) -> float:
        """Compute door-to-CT/intervention minutes, adding audited oncall_eta_min directly."""
        if self.ct_24x7_mode == "onsite":
            return 12.0 if time_of_day == TimeOfDay.DAY else 15.0
        if self.ct_24x7_mode in {"oncall_eta", "oncall"}:
            return 15.0 + self.oncall_eta_min
        if self.facility_type in {"tertiary_mch", "private_trauma", "medical_college"}:
            return 15.0 if time_of_day == TimeOfDay.DAY else 20.0
        if self.facility_type == "dhh":
            return 18.0 if time_of_day == TimeOfDay.DAY else 25.0
        return 30.0


def load_hospitals(csv_path: Path | None = None) -> list[HospitalFacility]:
    path = csv_path or (DATA_DIR / "hospitals_nh55_audit.csv")
    facilities: list[HospitalFacility] = []
    with path.open("r", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            oncall_raw = row.get("oncall_eta_min", "").strip()
            facilities.append(
                HospitalFacility(
                    facility_id=row["facility_id"].strip(),
                    name=row["name"].strip(),
                    district=row["district"].strip(),
                    node_id=row["node_id"].strip(),
                    ownership=row["ownership"].strip(),
                    facility_type=row["facility_type"].strip(),
                    access_spur_min=float(row.get("access_spur_min", "2.0").strip() or 2.0),
                    pmjay_gjay_empanelled=row["pmjay_gjay_empanelled"].strip() == "1",
                    govt_blood_bank_listed=row["govt_blood_bank_listed"].strip() == "1",
                    phone=row["phone"].strip(),
                    phone_line_type=row.get("phone_line_type", "unknown").strip(),
                    night_direct_number=row.get("night_direct_number", "").strip(),
                    day_audit_status=row["day_audit_status"].strip(),
                    night_audit_status=row["night_audit_status"].strip(),
                    ct_24x7_mode=row["ct_24x7_mode"].strip(),
                    surgeon_night_mode=row["surgeon_night_mode"].strip(),
                    oncall_eta_min=float(oncall_raw) if oncall_raw else 30.0,
                    blood_storage_night=row["blood_storage_night"].strip(),
                    ventilator_icu=row["ventilator_icu"].strip(),
                    stabilization_capable=row["stabilization_capable"].strip() == "1",
                    pre_audit_night_prob=float(row["pre_audit_night_prob"].strip()),
                    night_respondent_role=row["night_respondent_role"].strip(),
                    audit_timestamp_ist=row["audit_timestamp_ist"].strip(),
                    notes=row["notes"].strip(),
                )
            )
    return facilities


def summarize_audit_coverage(facilities: list[HospitalFacility]) -> dict[str, int]:
    total = len(facilities)
    day_audited = sum(
        1 for f in facilities if f.day_audit_status not in {"pending_audit", "no_answer", "refused", "unknown"}
    )
    audited = sum(1 for f in facilities if f.is_night_audited)
    no_answer_or_refused = sum(1 for f in facilities if f.night_audit_status in {"no_answer", "refused"})
    admin_line_limited = sum(1 for f in facilities if f.is_audit_line_limitation)
    pending = sum(1 for f in facilities if f.night_audit_status == "pending_audit")
    pmjay_private = sum(1 for f in facilities if f.is_transfer_ban_locked)
    non_trauma_paper_traps = sum(1 for f in facilities if f.facility_type == "private_eye_specialty")
    return {
        "total_facilities": total,
        "day_audited_count": day_audited,
        "night_audited_count": audited,
        "no_answer_or_refused_count": no_answer_or_refused,
        "admin_line_limitation_count": admin_line_limited,
        "pending_audit_count": pending,
        "pmjay_private_transfer_ban_count": pmjay_private,
        "non_trauma_paper_empanelled_count": non_trauma_paper_traps,
    }


ALLOWED_OWNERSHIP = {"govt", "pmjay_private"}
ALLOWED_PHONE_LINE_TYPES = {"casualty_24x7", "hospital_reception", "admin_office_only", "unknown"}
ALLOWED_DAY_STATUSES = {
    "publicly_documented_tertiary",
    "verified_onsite",
    "verified_oncall",
    "stabilization_only",
    "unavailable",
    "no_answer",
    "refused",
    "pending_audit",
}
ALLOWED_NIGHT_STATUSES = {
    "verified_onsite",
    "verified_oncall",
    "stabilization_only",
    "unavailable",
    "no_answer",
    "refused",
    "pending_audit",
}
ALLOWED_STAFF_MODES = {"onsite", "oncall_eta", "unavailable", "no_answer", "refused", "none", "unknown"}
ALLOWED_BINARY_FLAGS = {"0", "1", "unknown"}


def _is_valid_timestamp(ts: str) -> bool:
    if ts == "pending":
        return True
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            datetime.strptime(ts, fmt)
            return True
        except ValueError:
            continue
    return False


def validate_audit_csv(csv_path: Path | None = None) -> dict[str, Any]:
    """Validate hospitals_nh55_audit.csv against allowed enums, numeric ranges, and timestamps."""
    path = csv_path or (DATA_DIR / "hospitals_nh55_audit.csv")
    errors: list[str] = []
    warnings: list[str] = []

    with path.open("r", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for csv_row_num, row in enumerate(reader, start=2):
            fid = (row.get("facility_id") or "").strip() or f"ROW_{csv_row_num}"
            ownership = (row.get("ownership") or "").strip()
            line_type = (row.get("phone_line_type") or "").strip()
            day_st = (row.get("day_audit_status") or "").strip()
            night_st = (row.get("night_audit_status") or "").strip()
            ct_mode = (row.get("ct_24x7_mode") or "").strip()
            surg_mode = (row.get("surgeon_night_mode") or "").strip()
            blood = (row.get("blood_storage_night") or "").strip()
            icu = (row.get("ventilator_icu") or "").strip()
            eta_raw = (row.get("oncall_eta_min") or "").strip()
            ts = (row.get("audit_timestamp_ist") or "").strip()

            if ownership not in ALLOWED_OWNERSHIP:
                errors.append(f"Row {csv_row_num} ({fid}): invalid ownership '{ownership}'")
            if line_type not in ALLOWED_PHONE_LINE_TYPES:
                errors.append(f"Row {csv_row_num} ({fid}): invalid phone_line_type '{line_type}'")
            if day_st not in ALLOWED_DAY_STATUSES:
                errors.append(f"Row {csv_row_num} ({fid}): invalid day_audit_status '{day_st}'")
            if night_st not in ALLOWED_NIGHT_STATUSES:
                errors.append(f"Row {csv_row_num} ({fid}): invalid night_audit_status '{night_st}'")
            if ct_mode not in ALLOWED_STAFF_MODES:
                errors.append(f"Row {csv_row_num} ({fid}): invalid ct_24x7_mode '{ct_mode}'")
            if surg_mode not in ALLOWED_STAFF_MODES:
                errors.append(f"Row {csv_row_num} ({fid}): invalid surgeon_night_mode '{surg_mode}'")
            if blood not in ALLOWED_BINARY_FLAGS:
                errors.append(f"Row {csv_row_num} ({fid}): invalid blood_storage_night '{blood}'")
            if icu not in ALLOWED_BINARY_FLAGS:
                errors.append(f"Row {csv_row_num} ({fid}): invalid ventilator_icu '{icu}'")

            if eta_raw:
                try:
                    eta_val = float(eta_raw)
                    if not (0.0 <= eta_val <= 240.0):
                        errors.append(f"Row {csv_row_num} ({fid}): oncall_eta_min '{eta_raw}' out of range [0, 240]")
                except ValueError:
                    errors.append(f"Row {csv_row_num} ({fid}): non-numeric oncall_eta_min '{eta_raw}'")

            if not _is_valid_timestamp(ts):
                errors.append(
                    f"Row {csv_row_num} ({fid}): malformed audit_timestamp_ist '{ts}' "
                    "(use 'pending' or 'YYYY-MM-DD HH:MM')"
                )

            if night_st == "verified_oncall" and not eta_raw:
                warnings.append(f"Row {csv_row_num} ({fid}): night_audit_status is verified_oncall but oncall_eta_min is blank")
            if night_st != "pending_audit" and ts == "pending":
                warnings.append(f"Row {csv_row_num} ({fid}): night_audit_status is '{night_st}' but audit_timestamp_ist is still 'pending'")

    facilities = load_hospitals(path) if not errors else []
    progress = summarize_audit_coverage(facilities) if facilities else {}
    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "progress": progress,
    }
