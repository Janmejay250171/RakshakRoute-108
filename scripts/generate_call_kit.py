"""Generate Friend 1's clean NH-55 Hospital Call Directory PDF (clickable tel: links)
and color-coded Excel Call Tracker (.xlsx) directly from data/hospitals_nh55_audit.csv.
"""
from __future__ import annotations

import csv
import html
import re
import subprocess
import tempfile
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.formatting.rule import FormulaRule

ROOT = Path(__file__).resolve().parent.parent
CSV_PATH = ROOT / "data" / "hospitals_nh55_audit.csv"
DOCS_DIR = ROOT / "docs"
PDF_OUT = DOCS_DIR / "NH55_Hospital_Call_Directory.pdf"
XLSX_OUT = DOCS_DIR / "NH55_Hospital_Call_Tracker.xlsx"
EDGE_EXE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")

PRIORITY_IDS = {
    "H_DHH_DHENKANAL",
    "H_DHH_ANGUL",
    "H_PMPMCH_TALCHER",
    "H_SCB_CUTTACK",
    "H_SURENDRA_ANGUL",
    "H_SAMAL_CARE_ANGUL",
    "H_CHC_BANARPAL",
    "H_SDH_HINDOL",
}


def format_tel_uri(phone: str) -> str:
    """Convert a local landline/mobile string into a clean tel: URI."""
    digits = re.sub(r"[^\d+]", "", phone)
    if not digits:
        return ""
    if digits.startswith("+"):
        return f"tel:{digits}"
    if digits.startswith("0"):
        return f"tel:+91{digits[1:]}"
    if len(digits) == 10:
        return f"tel:+91{digits}"
    return f"tel:{digits}"


def load_rows() -> list[dict[str, str]]:
    with CSV_PATH.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    # Sort Priority-8 first, then by district & name
    rows.sort(key=lambda r: (0 if r["facility_id"] in PRIORITY_IDS else 1, r["district"], r["name"]))
    return rows


def build_pdf(rows: list[dict[str, str]]) -> None:
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    table_rows = []
    for idx, r in enumerate(rows, start=1):
        fid = r["facility_id"]
        is_prio = fid in PRIORITY_IDS
        is_eye = r["facility_type"] == "private_eye_specialty"
        badge = '<span class="badge prio">PRIORITY</span>' if is_prio else (
            '<span class="badge eye">EYE ONLY</span>' if is_eye else ""
        )
        own = "Govt" if r["ownership"] == "govt" else "PM-JAY Pvt"
        line = {
            "hospital_reception": "Reception",
            "admin_office_only": "Admin (Ask Casualty #)",
            "casualty_24x7": "24x7 Casualty",
            "unknown": "Verify Line",
        }.get(r["phone_line_type"], r["phone_line_type"])

        phone = r["phone"].strip()
        if phone and phone != "lookup_local_directory":
            tel = format_tel_uri(phone)
            phone_html = f'<a class="tel-link" href="{html.escape(tel)}">{html.escape(phone)}</a>'
        else:
            phone_html = '<span class="muted">Local lookup</span>'

        row_cls = "prio-row" if is_prio else ("eye-row" if is_eye else "")
        table_rows.append(
            f'<tr class="{row_cls}">'
            f'<td class="num">{idx}</td>'
            f'<td><strong>{html.escape(r["name"])}</strong> {badge}</td>'
            f'<td>{html.escape(r["district"])}</td>'
            f'<td>{own}</td>'
            f'<td>{phone_html}</td>'
            f'<td class="small">{html.escape(line)}</td>'
            f"</tr>"
        )

    doc_html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>NH-55 Hospital Call Directory</title>
