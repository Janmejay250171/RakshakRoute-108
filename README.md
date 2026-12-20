# RakshakRoute-108

Offline-first 2:00 AM trauma capability layer and transfer-ban bypass engine for Odisha's `108` ambulance network along **NH-55 (`Cuttack - Dhenkanal - Angul - Talcher`)**.

*Road Safety Hackathon 2027 - IIT Madras CoERS / RBG Labs & PanIIT Odisha Summit*  
*Theme 3: Emergency Care that Saves Crash Victims*

---

## 1. Theme and Problem

* **Theme:** Emergency Care that Saves Crash Victims (Theme 3).
* **Problem:** Odisha's Health & Family Welfare Department / NHM authorizes `108` ambulances (operated by EMRI Green Health Services, `860+` fleet: `411 ALS` + `449 BLS`) to take crash victims to the nearest government hospital **or** nearest **AB PM-JAY / GJAY** empanelled private hospital (`790` private entries integrated into `108` CAD) -- **while barring `108` from transferring a patient out of an empanelled private hospital after stabilization.**

This creates two concrete 2:00 AM failure modes on rural NH-55:

1. **Private `108` Transfer-Ban Trap:** Paper empanelment lists include non-trauma clinics (including `2` eye-only clinics on NH-55) and small nursing homes without verified 24x7 CT technicians, surgeons, or blood storage. Dropping a severe TBI or shock patient there locks `108` out of onward transfer.
2. **Government CHC Second-Ambulance Trap:** Routing severe trauma to a stabilization-only block CHC triggers referral paperwork plus a second-ambulance wait (`T_wait_2nd_amb`) before reaching definitive CT/surgical care.

**Core Finding from Field Work (`2026-12-19`):** We attempted phone audits of all `28` NH-55 hospitals (`13` govt, `15` PM-JAY private). **`20/28` (`71.4%`) did not answer, were unreachable, switched off, or had invalid/missing public numbers.** Stale hospital contact rosters are themselves a live pre-hospital failure mode.

---

## 2. Solution Overview

RakshakRoute-108 is a deterministic, rule-based routing layer (no black-box ML, zero external runtime APIs or CDNs) that audits **actual 2:00 AM trauma readiness** against Odisha's transfer-ban rule, ambulance tier (`BLS`/`ALS`), and monsoon road cutoffs.

Who uses each output:

| User | What They Use | Purpose |
|---|---|---|
| `108` Call-Taker | Dispatch triage step (`a -> c`) | Picks `ALS` vs `BLS` from bystander cues (unconscious / trapped / major bleed) |
| On-Scene EMT | Laminated A4 `/rule-card` (~Rs. 30 print/laminate, zero IT cost) | Offline bypass lookup per NH-55 black spot when network drops |
| `108` ERCP Doctor | Vitals override & workbench UI | Confirms GCS / SBP / airway status and keeps final dispatch call |
| EMRI / District H&FW | `nh55_108_cad_pack.geojson` / `.csv` | Drop-in CAD fields (`transfer_ban_locked_108`, `cad_role`, `night_direct_number`) |

---

## 3. How It Works

```text
data/nh55_corridor.json         (18 nodes, 21 OSRM edges)
data/nh55_blackspots.csv        (9 notified NH-55 black spots)
data/hospitals_nh55_audit.csv   (28 audited facilities, objective fields)
            |
            v
src/hospital_audit.py  ---> deterministic capability + [0.0, 1.0] bounds
src/corridor_graph.py  ---> Dry / Rain (0.65x) / Monsoon Flood Cutoff routing
src/optimizer.py       ---> clinical gates + transfer-ban check + fleet guard
            |
            +--> src/app.py        (offline FastAPI workbench, Light/Dark UI)
            +--> src/cad_export.py (GeoJSON / CSV CAD pack + A4 /rule-card)
```

### Decision Rules (Equations 1-3)

1. **Direct Definitive Time:** `T_direct = T_disp(a->c) + T_drive(c->h*, time, weather) + T_door(h*)`. Verified `oncall_eta_min` is added directly into `T_door(h*)` rather than hidden in subjective probabilities.
2. **Trap Penalty vs. Transfer Ban:** Govt CHC failure adds stabilization + second-ambulance wait (`T_stab + T_wait_2nd_amb + T_drive(h0->h*) + T_door(h*)`). Unverified PM-JAY private failure is flagged `PRIVATE_108_TRANSFER_BAN_TRAP`.
3. **Clinical Gates & Guardrails (`src/config.py`, updated `2026-12-19` after clinician review):**
   * **Minor:** Nearest stabilization unit (protects tertiary hubs).
   * **Airway Compromised / Arrest:** Nearest **Government** stabilization unit unless a definitive hub is within `<= 15 min` *(raised from `12 min` per review; `12-15 min` band)*.
   * **Severe TBI (`GCS <= 13`):** `BLS <= 30 min`, `ALS <= 60 min`.
   * **Hemorrhagic Shock (`SBP < 90`):** `BLS <= 10 min` *(tightened from `15 min` per review)*, `ALS <= 30 min`.
   * **Bounds & Fleet Guard:** Unanswered facilities stay bounded in `[pessimistic=0.0, optimistic=1.0]`. Any round-trip exceeding `120 min` raises a fleet-outage warning. Eye-only clinics (`2` on NH-55) are excluded before routing.

