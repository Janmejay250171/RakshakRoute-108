# RakshakRoute-108 — 1-Page Clinical Protocol Review Form (For ER Physician / 108 EMT)

**Reviewer Name & Role:** __________________________  **Hospital / 108 Unit:** __________________________  
**Date:** __________________________

> **Context:** Along rural NH-55 (Cuttack–Dhenkanal–Angul–Talcher), Odisha NHM's `108` directive allows transport to Govt facilities or AB PM-JAY/GJAY private hospitals, **but bars `108` from shifting a patient out of an empanelled private hospital after initial stabilization.** We built a pre-hospital destination decision aid for EMTs + `108` ERCP physicians and need your clinical critique on **4 specific rules**.

---

## 1. On-Scene Vitals Gate (EMT + ERCP Decision Step)
* **Tier 1 (`Minor / Stable Vitals`):** Nearest facility (prevents tertiary ER overload).
* **Tier 2 (`Airway Compromised / Uncontrolled External Bleeding / Imminent Arrest`):** Route to **nearest Government CHC/SDH** for immediate airway/resuscitation stabilization (`NEVER` an unverified private clinic locked by the `108` transfer ban), *unless* a verified 24×7 trauma hub is **≤ 12 min** away.
* **Tier 3 (`Severe TBI: GCS ≤ 13` OR `Hemorrhagic Shock: SBP < 90 mmHg`, with Patent Airway):** Bypass stabilization-only facilities if a verified 24×7 `CT + OT + Blood` center is within the drive-time ceiling below.

**Q1:** Do you agree with using **Govt CHC/SDH first** (instead of unverified private clinics) for Tier-2 unstable airways, and is `12 min` a safe direct-override threshold?  
`[ ] Approve`   `[ ] Modify to ____ min`   Comments: ________________________________________________

---

## 2. Separate Drive-Time Ceilings: Severe TBI vs. Hemorrhagic Shock (`BLS` vs. `ALS`)
*(Note: Exposed as tunable parameters in `src/config.py`)*

| Clinical State (Patent Airway) | **BLS Ambulance** Max Direct Drive | **ALS Ambulance** Max Direct Drive | Clinical Rationale |
|---|---:|---:|---|
| **Severe TBI (`GCS ≤ 13`)** | **30 min** | **60 min** | BLS lacks advanced airway/ventilation; ALS sustains oxygenation/airway en route to 24×7 CT + neuro/trauma OT. |
| **Hemorrhagic Shock (`SBP < 90`)** | **15 min** | **30 min** | BLS cannot give IV fluids/TXA/blood; prolonged unresuscitated shock risks arrest before arrival. |

**Q2:** Are **`30 / 15 min` (BLS)** and **`60 / 30 min` (ALS)** clinically safe operational ceilings for rural NH-55, or what values do you recommend?  
`[ ] Approve as-is`   `[ ] Suggest BLS TBI: ___m, BLS Shock: ___m, ALS TBI: ___m, ALS Shock: ___m`

---

## 3. Night Trauma Readiness Definition
A facility is classified as **24×7 Definitive Trauma Ready** at 2:00 AM only when **ALL** of the following are verified:
1. CT scanner + technician physically on-campus (`onsite`) OR verified `oncall_eta` (with arrival minutes added directly to door-to-CT time),
2. General/trauma surgeon physically on duty or verified `oncall_eta`,
3. Active overnight blood storage / cross-match (strictly required for `Hemorrhagic Shock`).

**Q3:** Is anything critical missing from this minimum 2 AM capability checklist (e.g., anesthetist availability, ICU ventilator)?  
Comments: _______________________________________________________________________________________

---

## 4. Safety & Medico-Legal Exceptions
**Q4:** Are there any specific clinical situations along NH-55 where bypassing an unverified facility adds unacceptable risk even under Tier-3 rules?  
Comments: _______________________________________________________________________________________
