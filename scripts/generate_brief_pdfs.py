"""Generate executive 1-2 page A4 PDFs for RakshakRoute-108 action plan and status brief."""

from __future__ import annotations

import html
import re
import subprocess
import tempfile
from pathlib import Path

from src.hospital_audit import load_hospitals, summarize_audit_coverage

ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = ROOT / "docs"
EDGE_PATH = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")

PRIORITY_IDS = [
    "H_DHH_DHENKANAL",
    "H_DHH_ANGUL",
    "H_PMPMCH_TALCHER",
    "H_SCB_CUTTACK",
    "H_SURENDRA_ANGUL",
    "H_SAMAL_CARE_ANGUL",
    "H_CHC_BANARPAL",
    "H_SDH_HINDOL",
]

COMMON_CSS = """
@page { size: A4 portrait; margin: 11mm 13mm; }
* { box-sizing: border-box; }
body {
  font-family: 'Segoe UI', Arial, sans-serif;
  color: #0f172a;
  font-size: 9.6pt;
  line-height: 1.38;
  margin: 0;
}
.hdr {
  border-bottom: 2.5px solid #0f172a;
  padding-bottom: 7px;
  margin-bottom: 11px;
  display: flex;
  justify-content: space-between;
  align-items: flex-end;
}
.hdr h1 { margin: 0; font-size: 15pt; color: #0f172a; letter-spacing: -0.2px; }
.hdr .sub { font-size: 8.8pt; color: #475569; margin-top: 2px; }
.pill {
  background: #0f172a;
  color: #fff;
  font-size: 8pt;
  font-weight: 700;
  padding: 4px 8px;
  border-radius: 4px;
  white-space: nowrap;
}
h2 {
  font-size: 10.6pt;
  color: #0f172a;
  text-transform: uppercase;
  letter-spacing: 0.4px;
  border-left: 3.5px solid #0284c7;
  padding-left: 7px;
  margin: 11px 0 6px 0;
  page-break-after: avoid;
  break-after: avoid;
}
.keep-together {
  page-break-inside: avoid;
  break-inside: avoid;
}
.box {
  background: #f8fafc;
  border: 1px solid #cbd5e1;
  border-radius: 5px;
  padding: 8px 10px;
  margin-bottom: 8px;
  page-break-inside: avoid;
}
.alert {
  background: #fef2f2;
  border: 1px solid #ef4444;
  border-left: 4px solid #dc2626;
  color: #7f1d1d;
  border-radius: 4px;
  padding: 7px 10px;
  margin: 8px 0;
  font-size: 9pt;
  page-break-inside: avoid;
}
.amber {
  background: #fffbeb;
  border: 1px solid #f59e0b;
  border-left: 4px solid #d97706;
  color: #78350f;
  border-radius: 4px;
  padding: 7px 10px;
  margin: 7px 0;
  font-size: 8.9pt;
  page-break-inside: avoid;
}
ul.checks { list-style: none; padding-left: 0; margin: 4px 0; }
ul.checks li { margin: 4px 0; padding-left: 18px; position: relative; }
ul.checks li::before { content: "☐"; position: absolute; left: 0; top: -0.5px; font-size: 10.5pt; color: #0284c7; }
ul.tight { margin: 4px 0; padding-left: 16px; }
ul.tight li { margin: 2.5px 0; }
table { width: 100%; border-collapse: collapse; margin: 6px 0 8px 0; font-size: 8.4pt; page-break-inside: avoid; }
th, td { border: 1px solid #cbd5e1; padding: 4.5px 6px; text-align: left; vertical-align: top; }
th { background: #0f172a; color: #f8fafc; font-weight: 600; }
tr:nth-child(even) td { background: #f8fafc; }
code {
  font-family: Consolas, 'Courier New', monospace;
  font-size: 8.3pt;
  background: #e2e8f0;
  padding: 1px 4px;
  border-radius: 3px;
}
pre {
  font-family: Consolas, 'Courier New', monospace;
  font-size: 8.4pt;
  background: #0f172a;
  color: #f8fafc;
  padding: 7px 10px;
  border-radius: 4px;
  margin: 5px 0 0 0;
  line-height: 1.45;
  page-break-inside: avoid;
}
.grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; page-break-inside: avoid; }
.badge-govt { background: #e0f2fe; color: #0369a1; padding: 1px 5px; border-radius: 3px; font-weight: 600; font-size: 7.6pt; }
.badge-priv { background: #fee2e2; color: #b91c1c; padding: 1px 5px; border-radius: 3px; font-weight: 600; font-size: 7.6pt; }
"""


