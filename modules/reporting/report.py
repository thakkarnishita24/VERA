"""PDF and CSV reporting. Every report states its source documents and page references."""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

NAVY = colors.HexColor("#1F2A44")
BLUE = colors.HexColor("#2E86C1")
LIGHT = colors.HexColor("#F4F6F8")


def _styles():
    base = getSampleStyleSheet()
    base.add(ParagraphStyle("VSmall", parent=base["BodyText"], fontSize=8.5, leading=11))
    base.add(ParagraphStyle("VH2", parent=base["Heading2"], textColor=NAVY, spaceBefore=10, spaceAfter=4))
    return base


def _p(text: str, style) -> Paragraph:
    return Paragraph(escape(str(text)), style)


def _table(rows: list[list[str]], widths: list[float], style) -> Table:
    data = [[_p(c, style) for c in row] for row in rows]
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#C5CCD6")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    return t


def build_pdf_report(path: Path, data: dict) -> Path:
    """data keys: vendor, assessment, controls (list of dict), findings (list), subprocessors (list),
    questions (list), audit (list), decisions (list), sources (list of dict), ai (dict), disclaimer (str)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    s = _styles()
    v, a = data["vendor"], data["assessment"]
    story = [
        _p("VERA - Vendor Evidence and Risk Assessment Report", s["Title"]),
        _p("All vendor, document and personnel details in this project are fictional and clearly marked as synthetic.", s["VSmall"]),
        Spacer(1, 6),
        _p("1. Vendor profile", s["VH2"]),
    ]
    profile_rows = [["Field", "Value"]] + [[k, str(val)] for k, val in [
        ("Vendor", v["name"]), ("Industry", v["industry"]), ("Service", v["service_description"]),
        ("Criticality", v["criticality"]), ("Data access level", v["data_access_level"]),
        ("Personal data", v["processes_personal_data"]), ("Financial data", v["processes_financial_data"]),
        ("Confidential data", v["processes_confidential_data"]), ("Country", v["country"]),
        ("Cloud provider", v["cloud_provider"]), ("Business owner", v["business_owner"]),
    ]]
    story.append(_table(profile_rows, [45 * mm, 120 * mm], s["VSmall"]))

    story += [_p("2. Assessment summary", s["VH2"]),
              _table([["Measure", "Score", "Category / label"],
                      ["Assessment date", a["assessed_at"], ""],
                      ["Inherent risk", f"{a['inherent_score']:.2f} / 5", a["inherent_category"]],
                      ["Control effectiveness", a["control_effectiveness"], ""],
                      ["Residual risk", f"{a['residual_score']:.2f} / 5", a["residual_category"]],
                      ["Evidence reliability", f"{a['evidence_reliability']:.1f} / 100", a["evidence_reliability_label"]],
                      ["Confidence", f"{a['confidence']:.0%}", ""]],
                     [55 * mm, 40 * mm, 70 * mm], s["VSmall"])]

    story += [_p("3. Risk calculation breakdown", s["VH2"])]
    story += [_p(step, s["VSmall"]) for step in a["steps"]]

    story += [_p("4. Control assessment summary", s["VH2"])]
    ctrl_rows = [["Control", "Name", "Status", "Quality", "Source references"]]
    for c in data["controls"]:
        refs = "; ".join(f"{r['document']} {r['reference']}" for r in c["supporting_references"][:3]) or "none"
        ctrl_rows.append([c["control_id"], c["control_name"], c["status"], f"{c['quality_score']:.0f}", refs])
    story.append(_table(ctrl_rows, [20 * mm, 45 * mm, 38 * mm, 15 * mm, 52 * mm], s["VSmall"]))

    story += [_p("5. Contradiction and evidence findings", s["VH2"])]
    f_rows = [["Kind", "Severity", "Finding", "Sources", "Clarification question"]]
    for f in data["findings"]:
        f_rows.append([f["kind"], f["severity"], f["title"], f"{f['source_a']} / {f['source_b']}".strip(" /"), f["clarification_question"]])
    story.append(_table(f_rows if len(f_rows) > 1 else [f_rows[0], ["none", "", "No findings recorded", "", ""]],
                        [30 * mm, 18 * mm, 45 * mm, 40 * mm, 37 * mm], s["VSmall"]))

    story += [_p("6. Missing evidence", s["VH2"])]
    missing = [m for c in data["controls"] for m in c["missing_information"]]
    story += [_p(f"- {m}", s["VSmall"]) for m in (missing or ["None recorded."])]

    story += [_p("7. Fourth-party dependencies", s["VH2"])]
    sp_rows = [["Subprocessor", "Service", "Hosting", "Criticality", "Parent", "Source"]]
    for sp in data["subprocessors"]:
        sp_rows.append([sp["name"], sp["service_provided"], sp["hosting_country"] or "not disclosed",
                        sp["criticality"], sp["parent_vendor"] or "", sp["source_ref"]])
    story.append(_table(sp_rows if len(sp_rows) > 1 else [sp_rows[0], ["none disclosed", "", "", "", "", ""]],
                        [35 * mm, 45 * mm, 25 * mm, 20 * mm, 25 * mm, 25 * mm], s["VSmall"]))

    story += [_p("8. Recommended remediation and follow-up questions", s["VH2"])]
    story += [_p(f"- [{q['priority']}] {q['question']} (Expected: {q['expected_evidence']})", s["VSmall"]) for q in data["questions"]] \
        or [_p("No open follow-up questions.", s["VSmall"])]

    story += [_p("9. AI-generated observations", s["VH2"]),
              _p(f"Engine: {data['ai']['engine_label']}", s["VSmall"])]
    if data["ai"].get("note"):
        story.append(_p(f"Note: {data['ai']['note']}", s["VSmall"]))
    story.append(_p(data["ai"]["executive_summary"], s["VSmall"]))
    story += [_p(f"- {o}", s["VSmall"]) for o in data["ai"]["key_observations"]]
    story.append(_p("These observations are generated from the structured results above. They are not verified findings and must be reviewed by a human assessor.", s["VSmall"]))

    story += [_p("10. Human assessor decisions", s["VH2"])]
    dec_rows = [["Time", "Action", "Detail"]] + [[d["timestamp"], d["action"], d["detail"]] for d in data["decisions"]]
    story.append(_table(dec_rows if len(dec_rows) > 1 else [dec_rows[0], ["-", "No decisions recorded", ""]],
                        [35 * mm, 45 * mm, 85 * mm], s["VSmall"]))

    story += [_p("11. Source documents", s["VH2"])]
    src_rows = [["Document", "Type", "Published", "Expires", "Pages / sections"]] + [
        [d["filename"], d["doc_type"], d["publication_date"] or "not stated", d["expiry_date"] or "not stated", d["refs"]]
        for d in data["sources"]]
    story.append(_table(src_rows, [55 * mm, 40 * mm, 22 * mm, 22 * mm, 36 * mm], s["VSmall"]))

    story += [Spacer(1, 8), _p(data.get("disclaimer", "Generated by VERA. Results depend on the documents supplied."), s["VSmall"]),
              _p(f"Generated {dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}", s["VSmall"])]

    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
                            title="VERA assessment report", author="VERA")
    doc.build(story)
    return path


def assessment_csv(rows: list[dict]) -> bytes:
    """CSV export of control-level assessment results."""
    buf = io.StringIO()
    if not rows:
        return b""
    writer = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
    writer.writeheader()
    for r in rows:
        writer.writerow({k: (json.dumps(v) if isinstance(v, (list, dict)) else v) for k, v in r.items()})
    return buf.getvalue().encode("utf-8")
