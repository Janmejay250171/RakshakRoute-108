# RakshakRoute-108 — Dated Project Progression Log

Chronological log tracking codebase builds, real NH-55 field audits, clinical validation, and next milestones.

---

## `2026-12-12` — Initial Build & Audit Kits
* Built **18-node, 21-edge NH-55 highway corridor graph** (`Cuttack – Dhenkanal – Angul – Talcher`) with construction-zone speeds (`30/23 km/h`) and monsoon flood-cutoff detours (`Haldiabahal`, `Kharakprasad`, `Meramandali`).
* Registered **28 real NH-55 hospitals** (`13` Govt, `15` PM-JAY/GJAY private including `2` eye-only clinics auto-excluded by CAD hygiene filter, `6` `admin_office_only` phone lines, `2` missing public phones).
* Implemented Unified Equations 1–3, deterministic capability derivation (`src/hospital_audit.py`), CSV validator, counterfactual/Pareto evaluator, zero-CDN FastAPI workbench, CAD GeoJSON/CSV exports, 3 standalone SVG charts, printable EMT rule card, and `9/9` passing `pytest` tests.
* Generated Call Directory PDF, Excel Call Tracker (`.xlsx`), 3-language phone script (Odia/Hindi/EN), clinical review form, and 2 Google Apps Scripts for form collection.

---

## `2026-12-18` — Interactive Project Showcase PDF & QA Audit
* Re-ran `pytest` (`9/9` passing) and `--validate-audit` (`0` errors; `2/28` day-documented, `0/28` night-audited).
* Built **10-page interactive A4 landscape PDF** (`docs/RakshakRoute_108_Work_Showcase_Interactive.pdf`) with live FastAPI screenshots, vector NH-55 map, SVG charts, codebase effort inventory, and non-submission roadmap.

---

## `2026-12-19` — Real NH-55 Field Call Audit & Clinical Protocol Review
### 1. First-Pass Hospital Phone Audit (`28/28` Attempted)
Logged from `NH55_Hospital_Call_Tracker.xlsx` into `data/hospitals_nh55_audit.csv` (`audit_timestamp_ist = 2026-12-19`):
* **Answered (Full): `7 / 28` (`25.0%`)**
  * `Samal Care Pvt. Ltd.` (Angul, PM-JAY Pvt): CT **On-Call** (ETA not given), Surgeon **Onsite 24×7**, Blood **Not Available**, Accepts PM-JAY **Yes**.
  * `Ashwini Hospital & Trauma Centre` (Cuttack, PM-JAY Pvt): CT **Onsite 24×7**, Surgeon **On-Call** (ETA not given), Blood **Unsure**, Accepts PM-JAY **Yes**.
  * `SDH Athagarh` (Cuttack, Govt): CT **Unavailable**, Surgeon **Onsite 24×7**, Blood **Available**, Accepts PM-JAY **Yes**.
  * `SDH Kamakhyanagar` (Dhenkanal, Govt): CT **Unavailable**, Surgeon **Onsite 24×7**, Blood **Available**, Accepts PM-JAY **Yes**.
  * `CHC Chhendipada` (Angul, Govt): CT **Unavailable**, Surgeon **Onsite 24×7**, Blood **Not Available**, Accepts PM-JAY **Yes**.
  * `Krishna Clinic & Nursing Home` (Angul, PM-JAY Pvt): CT **Unavailable**, Surgeon **On-Call**, Blood **Not Available**, Accepts PM-JAY **Yes** *(108 transfer-ban trap if defaulted)*.
  * `Panda Nursing Home` (Dhenkanal, PM-JAY Pvt): CT **Unavailable**, Surgeon **On-Call**, Blood **Not Available**, Accepts PM-JAY **Yes** *(108 transfer-ban trap if defaulted)*.
* **Partial / Unsure: `1 / 28` (`3.6%`)** — `PMPMCH Talcher` (admin-office line could not confirm overnight readiness).
* **No Answer / Unreachable / Switched Off / Invalid / Outdated #: `20 / 28` (`71.4%`)**
  * **Major Field Insight:** Nearly **3 out of 4 NH-55 hospitals** (including apex/district hubs like `SCB Cuttack`, `DHH Angul`, `DHH Dhenkanal`, `DHH Cuttack`, `SDH Talcher`) could **not** be reached on publicly listed phone numbers — proving that **outdated / unreachable emergency contact directories are themselves a live pre-hospital failure mode** blocking `108` pre-alert & readiness checks!
  * **2 AM CT & Blood Reality Among the 7 Answered:** Only **`2/7`** reported overnight CT (`Ashwini` onsite, `Samal Care` on-call), **`5/7`** explicitly reported **NO CT**, and **`0/4`** answered PM-JAY private hospitals confirmed overnight in-house blood storage.

### 2. Clinical Protocol Reviews (`n = 2`, Logged `2026-12-19`)
See [`docs/CLINICAL_VALIDATION_LOG.md`](CLINICAL_VALIDATION_LOG.md) for full details:
* **Review #1 (13:02 IST) — `PhD Scholar, AIIMS Rishikesh`** *(anonymous by request)*: Tightened `BLS Hemorrhagic Shock` **`15m → 10m`**, raised `Airway Override` **`12m → 15m`**, confirmed `CT + Surgeon + Blood` triad; noted TBI depends on vitals.
* **Review #2 (14:34 IST) — `Dr. Mayur Kamani, Orthopaedic Onco Surgeon`** *(credited with consent)*: Endorsed Govt-first airway rule (`<= 12m`), confirmed TBI **depends on vitals (`2/2` consensus)**, noted shock **injury must be addressed first**, flagged **overnight anesthetist + ICU ventilator + ortho/neuro cover** for Phase-2 expansion, and emphasized **"Need equipped ambulance"**.

### 3. Code & Repo Polish Completed (`2026-12-19`)
* Replaced raw `SNAKE_CASE` tags on `/rule-card` with plain EMT-readable labels (`Bypass -> 24x7 Hub`, `Govt Stabilize (108 Shift OK)`, etc.).
* Added `Unreachable / No Answer / Invalid #` bar to `exports/charts/1_paper_pmjay_vs_2am_readiness.svg`.
* Populated `.gitignore` to protect `.venv/`, caches, and temp files before `git init`.
* Updated workbench banners, `run_demo.py`, tests (`9/9` pass), all `exports/`, and regenerated `docs/` PDFs.

---

## Remaining Non-Submission Progression Items
* **Late-Night Follow-Up (`11 PM–2 AM`):** Re-call the `20` unreachable/outdated numbers and `PMPMCH` (`admin_office_only`) using verified in-person / alternate Casualty numbers; look up missing phones for `Krish Hospital` & `Lions Bhoomika Eye Hospital` (Angul).
* **Fill Remaining Blank Fields:** Confirm exact `oncall_eta_min` for `Samal Care` & `Ashwini`, confirm `Ashwini` overnight blood storage, and record `Ventilator ICU` status across answered sites.
* **2nd Clinical Review:** ✅ **Completed `2026-12-19`** (Dr. Mayur Kamani, Orthopaedic Onco Surgeon). Optional next check: 1 Odisha `108` EMT / ERCP physician directly on NH-55.
* **Git Init / License / GPS Pins / Speed Calibration:** Git initialized, `.gitignore` updated, and MIT `LICENSE` added (`2026-12-19`–`2026-12-20`). Remaining post-Round-1 pilot work: replace jittered node-anchored GeoJSON markers with exact per-hospital rooftop GPS pins and calibrate construction speeds/wait constants from EMRI trip logs.