---

## 4. Setup and Run (100% Offline After Install)

Requires **Python 3.10+**.

**Windows (PowerShell):**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 1. Automated tests (9/9)
.\.venv\Scripts\python.exe -m pytest -v

# 2. Deterministic CSV schema & audit integrity check
.\.venv\Scripts\python.exe run_demo.py --validate-audit

# 3. Launch CLI report + offline FastAPI workbench at http://127.0.0.1:8000
.\.venv\Scripts\python.exe run_demo.py
```

**Linux / macOS:**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pytest -v
.venv/bin/python run_demo.py --validate-audit
.venv/bin/python run_demo.py
```

Local workbench endpoints (zero external fonts, CDNs, or map tiles):
* `/` - Interactive NH-55 Dispatch Workbench (Light / Dark theme persisted in `localStorage`)
* `/rule-card` - Printable A4 laminated EMT & ERCP rule card
* `/api/export/cad.geojson` and `/api/export/cad.csv` - Drop-in `108` CAD capability pack
* `/api/decide`, `/api/evaluate`, `/api/corridor`, `/api/health` - JSON API

---

## 5. Data, Repository Layout & Cost

| File | Contents | Role |
|---|---|---|
| `data/nh55_corridor.json` | `18` nodes, `21` OSRM driving edges (`Cuttack-Talcher`) | Highway topology & flood links |
| `data/nh55_blackspots.csv` | `9` notified NH-55 black spots (MoRTH / TNIE) | Crash origin scenarios |
| `data/hospitals_nh55_audit.csv` | `28` real hospitals (`13` govt, `15` PM-JAY private), `2026-12-19` audit | Primary evidence & readiness input |
| `data/phone_audit_script.md` | Odia / Hindi / English student-research call script | Reproducible field protocol |
| `src/` | `config.py`, `corridor_graph.py`, `hospital_audit.py`, `optimizer.py`, `counterfactual.py`, `cad_export.py`, `app.py` | Core engine & offline UI |
| `tests/test_nightcap.py` | `9` unit/integration tests (routing, gates, validator, offline HTML) | Verification layer |
| `exports/` | Pre-generated CAD GeoJSON/CSV, rule card, Pareto CSV, `loss_cases.csv`, charts, pitch deck, idea PDF, demo video `.srt` | Ready-to-inspect outputs |

**Deployment Cost Estimate:**
* **Day 1 (Rule Card):** Zero IT cost; ~Rs. 30 print/laminate cost per laminated A4 card (~Rs. 1,000-2,000 per corridor).
* **Month 1 (`108` CAD Pack):** Standard GeoJSON/CSV import into existing EMRI Green Health Services CAD; quarterly `11 PM-2 AM` Casualty-line refresh by district H&FW / `108`.
* **Pan-India Scale:** Swap only `3` files (`corridor.json`, `blackspots.csv`, `hospitals_audit.csv`) with zero code rewrites.

---

## 6. Results, Tests & Honest Failure Modes

### Verification (`2026-12-19` Snapshot)
* `pytest -v`: **`9 passed`** (zero failures; covers flood detour, TBI/Shock ceilings, deterministic readiness, `admin_office_only` protection, CSV validator, CAD exports, offline HTML zero-CDN check).
* `run_demo.py --validate-audit`: **`0` schema/enum/numeric/timestamp errors**, **`2` warnings** (`H_ASHWINI_CUTTACK` and `H_SAMAL_CARE_ANGUL` have blank `oncall_eta_min` pending confirmation).

### Measured Impact (`216` NH-55 Scenarios, `N = 34` Affected Tier-3 Each)

| Condition | Default Nearest-Pin | RakshakRoute-108 | Mean Saved | Notes |
|---|---:|---:|---:|---|
| **Dry Night (2 AM)** | `274.0 min` | `259.4 min` | **`+14.59 min`** | Median `0.0m` (unaffected spots unchanged); `dP(>60m) = 0.055` |
| **Monsoon Rain (0.65x)** | `350.4 min` | `341.9 min` | **`+8.54 min`** | `Nalco Shock`: `240.1m -> 125.3m` (**`+114.8m` saved**) |
| **Flood Cutoff** | `461.3 min` | `450.9 min` | **`+10.41 min`** | `Hindol` detour `+82.8m` mean (`Haldiabahal/Kharakprasad/Meramandali`) |
| **Banarpal TBI (Dry)** | `165.0 min` | `101.8 min` | **`+63.2 min`** | Skips `Surendra` (ban trap) -> `Samal Care` (CT on-call + surgeon onsite) |
| **Transfer-Ban Traps** | -- | -- | **`26 / 216` avoided** | **`+0.0%` extra `>120m` fleet outage** (`53.7%` flat across all caps) |

