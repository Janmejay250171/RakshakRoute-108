# RakshakRoute-108 — Rural 2 AM Trauma Capability Layer & Transfer-Trap Bypass Engine

**Hackathon Theme:** Theme 3 — Emergency Care that Saves Crash Victims *(Road Safety Hackathon 2027, IIT Madras CoERS / RBG Labs & PanIIT Odisha)*  
**Target Corridor:** **NH-55 (`Cuttack – Manguli – Dhenkanal – Meramandali – Banarpal – Angul – Talcher`, Odisha)**

---

## 1. Problem & Live Odisha `108` Policy Trap
After a severe rural highway crash, survival in time-critical neurotrauma and hemorrhagic shock often hinges on one decision: **which hospital the `108` ambulance drives to.**

Odisha's Health & Family Welfare Department / NHM recently authorized `108` ambulances (operated by EMRI Green Health Services, `860+` fleet: `411 ALS` + `449 BLS`) to transport road-crash victims to the nearest government hospital **or** nearest **AB PM-JAY / GJAY** empanelled private hospital (`790` private entries integrated into `108` CAD)—**while explicitly prohibiting `108` from shifting a patient away from an empanelled private hospital after initial stabilization.**

This creates two hidden 2:00 AM failure modes along rural NH-55:
1. **The Private `108` Transfer-Ban Trap:** Paper empanelment lists include specialty clinics (including eye hospitals) and small nursing homes without verified 24×7 on-campus CT technicians, trauma surgeons, or blood storage. Dropping a severe TBI victim there at 2 AM creates a legally locked dead end where `108` cannot return for transfer.
2. **The Government CHC Second-Ambulance Trap:** Routing severe trauma to a stabilization-only block CHC triggers referral paperwork plus a long second-ambulance wait (`T_wait_2nd_amb`) before reaching a CT/surgical hub.

---

## 2. Corridor Topology & Unified Equations (1–3)

* **Corridor Graph (`data/nh55_corridor.json`):** An **OSRM-calibrated 18-node, 21-edge NH-55 highway topology** with real OpenStreetMap road driving distances across major black spots, hospital hubs, and rural monsoon detour feeders (explicitly scoped as a corridor-level highway topology rather than a full street-level municipal graph).
* **Unified Equations (1–3)** paired with an **EMT + `108` ERCP on-scene clinical gate** (`Airway Threat`, `GCS <= 13`, `SBP < 90 mmHg`):
  1. **Equation 1 — Direct Definitive Time:**  
     `T_direct(c -> h*) = T_disp(a -> c) + T_drive(c -> h*, time, weather) + T_door(h*)`  
     *(where verified `oncall_eta_min` is added directly to `T_door(h*)` instead of guessing subjective probabilities).*
  2. **Equation 2 — Nearest-Facility Trap Time:**  
     - **Govt CHC/SDH failure:** `T_ok(h0) + T_stab + T_wait_2nd_amb + T_drive(h0 -> h*) + T_door(h*)`  
     - **PM-JAY Private failure:** Flagged as `PRIVATE_108_TRANSFER_BAN_TRAP` (`108` transfer barred post-stabilization).
  3. **Equation 3 — Clinical Gate, TBI vs. Shock Ceilings & Fleet Guardrail:**  
     - **Minor:** Nearest stabilization unit (prevents trauma-center overload).  
     - **Airway Unstable:** Nearest **Government** stabilization unit (`NEVER` an unverified private transfer-banned clinic), unless a definitive hub is within `15 min` *(updated `2026-12-19` per clinical review)*.  
     - **Severe TBI vs. Hemorrhagic Shock (Clinician-Reviewed in `src/config.py`, updated `2026-12-19`):**  
       `BLS_TBI = 30 min`, `BLS_SHOCK = 10 min` *(tightened from 15m)*, `ALS_TBI = 60 min`, `ALS_SHOCK = 30 min`, `Airway direct-hub override = 15 min` *(raised from 12m)* per anonymous clinical review (**PhD Scholar, AIIMS Rishikesh**). Optimizes $P(T_{\text{definitive}} > T^*)$ across $T^* \in \{45, 60, 90\}$ min and alerts whenever local block turnaround exceeds `120 min`.  
       See [`docs/CLINICAL_VALIDATION_LOG.md`](docs/CLINICAL_VALIDATION_LOG.md) and [`docs/PROGRESS_LOG.md`](docs/PROGRESS_LOG.md).

---

## 3. Setup & Reproducible Run (`100% Offline-Capable`)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# Run automated tests (includes offline HTML & deterministic audit checks)
.\.venv\Scripts\pytest.exe -v

