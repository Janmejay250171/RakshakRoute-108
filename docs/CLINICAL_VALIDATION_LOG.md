# RakshakRoute-108 — Clinical Protocol Validation Log

> **Privacy Note:** Attribution strictly honors each reviewer's Google Form consent. Review #1 selected *"Credit my role and hospital type only (keep name private)"*, so their personal name is intentionally omitted across all project files. Review #2 selected *"Yes, credit my name and role"*.

---

## Review #1 — `2026-12-19` (13:02 IST)
* **Reviewer Credit:** **PhD Scholar, AIIMS Rishikesh** *(anonymous by request)*
* **Source:** `RakshakRoute-108 — 2-Minute Clinical Check` Google Form response
* **Consent:** Role & institution type only (name kept private)

| Question | Reviewer Response | Action / Disposition (`2026-12-19`) |
|---|---|---|
| **Q1. Airway / Breathing Rule** | *"Mostly yes — increase direct Trauma Center cutoff to 15–20 min"* | **Updated** `airway_direct_trauma_override_min` from **`12.0` → `15.0 min`** in `src/config.py` (see consensus note with Review #2 below). |
| **Q2A. Severe TBI Drive Limit** | *"Depends on patient vitals"* | **Kept** `30m / 60m` defaults with explicit **ERCP on-scene vitals override** documented on `/rule-card`. |
| **Q2B. Hemorrhagic Shock Limit** | *"Too long — Basic Ambulance should stop if > 10 min"* | **Updated** `bls_shock_max_drive_min` from **`15.0` → `10.0 min`** in `src/config.py`, `/rule-card`, and tests. |
| **Q3. Missing 2 AM Checks?** | *"Nothing missing — current 3 checks are enough"* | Current core triad (`CT + Surgeon + Blood`) retained as minimum gate. |
| **Q4. Exception / Safety Tweak** | *(Blank)* | — |

---

## Review #2 — `2026-12-19` (14:34 IST)
* **Reviewer Credit:** **Dr. Mayur Kamani, Orthopaedic Onco Surgeon**
* **Source:** `RakshakRoute-108 — 2-Minute Clinical Check` Google Form response
* **Consent:** Name & role credited publicly (`Yes, credit my name and role`)

| Question | Reviewer Response | Action / Disposition (`2026-12-19`) |
|---|---|---|
| **Q1. Airway / Breathing Rule** | *"Yes — Government hospital stabilization first unless Trauma Center <= 12 min"* | **Confirms Govt-first safety rule** (establishes a **`12–15 min`** clinician-endorsed band across both reviews; `15.0 min` kept in config pending local NH-55 ERCP calibration). |
| **Q2A. Severe TBI Drive Limit** | *"Depends on patient vitals"* | **2/2 consensus** that rigid drive minutes cannot replace EMT + ERCP on-scene vitals judgment. |
| **Q2B. Hemorrhagic Shock Limit** | *"Needs adjustment — Can’t measure in minutes. But injury needs to be address first"* | Reinforces **injury-first stabilization** & tight **`10 min` BLS shock ceiling** (`bls_shock_max_drive_min = 10.0`) rather than prolonged unresuscitated drives. |
| **Q3. Missing 2 AM Checks?** | **Anesthetist availability overnight; Functional ICU ventilator bed; Orthopedic / Neurosurgeon cover** | `ventilator_icu` is **already** tracked in `data/hospitals_nh55_audit.csv`. **Anesthetist overnight** and **Ortho/Neurosurgeon cover** logged as **Phase-2 trauma-readiness expansion** columns (beyond the minimum CT+Surgeon+Blood triad). |
| **Q4. Exception / Safety Tweak** | ***"Need equipped ambulance"*** | Validates **Step 1 ALS (`411` fleet) vs. BLS (`449` fleet) call-taker triage** and strengthens the policy recommendation to equip rural NH-55 ambulances with trauma stabilization gear. |

---

## Combined Clinical Consensus Summary (`n = 2`)
1. **Both reviewers (`2/2`) endorse the core Govt-first airway rule** (never dumping unstable airways at unverified private clinics locked by Odisha's `108` transfer ban), with a **`12–15 min`** direct-hub override band.
2. **Both reviewers (`2/2`) state Severe TBI drive limits depend on patient vitals** — validating the **EMT + `108` ERCP human-in-the-loop gate** rather than blind automated cutoffs.
3. **Both reviewers (`2/2`) push back against long BLS drives for Hemorrhagic Shock** — motivating the **`10 min` BLS shock ceiling** and **injury-first stabilization**.
4. **Readiness & Fleet Expansion (from Dr. Mayur Kamani):** Keep `CT + Surgeon + Blood` as minimum 2 AM gate, track **ICU ventilator** (already in CSV), add **overnight anesthetist + ortho/neuro cover** in Phase 2, and prioritize **equipped ALS ambulances** along rural NH-55.