### Where It Fails / Open Limitations (Logged Honestly)
1. **Unverified Night Directory:** `20/28` hospitals could not be reached on public numbers (`1` partial: `PMPMCH`). Baseline falls back to Layer-1 structural priors; Sensitivity mode brackets every unanswered row in `[0.0, 1.0]`.
2. **Conservative Transfer-Ban Refusals:** When an unverified private facility retains a partial pre-audit prior, refusing it can produce negative `E[T]` deltas (all exported transparently in [`exports/loss_cases.csv`](exports/loss_cases.csv)).
3. **Parametric Defaults:** Construction speeds (`30` day / `23` night km/h), stabilization (`18m`), second-ambulance wait (`52m`), and transfer-ban penalty (`85m`) need calibration from EMRI trip logs.
4. **Node-Anchored GeoJSON Pins:** Coordinates use corridor-node anchors with deterministic offsets (`<= 0.004 deg`) to prevent marker stacking; replace with rooftop GPS before street-level CAD dispatch.
5. **Mortality Band Scope:** Following Harmsen et al. (2015) and Newgard et al. (ROC), no uniform 60-minute cutoff is claimed for general blunt trauma; the illustrative `~2.2%-5.8%` odds band applies only to acute TBI / hemorrhagic shock (uncalibrated).

Detailed logs: [`docs/CLINICAL_VALIDATION_LOG.md`](docs/CLINICAL_VALIDATION_LOG.md) | [`docs/PROGRESS_LOG.md`](docs/PROGRESS_LOG.md) | [`docs/SUBMISSION_SUMMARY.md`](docs/SUBMISSION_SUMMARY.md)

---

## 7. Demo, Pitch & Submission Links

* **Demo Video (1:56, 1080p, working product, English CC track attached):** https://drive.google.com/file/d/1HeK8X3HBZ-Hwj0X0Pcd4A4vSHrltiocW/view?usp=sharing
* **PoC Repository ZIP Folder (Google Drive):** https://drive.google.com/drive/folders/1RMidSRKh3KIpkRlJzcOJqsrfHOaCfVe4?usp=drive_link
* **PoC Repository ZIP (Direct File):** https://drive.google.com/file/d/1ndXOfv9Pb3JFduwv2qgRpqJqCHKVvcy2/view?usp=drive_link
* **GitHub Repository:** https://github.com/Janmejay250171/RakshakRoute-108
* **Submission Video/Assets Folder (Google Drive):** https://drive.google.com/drive/folders/1aVj-U04PzxJQl4LvvsdZIFE5Y93rXsaK
* **Pitch Deck (10 slides, < 1 MB PDF):** [`exports/RakshakRoute-108_Pitch_Deck.pdf`](exports/RakshakRoute-108_Pitch_Deck.pdf)
* **Idea Description (Card 01 PDF):** [`exports/RakshakRoute-108_Idea_Description.pdf`](exports/RakshakRoute-108_Idea_Description.pdf)
* **Video Captions Sidecar:** [`exports/RakshakRoute-108_Demo_Video.srt`](exports/RakshakRoute-108_Demo_Video.srt) (attached to the Drive video above)

*(Note: Verify Google Drive view permissions in an incognito window before evaluation.)*

---

## 8. Team & Credits

**Army Institute of Technology (AIT), Pune**

| Member | Role | Ownership |
|---|---|---|
| **Janmejay Pratap Singh** | Architecture & Engine | NH-55 corridor graph, deterministic routing & transfer-ban logic, offline FastAPI workbench, CAD GeoJSON/CSV exports & pytest suite |
| **Dev Chahar** | Data & Validation | 216-scenario counterfactual & fleet-depletion analysis, CSV schema guard, clinical feedback synthesis, charts & technical documentation |
| **Abhishek Shaw** | Field Audit & Outreach | 28-hospital NH-55 phone audit coordination, Odia/Hindi/EN call scripts, clinical reviewer outreach, EMT rule card & demo workflow |

**Clinical Reviews (`2026-12-19`, `n = 2`):**
* **PhD Scholar, AIIMS Rishikesh** *(anonymous by request)*
* **Dr. Mayur Kamani**, Orthopaedic Onco Surgeon *(credited with consent)*

**Data & Literature Credits:** Odisha H&FW / NHM `108` directive; OpenStreetMap Nominatim & OSRM; MoRTH / TNIE NH-55 black-spot notices; Harmsen et al. (2015) & Newgard et al. (ROC).  
**License:** [MIT License](LICENSE)