<style>
  @page {{ size: A4; margin: 11mm 12mm; }}
  * {{ box-sizing: border-box; }}
  body {{
    font-family: "Segoe UI", Arial, sans-serif;
    color: #0f172a;
    font-size: 9.2pt;
    line-height: 1.3;
    margin: 0;
  }}
  header {{
    border-bottom: 2px solid #0f172a;
    padding-bottom: 6px;
    margin-bottom: 8px;
    display: flex;
    justify-content: space-between;
    align-items: flex-end;
  }}
  h1 {{ font-size: 14pt; margin: 0; letter-spacing: -0.2px; }}
  .sub {{ font-size: 8.5pt; color: #475569; margin-top: 2px; }}
  .hint {{
    background: #f1f5f9;
    border-left: 3px solid #2563eb;
    padding: 5px 8px;
    font-size: 8.3pt;
    margin-bottom: 8px;
    color: #1e293b;
  }}
  table {{ width: 100%; border-collapse: collapse; }}
  th {{
    background: #0f172a;
    color: #ffffff;
    text-align: left;
    font-size: 8pt;
    font-weight: 600;
    padding: 5px 6px;
    text-transform: uppercase;
    letter-spacing: 0.3px;
  }}
  td {{
    padding: 4.5px 6px;
    border-bottom: 1px solid #e2e8f0;
    vertical-align: middle;
  }}
  tr {{ page-break-inside: avoid; }}
  .num {{ width: 22px; color: #64748b; text-align: center; }}
  .prio-row {{ background: #f8fafc; }}
  .eye-row {{ color: #64748b; }}
  .tel-link {{
    color: #1d4ed8;
    font-weight: 600;
    text-decoration: none;
    white-space: nowrap;
  }}
  .muted {{ color: #94a3b8; font-style: italic; font-size: 8.2pt; }}
  .small {{ font-size: 8pt; color: #475569; }}
  .badge {{
    display: inline-block;
    font-size: 6.8pt;
    font-weight: 700;
    padding: 1px 4px;
    border-radius: 3px;
    margin-left: 4px;
    vertical-align: middle;
  }}
  .badge.prio {{ background: #dbeafe; color: #1e40af; }}
  .badge.eye {{ background: #f1f5f9; color: #64748b; }}
</style>
</head>
<body>
  <header>
    <div>
      <h1>RakshakRoute-108 — NH-55 Hospital Call Directory</h1>
      <div class="sub">28 NH-55 Facilities (Cuttack – Dhenkanal – Angul – Talcher) | Tap any blue number on phone to dial</div>
    </div>
    <div class="sub">Call Priority-8 First</div>
  </header>
  <div class="hint">
    <strong>Day Call (11 AM–4 PM):</strong> Ask for the <strong>direct 24x7 Casualty / Emergency number</strong>.
    <strong>Night Call (11 PM–2 AM):</strong> Ask 3 things: (1) CT tech on campus vs. on-call ETA, (2) Surgeon on-site vs. on-call, (3) Blood storage available now.
  </div>
  <table>
    <thead>
      <tr>
        <th class="num">#</th>
        <th>Hospital</th>
        <th>District</th>
        <th>Type</th>
        <th>Phone (Tap to Call)</th>
        <th>Line Note</th>
      </tr>
    </thead>
    <tbody>
      {"".join(table_rows)}
    </tbody>
  </table>
</body>
</html>
"""
    with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as tmp:
        tmp.write(doc_html)
        tmp_path = Path(tmp.name)

    try:
        subprocess.run(
            [
                str(EDGE_EXE),
                "--headless",
                "--disable-gpu",
                "--no-pdf-header-footer",
                f"--print-to-pdf={PDF_OUT}",
                tmp_path.as_uri(),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    finally:
        tmp_path.unlink(missing_ok=True)


def build_excel(rows: list[dict[str, str]]) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "NH55 Call Tracker"

    # Legend banner rows 1-2
    ws.merge_cells("A1:P1")
    ws["A1"] = "RakshakRoute-108 | NH-55 Hospital Call Tracker (Select 'Call Status' in Column H — row auto-colors Green / Yellow / Red)"
    ws["A1"].font = Font(name="Segoe UI", size=11, bold=True, color="0F172A")
    ws["A1"].alignment = Alignment(vertical="center")
    ws.row_dimensions[1].height = 24

    ws["A2"] = "Legend:"
    ws["A2"].font = Font(name="Segoe UI", size=9, bold=True)
    ws["B2"] = "Green = Answered (Full)"
    ws["B2"].fill = PatternFill("solid", fgColor="DCFCE7")
    ws["B2"].font = Font(name="Segoe UI", size=9, bold=True, color="166534")
    ws["C2"] = "Yellow = Partial / Unsure"
    ws["C2"].fill = PatternFill("solid", fgColor="FEF9C3")
    ws["C2"].font = Font(name="Segoe UI", size=9, bold=True, color="854D0E")
    ws["D2"] = "Red = No Answer / Refused"
    ws["D2"].fill = PatternFill("solid", fgColor="FEE2E2")
    ws["D2"].font = Font(name="Segoe UI", size=9, bold=True, color="991B1B")
    ws.row_dimensions[2].height = 20

    headers = [
        "#",
        "Facility ID",
        "Hospital Name",
        "District",
        "Type",
        "Phone (Click to Call)",
        "Line Type",
        "Call Status",
        "Direct 24x7 Casualty #",
        "CT Scan (2 AM)",
        "CT On-Call ETA (min)",
        "Surgeon (2 AM)",
        "Blood Storage",
        "Ventilator ICU",
        "Accepts 108 PM-JAY?",
        "Notes",
    ]
    header_row = 4
    ws.row_dimensions[header_row].height = 24
    thin = Side(border_style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    for col_idx, text in enumerate(headers, start=1):
        cell = ws.cell(row=header_row, column=col_idx, value=text)
        cell.font = Font(name="Segoe UI", size=9, bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="0F172A")
        cell.alignment = Alignment(horizontal="center" if col_idx in (1, 8, 11) else "left", vertical="center", wrap_text=True)
        cell.border = border

    start_row = header_row + 1
    for idx, r in enumerate(rows, start=1):
        row_num = start_row + idx - 1
        ws.row_dimensions[row_num].height = 20
        own = "Govt" if r["ownership"] == "govt" else "PM-JAY Pvt"
        if r["facility_type"] == "private_eye_specialty":
            own = "Eye Clinic (Skip)"
        phone = r["phone"].strip()
        if phone and phone != "lookup_local_directory":
            tel = format_tel_uri(phone)
            phone_val = f'=HYPERLINK("{tel}", "{phone}")'
        else:
            phone_val = "Local lookup"

        vals = [
            idx,
            r["facility_id"],
            r["name"],
            r["district"],
            own,
            phone_val,
            r["phone_line_type"],
            "",  # Call Status dropdown
            r["night_direct_number"],
            "",  # CT
            "",  # ETA
            "",  # Surgeon
            "",  # Blood
            "",  # ICU
            "",  # PM-JAY
            "",  # Notes
        ]
        for col_idx, val in enumerate(vals, start=1):
            c = ws.cell(row=row_num, column=col_idx, value=val)
            c.font = Font(
                name="Segoe UI",
                size=9,
                color="1D4ED8" if col_idx == 6 and str(val).startswith("=HYPERLINK") else "0F172A",
                underline="single" if col_idx == 6 and str(val).startswith("=HYPERLINK") else None,
            )
            c.alignment = Alignment(horizontal="center" if col_idx in (1, 11) else "left", vertical="center")
            c.border = border

    end_row = start_row + len(rows) - 1

    # Dropdown Data Validations
    dv_status = DataValidation(type="list", formula1='"Answered (Full),Partial / Unsure,No Answer / Refused"', allow_blank=True)
    dv_ct = DataValidation(type="list", formula1='"Onsite 24x7,On-Call + ETA,Unavailable,Didn\'t Know"', allow_blank=True)
    dv_surg = DataValidation(type="list", formula1='"Onsite 24x7,On-Call,Unavailable,Didn\'t Know"', allow_blank=True)
    dv_avail = DataValidation(type="list", formula1='"Available,Not Available,Didn\'t Know"', allow_blank=True)
    dv_pmjay = DataValidation(type="list", formula1='"Yes,No,Didn\'t Know"', allow_blank=True)

    ws.add_data_validation(dv_status)
    ws.add_data_validation(dv_ct)
    ws.add_data_validation(dv_surg)
    ws.add_data_validation(dv_avail)
    ws.add_data_validation(dv_pmjay)

    dv_status.add(f"H{start_row}:H{end_row}")
    dv_ct.add(f"J{start_row}:J{end_row}")
    dv_surg.add(f"L{start_row}:L{end_row}")
    dv_avail.add(f"M{start_row}:N{end_row}")
    dv_pmjay.add(f"O{start_row}:O{end_row}")

    # Conditional Formatting across columns A:P based on Column H ($H5)
    target_range = f"A{start_row}:P{end_row}"
    ws.conditional_formatting.add(
        target_range,
        FormulaRule(
            formula=[f'$H{start_row}="Answered (Full)"'],
            fill=PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid"),
            font=Font(color="166534"),
        ),
    )
    ws.conditional_formatting.add(
        target_range,
        FormulaRule(
            formula=[f'$H{start_row}="Partial / Unsure"'],
            fill=PatternFill(start_color="FEF9C3", end_color="FEF9C3", fill_type="solid"),
            font=Font(color="854D0E"),
        ),
    )
    ws.conditional_formatting.add(
        target_range,
        FormulaRule(
            formula=[f'$H{start_row}="No Answer / Refused"'],
            fill=PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid"),
            font=Font(color="991B1B"),
        ),
    )

    widths = [4, 22, 42, 12, 16, 19, 19, 20, 21, 16, 15, 16, 15, 15, 18, 28]
    for col_idx, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(col_idx)].width = w

    ws.freeze_panes = f"D{start_row}"
    wb.save(XLSX_OUT)


def main() -> None:
    rows = load_rows()
    build_pdf(rows)
    build_excel(rows)
    print(f"Generated {PDF_OUT} ({PDF_OUT.stat().st_size} bytes)")
    print(f"Generated {XLSX_OUT} ({XLSX_OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