# Run stratified CLI report + interactive RakshakRoute-108 Workbench (http://127.0.0.1:8000)
.\.venv\Scripts\python.exe run_demo.py
```

Outputs generated directly from the workbench (zero external CDN/fonts/tiles required):
* **`/api/export/cad.geojson`** & **`/api/export/cad.csv`** — `108` CAD-importable hospital capability pack
* **`/rule-card`** — 1-page A4 printable/laminated EMT & ERCP field rule card

---

## 4. Honest Failure Reporting & Deterministic Phone Audit Rules

* **Zero Subjective Probability Entry (`data/hospitals_nh55_audit.csv`):** Readiness is derived deterministically in `src/hospital_audit.py` from objective columns (`ct_24x7_mode`, `surgeon_night_mode`, `blood_storage_night`, and `oncall_eta_min`). All `no_answer`, `refused`, or `pending_audit` facilities map strictly to `[pessimistic = 0.0, optimistic = 1.0]` sensitivity bounds.
* **Admin-Line Protection (`phone_line_type`):** Daytime audit calls request the direct 24×7 Casualty line (`night_direct_number`). Facilities reachable only via `admin_office_only` lines that go unanswered at 2 AM are flagged as `audit_line_limitation` rather than falsely recorded as "ER closed." See [`data/phone_audit_script.md`](data/phone_audit_script.md).
* **`2026-12-19` First-Pass Phone Audit (`28/28` Attempted):** `7/28` (`25.0%`) answered full (`2` with overnight CT: Ashwini onsite, Samal Care on-call; `5` explicitly NO CT; `0/4` answered PM-JAY private clinics confirmed overnight blood storage), `1/28` (`PMPMCH`) partial/unsure on admin line, and **`20/28` (`71.4%`) unreachable / no answer / switched off / invalid / outdated public phone numbers** — proving that outdated hospital contact directories are themselves a live `108` failure mode. Full dated log in [`docs/PROGRESS_LOG.md`](docs/PROGRESS_LOG.md).
* **Night / Rain / Rural Failure Modes:**
  1. **Monsoon Waterlogging Cutoffs:** NH-55 stretches (`Haldiabahal`, `Kharakprasad`, `Meramandali`) suffer heavy inundation; `MONSOON_CUTOFF` mode removes flooded links, forcing feeder detours (`Dhenkanal–Hindol–Banarpal`) and triggering safe `DRIVE_LIMIT_FALLBACK_GOVT_STAB` fallbacks when `BLS` ceilings (`30m` TBI / `10m` Shock) are exceeded.
  2. **NH-55 Construction-Zone Speeds:** Unfinished four-laning segments (`Manguli–Khuntuni`, `Odapada–Banarpal`) apply degraded construction speeds (`30 km/h` day, `23 km/h` night), flagged as parametric until calibrated with corridor drive timings.
  3. **Literature Mortality Uncertainty:** Following Harmsen et al. (2015) and Newgard et al. (ROC), rigid 60-minute cutoffs are not claimed for general blunt trauma; mortality sensitivity ranges are restricted to acute TBI and hemorrhagic shock.

---

## 5. `2026-12-19` Headline Snapshot & References

| Metric (After `2026-12-19` Audit + Clinical Review) | Result |
|---|---|
| **First-Pass Phone Audit (`28/28` attempted)** | `7` answered (`25.0%`) • `1` partial (`PMPMCH`) • **`20` unreachable / invalid # (`71.4%`)** |
| **Overnight CT & Blood (Among `7` Answered)** | `2/7` CT (`Ashwini` onsite, `Samal Care` on-call) • `5/7` NO CT • **`0/4` PM-JAY private blood confirmed** |
| **Clinical Reviews (`2026-12-19`, `n = 2`)** | **PhD Scholar, AIIMS Rishikesh** *(anon.)* + **Dr. Mayur Kamani** *(Orthopaedic Onco Surgeon)*: `BLS Shock: 15m → 10m` • `Airway band: 12–15m` • `2/2`: TBI depends on vitals • Phase-2: anesthetist, ICU ventilator, ortho/neuro & equipped ALS ambulances |
| **Tier-3 Affected Mean Saved (`N = 34` each)** | Dry **`+14.59m`** • Rain **`+8.54m`** • Flood Cutoff **`+10.41m`** (`+114.8m` Nalco Shock rain win) |
| **Fleet Depletion (`>120m` turnaround)** | **`+0.0%` extra depletion** (`53.7% → 53.7%` across all `δ-BLS` levels) |
| **Automated Checks** | `pytest`: **`9/9` passing** • `--validate-audit`: **`0` errors** (`2` blank-ETA warnings) |

**Key Docs:** [`docs/SUBMISSION_SUMMARY.md`](docs/SUBMISSION_SUMMARY.md) • [`docs/PROGRESS_LOG.md`](docs/PROGRESS_LOG.md) • [`docs/CLINICAL_VALIDATION_LOG.md`](docs/CLINICAL_VALIDATION_LOG.md) • [`docs/RakshakRoute_108_Work_Showcase_Interactive.pdf`](docs/RakshakRoute_108_Work_Showcase_Interactive.pdf)

**Sources & Citations:**
* **Policy Context:** Odisha Health & Family Welfare Dept. / NHM `108` ambulance empanelment directive (AB PM-JAY / GJAY private hospitals; `860+` fleet: `411 ALS` + `449 BLS`).
* **Geography & Black Spots:** OpenStreetMap Nominatim, OSRM public routing engine (cached in `data/nh55_corridor.json`), and TNIE / MoRTH notified NH-55 black spots (`data/nh55_blackspots.csv`).
* **Clinical Literature:** Harmsen et al. (2015) and Newgard et al. (Resuscitation Outcomes Consortium, ROC) on pre-hospital time and trauma mortality sensitivity.
* **License:** [MIT License](LICENSE)
