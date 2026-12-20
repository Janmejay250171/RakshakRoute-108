# RakshakRoute-108 — Technical Idea Summary (Round 1)

**Hackathon:** Road Safety Hackathon 2027 (IIT Madras CoERS / RBG Labs & PanIIT Odisha Summit)  
**Theme:** Theme 3 — Emergency Care that Saves Crash Victims  
**Pilot Corridor:** NH-55 (`Cuttack – Dhenkanal – Angul – Talcher`, Odisha)  
**Last Updated:** `2026-12-19`

---

## 1. The Real-World Problem & Live Policy Trap
Survival after severe rural highway crashes (acute TBI and hemorrhagic shock) often hinges on one dispatch decision: **which hospital the `108` ambulance drives to at 2:00 AM.**

Odisha's Health & Family Welfare Department / NHM authorizes `108` ambulances (`860+` fleet: `411 ALS` + `449 BLS`) to take crash victims to the nearest government hospital **or** AB PM-JAY / GJAY empanelled private hospital — **while prohibiting `108` from shifting a patient out of an empanelled private hospital after initial stabilization.**

This creates two hidden rural failure modes along NH-55:
1. **Private `108` Transfer-Ban Trap:** Paper empanelment lists include non-trauma clinics (including `2` eye-only hospitals on NH-55) and nursing homes without verified 24×7 CT technicians, trauma surgeons, or blood storage.
2. **Government CHC Second-Ambulance Trap:** Dropping severe trauma at a stabilization-only block CHC triggers referral paperwork plus a long second-ambulance wait (`T_wait_2nd_amb`).

---

## 2. Primary Field Audit Findings (`2026-12-19`, `28/28` Attempted)
Rather than relying solely on synthetic assumptions, we attempted phone audits of all **28 real NH-55 hospitals** (`13` Govt, `15` PM-JAY/GJAY private) using an honest student-research script in Odia/Hindi/English:
* **`20 / 28` (`71.4%`) did NOT answer / unreachable / switched off / invalid / outdated public phone number** — including major hubs (`SCB Cuttack`, `DHH Angul`, `DHH Dhenkanal`, `DHH Cuttack`, `SDH Talcher`) and `2` entries missing public phones entirely.
* **`1 / 28` (`3.6%`) partial / unsure** (`PMPMCH Talcher`, admin-office line could not confirm overnight readiness).
* **`7 / 28` (`25.0%`) answered in full:**
  * Only **`2 / 7`** had overnight CT (`Ashwini Hospital`: onsite; `Samal Care`: on-call, ETA unconfirmed).
  * **`5 / 7`** explicitly reported **NO CT scanner** (`SDH Athagarh`, `SDH Kamakhyanagar`, `CHC Chhendipada`, `Krishna Clinic`, `Panda Nursing Home`).
  * **`0 / 4`** answered PM-JAY private clinics confirmed overnight in-house blood storage (`Samal Care`: No, `Krishna Clinic`: No, `Panda Nursing Home`: No, `Ashwini`: Unsure).

**Key Systems Insight:** Outdated, unreachable public hospital phone directories are themselves a live `108` emergency-care failure mode, compounding the 2 AM trauma-capability blind spot.

---

## 3. Clinical Validation (`2026-12-19`, `n = 2` Reviews)
* **Reviewer 1:** **PhD Scholar, AIIMS Rishikesh** *(anonymous by request)*
* **Reviewer 2:** **Dr. Mayur Kamani, Orthopaedic Onco Surgeon** *(credited with consent)*

Implemented & logged in `docs/CLINICAL_VALIDATION_LOG.md`:
* **`BLS` Hemorrhagic Shock drive ceiling:** tightened **`15 min` → `10 min`** (Review 1) and framed as **injury-first stabilization** (*"Can’t measure in minutes. But injury needs to be address first"*, Review 2).
* **Airway-unstable Govt-first rule:** endorsed **`2/2`** (`12 min` endorsed by Dr. Kamani, `15–20 min` suggested by Reviewer 1 → **`12–15 min` band**; `15.0 min` currently configured in `src/config.py`).
* **Severe TBI ceiling:** **`2/2` consensus** that it **depends on patient vitals** (validating the EMT + `108` ERCP human-in-the-loop gate).
* **2 AM readiness & fleet expansion (Dr. Kamani):** Retain `CT + Surgeon + Blood` as minimum triad; track **ICU ventilator** (already in CSV); add **overnight anesthetist + ortho/neuro cover** in Phase 2; prioritize **equipped ambulances** (aligns with Step 1 ALS triage).

---