def build_action_plan_html() -> str:
    hospitals = {h.facility_id: h for h in load_hospitals()}
    rows = []
    for idx, fid in enumerate(PRIORITY_IDS, start=1):
        h = hospitals[fid]
        own_badge = (
            '<span class="badge-govt">Govt</span>'
            if h.ownership == "govt"
            else '<span class="badge-priv">PM-JAY Private (108 Ban)</span>'
        )
        phone_txt = "Lookup Google Maps / Local Dir." if h.phone == "lookup_local_directory" else html.escape(h.phone)
        line_note = f"<code>{html.escape(h.phone_line_type)}</code>"
        rows.append(
            f"<tr>"
            f"<td><b>{idx}</b></td>"
            f"<td><b>{html.escape(h.name)}</b><br><span style='color:#475569'>{html.escape(h.district)} &bull; {html.escape(h.node_id)}</span></td>"
            f"<td>{own_badge}</td>"
            f"<td><b>{phone_txt}</b><br>{line_note}</td>"
            f"<td>{html.escape(h.notes.split(';')[0])}</td>"
            f"</tr>"
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>RakshakRoute-108 — Execution Plan for Saturday, Dec 12, 2026</title>
<style>{COMMON_CSS}</style>
</head>
<body>
  <div class="hdr">
    <div>
      <h1>RakshakRoute-108 — Execution Plan for Saturday, Dec 12, 2026</h1>
      <div class="sub">Road Safety Hackathon 2027 (IIT Madras CoERS) &nbsp;|&nbsp; Deadline: Dec 20, 2026 &nbsp;|&nbsp; Codebase: <b>Frozen</b></div>
    </div>
    <div class="pill">DAY 1 SPRINT SHEET</div>
  </div>

  <h2>1. My Morning Setup (10:00 AM – 11:00 AM)</h2>
  <div class="box">
    <ul class="checks">
      <li><b>Airplane-Mode Offline Test:</b> Turn Wi-Fi OFF, run <code>.\\.venv\\Scripts\\python.exe run_demo.py</code>, and verify <code>http://127.0.0.1:8000</code>, <code>/rule-card</code>, CAD GeoJSON/CSV downloads, and the 3 SVG charts inside <code>exports/charts/</code> render cleanly.</li>
      <li><b>Unstop Guidelines Check:</b> Download the official <i>Detailed Submission Guidelines</i> PDF; verify exact upload boxes (Idea Summary vs. Pitch Deck) and confirm whether the Jan 9 Final Pitch (Bhubaneswar) is in-person or allows online pitching.</li>
      <li><b>24-Hour Proof-of-Work Kickoff:</b> Assign Teammate 1 &amp; Teammate 2 below with a 24-hour check-in before locking the Unstop team roster (1–4 members allowed).</li>
    </ul>
  </div>

  <h2>2. Teammate 1 (Odia Speaker) — Priority NH-55 Phone Audit (Day 11 AM–4 PM + Night 11 PM–2 AM)</h2>
  <table>
    <thead>
      <tr>
        <th style="width:24px;">#</th>
        <th>Priority Facility (Call First Today)</th>
        <th style="width:142px;">Ownership / Policy</th>
        <th style="width:142px;">CSV Phone &amp; Line Type</th>
        <th>Audit Focus</th>
      </tr>
    </thead>
    <tbody>
      {''.join(rows)}
    </tbody>
  </table>
  <div style="font-size:8.2pt;color:#475569;margin:-4px 0 6px 0;">
    <i>Note: Continue working through the remaining 20 corridor facilities in <code>data/hospitals_nh55_audit.csv</code> on Dec 13–14.</i>
  </div>

  <div class="amber">
    <b>Mandatory 4-Point Call Protocol (45-sec script in <code>data/phone_audit_script.md</code>):</b>
    <ul class="tight">
      <li><b>Identify Honestly:</b> State clearly you are a student conducting an NH-55 road-safety readiness study.</li>
      <li><b>CRITICAL — Get Direct 24&times;7 Night Line:</b> During every daytime call, ask for the direct <b>24&times;7 Casualty / Emergency phone number</b> (<code>night_direct_number</code>) so late-night calls never hit locked admin offices.</li>
      <li><b>Ask 3 Blunt Questions:</b> (1) Is CT tech physically on-campus overnight or on home-call (+ ETA minutes)? (2) Is in-house blood storage active tonight? (3) Is a trauma doctor/surgeon on duty overnight + does 108 PM-JAY/GJAY trauma run?</li>
      <li><b>Log Truth Verbatim:</b> Record <code>no_answer</code> and <code>refused</code> honestly—never guess or invent readiness.</li>
    </ul>
  </div>

  <div class="keep-together">
    <h2>3. Teammate 2 (Doctor Contact) — Clinical Validation Review</h2>
    <div class="box">
      <ul class="checks">
        <li>Send <code>docs/clinical_review_form.md</code> + <code>exports/nh55_emt_rule_card.html</code> to the ER physician / 108 EMT contact today (target reply: <b>Dec 14–15</b>).</li>
        <li>Request sign-off on 3 checks: <b>(a)</b> TBI vs. Shock drive ceilings (<code>BLS 30m / 15m</code>, <code>ALS 60m / 30m</code>), <b>(b)</b> routing airway-unstable patients strictly to Govt CHC/SDH (never CT-less private clinics under Odisha's 108 transfer ban), and <b>(c)</b> <b>at least 1 concrete clinical tweak</b> we can implement and credit in the repo.</li>
      </ul>
    </div>
  </div>

  <div class="keep-together">
    <h2>4. End-of-Day Sync Commands (After Updating <code>data/hospitals_nh55_audit.csv</code>)</h2>
    <pre>cd D:\\BTECH\\GODSPEED\\IIT-MADRAS
.\\.venv\\Scripts\\python.exe run_demo.py --validate-audit
.\\.venv\\Scripts\\python.exe run_demo.py --export-all
.\\.venv\\Scripts\\python.exe run_demo.py --report-only</pre>
  </div>
</body>
</html>"""


def build_status_brief_html() -> str:
    hospitals = load_hospitals()
    cov = summarize_audit_coverage(hospitals)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>RakshakRoute-108 — Project Status, Target &amp; Roadmap</title>
<style>{COMMON_CSS}</style>
</head>
<body>
  <div class="hdr">
    <div>
      <h1>RakshakRoute-108 — Project Status, Target &amp; Roadmap</h1>
      <div class="sub">As of Dec 19, 2026 &nbsp;|&nbsp; Theme 3: Emergency Care that Saves Crash Victims</div>
    </div>
    <div class="pill">AUDIT + CLINICAL DONE</div>
  </div>

  <h2>1. What We Are Targeting (The Core Story)</h2>
  <div class="grid2">
    <div class="box">
      <b>Competition &amp; Timeline</b>
      <ul class="tight">
        <li><b>Event:</b> Road Safety Hackathon 2027 (IIT Madras CoERS + PanIIT Odisha Summit 2027), Theme 3.</li>
        <li><b>Prize Pool:</b> ₹2,00,000 for Theme 3 (1st ₹1L / 2nd ₹60k / 3rd ₹40k).</li>
        <li><b>Dates:</b> Dec 20 Round 1 deadline &rarr; Dec 28 shortlist (~4–5 finalists) &rarr; Jan 9 Final Pitch &amp; Felicitation.</li>
      </ul>
    </div>
    <div class="box">
      <b>What We Deliver</b>
      <ul class="tight">
        <li>Verified <b>2 AM Hospital Trauma Capability Map</b> exposing paper-vs-reality gaps.</li>
        <li><b>100% Offline Dispatch Workbench</b> + 108 CAD-ready <code>GeoJSON / CSV</code> capability pack.</li>
        <li><b>~Rs. 30 Printable Laminated EMT Rule Card</b> (zero IT cost) usable immediately with zero CAD rewrite.</li>
      </ul>
    </div>
  </div>
  <div class="box" style="margin-top:-2px;">
    <b>The Problem &amp; Live Policy Hook:</b> A pan-India 2 AM rural trauma capability &amp; routing layer, piloted first on <b>NH-55 Odisha (Cuttack–Dhenkanal–Angul–Talcher, ~125 km)</b>. Directly targets Odisha's Dec 2026 108 directive adding ~790 AB PM-JAY/GJAY private hospitals while <b>legally barring 108 from transferring patients out of empanelled private clinics after stabilization</b>—creating lethal 2 AM dead ends when paper lists lack verified night CT, blood, or surgeon readiness.
  </div>

  <h2>2. What Is Done So Far (Codebase Frozen — Verified Assets)</h2>
  <div class="box">
    <ul class="tight">
      <li><b>OSRM-Calibrated Corridor Topology:</b> 18-node, 21-edge NH-55 highway network with active construction-zone speeds (<code>30 km/h</code> day / <code>23 km/h</code> night) and monsoon waterlogging detours (<code>Haldiabahal / Kharakprasad / Meramandali</code>).</li>
      <li><b>28 Real NH-55 Facilities Registered:</b> Includes <code>{cov['pmjay_private_transfer_ban_count']}</code> PM-JAY private transfer-ban sites, <code>{cov['non_trauma_paper_empanelled_count']}</code> non-trauma eye clinics auto-excluded by the CAD hygiene pre-filter, and <code>{cov['admin_line_limitation_count']}</code> admin-only lines flagged against false 2 AM closure errors.</li>
      <li><b>Unified Clinical &amp; Policy Routing Engine:</b> Separates <code>ALS (411 fleet)</code> vs. <code>BLS (449 fleet)</code>, enforces clinician-reviewed TBI (<code>30/60m</code>, vitals-dependent) vs. Hemorrhagic Shock (<code>10/30m</code>, injury-first) ceilings + <code>15m</code> airway override (<code>12&ndash;15m</code> band; <b>2 reviews logged Dec 19:</b> PhD Scholar, AIIMS Rishikesh <i>[anon.]</i> &amp; Dr. Mayur Kamani, Orthopaedic Onco Surgeon), and tracks <code>&gt;120m</code> fleet-depletion trade-offs.</li>
      <li><b>Offline Submission Pipeline &amp; QA:</b> Zero-CDN FastAPI workbench, plain-English printable A4 rule card, <code>9</code> offline export files in <code>exports/</code> (including 3 standalone SVG charts), <code>--validate-audit</code> CSV guard, and <b><code>9/9</code> passing <code>pytest</code> checks</b>.</li>
    </ul>
  </div>

  <div class="alert">
    <b>2026-12-19 FIRST-PASS FIELD AUDIT (28/28 ATTEMPTED — MAJOR FINDING):</b> <b><code>{cov['night_audited_count']}/28</code> answered (25.0%)</b> &bull; <code>{cov['pending_audit_count']}/28</code> partial/unsure (PMPMCH admin line) &bull; <b><code>{cov['no_answer_or_refused_count']}/28</code> (71.4%) did not answer / unreachable / switched off / invalid / outdated public numbers</b> (including SCB, DHH Angul &amp; DHH Dhenkanal!). Among 7 answered: only 2 had overnight CT, 5 reported NO CT, and <b>0/4 answered PM-JAY private clinics confirmed overnight blood storage</b>.
  </div>

  <div class="keep-together">
    <h2>3. What Is Left to Reach 90+/100 (Dec 12 &rarr; Dec 19 Target Submission)</h2>
    <table>
    <thead>
      <tr>
        <th style="width:24px;">#</th>
        <th>Milestone</th>
        <th style="width:120px;">Owner</th>
        <th style="width:74px;">Target</th>
        <th>Why It Wins Points</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td><b>1</b></td>
        <td>Complete Day + 2 AM phone audit of 20–28 NH-55 hospitals</td>
        <td>Odia Teammate (+ Lead)</td>
        <td>Dec 12–14</td>
        <td>Turns simulator into irrefutable primary field proof (<code>PoC 20%</code> + <code>Evidence 10%</code>).</td>
      </tr>
      <tr>
        <td><b>2</b></td>
        <td>1 Doctor / 108 EMT written clinical review + apply 1 clinical tweak</td>
        <td>Doctor-Contact Teammate</td>
        <td>Dec 12–15</td>
        <td>Provides direct medical validation for IITM &amp; Health Dept jury (<code>Feasibility 10%</code>).</td>
      </tr>
      <tr>
        <td><b>3</b></td>
        <td>Plug real CSV, replace raw <code>SNAKE_CASE</code> tags on <code>/rule-card</code> with plain EMT labels, re-run <code>--export-all</code></td>
        <td>Lead</td>
        <td>Dec 15</td>
        <td>Locks final empirical metrics, SVG charts, CAD packs, and laminated field card.</td>
      </tr>
      <tr>
        <td><b>4</b></td>
        <td>Draft Idea Submission PDF + 10-Slide Pitch Deck (Novelty on Slide 1)</td>
        <td>Doctor-Contact Teammate + Lead</td>
        <td>Dec 16–17</td>
        <td>Satisfies required Round 1 docs &amp; frames pan-India scalability (<code>Novelty 10%</code> + <code>Scale 5%</code>).</td>
      </tr>
      <tr>
        <td><b>5</b></td>
        <td>Record strict 120-second zero-slide live demo video from offline repo</td>
        <td>Lead</td>
        <td>Dec 18</td>
        <td>Separates us from slide-only entries; proves repo-to-video reproducibility (<code>Demo 10%</code>).</td>
      </tr>
      <tr>
        <td><b>6</b></td>
        <td>Clean public GitHub push, credit all data/sources, submit on Unstop 24h early</td>
        <td>All 3</td>
        <td>Dec 19</td>
        <td>Eliminates last-minute portal risk ahead of the Dec 20 11:59 PM IST cutoff.</td>
      </tr>
    </tbody>
  </table>
  </div>
</body>
</html>"""


def render_pdf_via_edge(html_content: str, out_pdf: Path) -> int:
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".html", encoding="utf-8", delete=False, dir=DOCS_DIR) as tmp:
        tmp.write(html_content)
        tmp_path = Path(tmp.name)

    try:
        cmd = [
            str(EDGE_PATH),
            "--headless",
            "--disable-gpu",
            "--no-pdf-header-footer",
            f"--print-to-pdf={out_pdf}",
            tmp_path.as_uri(),
        ]
        subprocess.run(cmd, check=True, capture_output=True, text=True)
    finally:
        if tmp_path.exists():
            tmp_path.unlink()

    raw = out_pdf.read_bytes()
    # Count leaf /Type /Page objects (excluding /Type /Pages) in generated PDF
    pages = len(re.findall(rb"/Type\s*/Page\b(?!s)", raw))
    return pages


def main() -> None:
    p1 = DOCS_DIR / "RakshakRoute_108_Action_Plan_Dec12.pdf"
    p2 = DOCS_DIR / "RakshakRoute_108_Project_Status_Brief.pdf"
    c1 = render_pdf_via_edge(build_action_plan_html(), p1)
    c2 = render_pdf_via_edge(build_status_brief_html(), p2)
    print(f"{p1} -> {p1.stat().st_size} bytes, {c1} page(s)")
    print(f"{p2} -> {p2.stat().st_size} bytes, {c2} page(s)")


if __name__ == "__main__":
    main()
