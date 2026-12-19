# RakshakRoute-108 — Structured 3-Layer Hospital Phone Audit Protocol (NH-55 Corridor)

## Ethical & Honesty Rule
Always identify yourself clearly at the start of every call:
> *"Hello, I am a student researching road-accident emergency readiness along NH-55 for a road safety engineering project. May I ask 3 quick operational questions about emergency trauma care?"*

Never imply you are a government inspector or have an active emergency patient. Log **every** non-answer, hang-up, or refusal verbatim—missingness is real data.

---

## Step 1: Daytime Call (11 AM–4 PM) — Capture Direct 24x7 Casualty Number
Public landline numbers often ring an administrative office that closes at 5 PM. Always ask first:
> *"Is this the 24x7 Casualty / Emergency desk, or an administrative office? If administrative, could you share the direct 24x7 Casualty / Emergency phone number for tonight's check?"*

Record in `data/hospitals_nh55_audit.csv`:
* `phone_line_type`: `casualty_24x7` | `hospital_reception` | `admin_office_only` | `unknown`
* `night_direct_number`: Direct 24×7 Casualty/Emergency number if provided during the daytime call.

---

## Step 2: The 3 Hard-to-Fake Operational Questions (Daytime + Late Night 11 PM–2 AM)

1. **CT Scanner Readiness (`ct_24x7_mode` + `oncall_eta_min`):**
   *"If a severe head-injury road accident victim arrives at 2:00 AM tonight, is a CT scan technician physically on-campus right now, or on home-call? How many minutes from arrival to first CT scan?"*
2. **Surgical & ICU Backup (`surgeon_night_mode` + `ventilator_icu`):**
   *"Is a general/trauma surgeon or anesthetist physically on duty inside the hospital overnight, or on-call from outside? Do you have a functional ventilator ICU bed?"*
3. **Blood & Cashless Trauma Intake (`blood_storage_night`):**
   *"Do you have in-house blood storage (e.g., O-negative / cross-match) active overnight, and do you currently accept road accident trauma under PM-JAY / GJAY?"*

### Odia Quick Script (Helpful for Govt CHC / SDH Night Desks)
* **Intro + Direct Number:** *"Namaskar, mu road safety project pain NH-55 accident emergency suvidha bisayare pacharibaku chahunchi. Eita ki 24-ghanta Casualty number, na office number? Casualty direct number deiparibe ki?"*
* **Q1 (CT):** *"Rati 2-ta bele CT scan technician hospital bhitare thanti na ghoru dakanti? Kete minute lage?"*
* **Q2 (Surgeon/ICU):** *"Rati bele surgeon o ICU ventilator ready thaye ki?"*
* **Q3 (Blood/PM-JAY):** *"Hospital bhitare ratire blood storage o PM-JAY/GJAY accident treatment chaluchhi ki?"*

### Hindi Quick Script (Private Empanelled & District Hospital Desks)
* *"Namaste, main NH-55 road safety project ke liye emergency trauma readiness par 3 chhote sawal poochhna chahta hoon. Kya yeh 24x7 Casualty number hai ya admin office? Raat 2 baje CT scan technician hospital campus mein rehte hain ya on-call aate hain, aur kitne minute lagte hain? Surgeon aur ICU ventilator raat ko available rehta hai? In-house blood bank aur PM-JAY/GJAY accident care chalta hai?"*

---

## Objective Response Coding (`data/hospitals_nh55_audit.csv`)
**Do NOT enter subjective probabilities.** `src/hospital_audit.py` derives readiness deterministically from your objective fields:
* `ct_24x7_mode` / `surgeon_night_mode`: `onsite` | `oncall_eta` | `unavailable` | `no_answer` | `refused` | `none` | `unknown`
* `oncall_eta_min`: Exact reported minutes for on-call staff/CT arrival (added directly to `door_to_ct_min`).
* `night_audit_status`: `verified_onsite` | `verified_oncall` | `stabilization_only` | `unavailable` | `no_answer` | `refused` | `pending_audit`
* **Admin-Line Protection:** If `phone_line_type == admin_office_only` and a 2 AM call gets `no_answer`, the software flags `audit_line_limitation=True` separately instead of falsely assuming the ER itself is closed.
* **Sensitivity Bounds:** Any `no_answer`, `refused`, or `pending_audit` entry is bounded strictly as `[pessimistic=0.0, optimistic=1.0]`.