## 4. Solution & Architecture (`100% Offline-Capable`)
* **OSRM-Calibrated Corridor Graph:** 18 nodes, 21 directed road links across Cuttack–Dhenkanal–Angul–Talcher with construction-zone speeds (`30 km/h` day / `23 km/h` night) and monsoon flood-cutoff detours (`Haldiabahal`, `Kharakprasad`, `Meramandali` → `Dhenkanal–Hindol–Banarpal`).
* **Unified Equations 1–3:** Deterministic readiness scoring from objective columns (`ct_24x7_mode`, `surgeon_night_mode`, `blood_storage_night`, `oncall_eta_min`), strict `[0.0, 1.0]` sensitivity bounds for unanswered lines, CAD hygiene pre-filter (auto-excludes `2` eye clinics), `ALS`/`BLS` TBI-vs-Shock gates, and `>120 min` fleet-depletion guardrails.
* **Two Deployment Paths:**
  1. **Immediate ~Rs. 30 Print/Laminate Path (zero IT cost):** Single-page laminated A4 EMT & ERCP field rule card (`/rule-card`) with plain-English labels.
  2. **108 CAD Integration Path:** `GeoJSON` & `CSV` hospital capability packs (`exports/nh55_108_cad_pack.*`) + zero-CDN FastAPI dispatch workbench.

---

## 5. Quantitative Impact & Honest Limitations (`2026-12-19` Snapshot)
| Metric (`Affected Tier-3, N = 34 each`) | Default Nearest-Pin | RakshakRoute-108 | Improvement |
|---|---:|---:|---:|
| **Night 2 AM (Dry)** | `274.0 min` | `259.4 min` | **`+14.59 min` mean saved** (`ΔP>60m: 0.055`) |
| **Night 2 AM (Monsoon Rain)** | `350.4 min` | `341.9 min` | **`+8.54 min` mean saved** (`ΔP>90m: 0.027`) |
| **Night 2 AM (Flood Cutoff)** | `461.3 min` | `450.9 min` | **`+10.41 min` mean saved** (reroute detour `+82.8m` mean) |
| **Nalco Nagar Shock vs. Samal Care** | `240.1 min` (rain) | `125.3 min` (rain) | **`+114.8 min` saved** (`+104.9m` dry) |
| **Fleet Depletion (`>120m` turnaround)** | `53.7%` | `53.7%` | **`+0.0%` extra depletion** across all `δ-BLS` settings |

* **Honest Tradeoffs & Limitations:**
  * `20` unanswered lines and `1` partial admin line retain Layer-1 structural priors in Baseline mode (and strict `[0, 1]` bounds in Sensitivity mode). Follow-up night re-calls (`11 PM–2 AM`) and `oncall_eta_min` confirmations for `Ashwini` & `Samal Care` remain open.
  * Conservative transfer-ban refusals print negative `E[T]` deltas transparently in `exports/loss_cases.csv`.
  * Highway construction speeds (`30/23 km/h`), stabilization (`18m`), second-ambulance wait (`52m`), and transfer-ban penalty (`85m`) are parametric defaults pending corridor probe calibration.
  * GeoJSON coordinates are anchored to corridor nodes with small deterministic display offsets (`<=0.004°`) rather than rooftop-verified GPS.

---

## 6. Pan-India Scalability
The exact same 3-file configuration (`corridor.json`, `blackspots.csv`, `hospitals_audit.csv`) generalizes to any Indian NH corridor with zero code rewrites — turning paper PM-JAY / state empanelment rosters into audited, weather-aware, ambulance-tier-safe trauma dispatch layers.

---

## 7. Team, Deliverables & Verification
* **Team (Army Institute of Technology, Pune):** Janmejay Pratap Singh, Dev Chahar, Abhishek Shaw (equal collaborative share across routing engine/offline UI, NH-55 phone audit/data QA, and clinical outreach/deck/docs).
* **Verification:** `.\.venv\Scripts\python.exe -m pytest -v` (**`9/9` passing**) • `run_demo.py --validate-audit` (**`0` errors, `2` ETA warnings**).
* **Repository:** https://github.com/Janmejay250171/RakshakRoute-108
* **Demo Video (1:56, 1080p, English CC track attached):** https://drive.google.com/file/d/1HeK8X3HBZ-Hwj0X0Pcd4A4vSHrltiocW/view?usp=sharing
* **PoC Repository ZIP Folder (Drive):** https://drive.google.com/drive/folders/1RMidSRKh3KIpkRlJzcOJqsrfHOaCfVe4?usp=drive_link
* **PoC Repository ZIP (Direct File):** https://drive.google.com/file/d/1ndXOfv9Pb3JFduwv2qgRpqJqCHKVvcy2/view?usp=drive_link
* **Submission Video/Assets Folder (Drive):** https://drive.google.com/drive/folders/1aVj-U04PzxJQl4LvvsdZIFE5Y93rXsaK
* **Policy & Data:** Odisha H&FW / NHM `108` directive on PM-JAY/GJAY private hospitals; OpenStreetMap Nominatim & OSRM driving distances; TNIE / MoRTH notified NH-55 black spots.
* **Clinical Literature:** Harmsen et al. (2015), *BMJ Open* / *Injury* — pre-hospital time and blunt trauma outcomes; Newgard et al., *Resuscitation Outcomes Consortium (ROC)* — absence of a uniform 60-minute cutoff in general blunt trauma.
