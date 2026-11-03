"""Printable prescription (Rx) PDF: doctor letterhead with registration
number, patient strip, medicines table, advice and follow-up, signature line.
Reuses the reportlab styles from services.pdf (Latin text only).
"""

import io
from html import escape

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from models.doctor import Doctor
from models.patient import Patient
from models.report import Report
from services.pdf import _GRAPHITE, _INK, _RULE, _SEAL, _meta_block, _rule, _styles


def _t(field) -> str:
    return escape(field.text) if field is not None and field.text else "-"


def build_prescription_pdf(report: Report, patient: Patient, doctor: Doctor) -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4,
        topMargin=16 * mm, bottomMargin=16 * mm,
        leftMargin=20 * mm, rightMargin=20 * mm,
    )
    st = _styles()
    story = []

    # Letterhead
    story.append(Paragraph(escape(doctor.clinic_name or doctor.full_name), st["clinic"]))
    line = escape(doctor.full_name)
    extra = " ".join(x for x in [doctor.qualification, doctor.specialization] if x)
    if extra:
        line += " - " + escape(extra)
    story.append(Paragraph(line, st["clinic_sub"]))
    if doctor.registration_number:
        reg = f"Reg. No. {escape(doctor.registration_number)}"
        if doctor.state_medical_council:
            reg += f" ({escape(doctor.state_medical_council)})"
        story.append(Paragraph(reg, st["clinic_sub"]))
    if getattr(doctor, "clinic_address", None):
        story.append(Paragraph(escape(doctor.clinic_address), st["clinic_sub"]))
    story.append(Spacer(1, 4 * mm))
    story.append(_rule())
    story.append(Spacer(1, 3 * mm))

    date_txt = (
        report.confirmed_at.strftime("%d %b %Y") if report.confirmed_at else "-"
    )
    meta = Table(
        [[
            _meta_block(st, "Patient", escape(patient.full_name)),
            _meta_block(st, "Age / Gender", f"{patient.age} / {patient.gender.value.title()}"),
            _meta_block(st, "Patient ID", escape(patient.short_id)),
            _meta_block(st, "Date", date_txt),
        ]],
        colWidths=[55 * mm, 30 * mm, 35 * mm, 35 * mm],
    )
    meta.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
    ]))
    story.append(meta)

    allergies = getattr(patient, "allergies", None) or []
    if allergies:
        story.append(Spacer(1, 2 * mm))
        story.append(Paragraph(
            "<b>Known allergies:</b> " + escape(", ".join(allergies)), st["body"]
        ))

    if report.diagnosis:
        story.append(Paragraph("DIAGNOSIS", st["heading"]))
        story.append(Paragraph(
            "; ".join(escape(d.text) for d in report.diagnosis), st["body"]
        ))

    story.append(Paragraph("Rx", ParagraphStyle(
        "rx", parent=st["body"], fontSize=20, leading=24, textColor=_SEAL,
        fontName="Helvetica-Bold", spaceBefore=12, spaceAfter=4,
    )))

    cell = ParagraphStyle("pc", parent=st["body"], fontSize=10, leading=13)
    head = ParagraphStyle("ph", parent=cell, textColor=_GRAPHITE, fontName="Helvetica-Bold", fontSize=8.5)
    rows = [[Paragraph(h, head) for h in ("#", "Medicine", "Dose", "Frequency", "Duration", "Instructions")]]
    for i, m in enumerate(report.medications, 1):
        rows.append([
            Paragraph(str(i), cell),
            Paragraph(f"<b>{_t(m.name)}</b>", cell),
            Paragraph(_t(m.dosage), cell),
            Paragraph(_t(m.frequency), cell),
            Paragraph(_t(m.duration), cell),
            Paragraph(_t(m.instructions), cell),
        ])
    if len(rows) == 1:
        rows.append([Paragraph("", cell), Paragraph("No medicines prescribed", cell)] + [Paragraph("", cell)] * 4)
    table = Table(rows, colWidths=[8 * mm, 40 * mm, 20 * mm, 26 * mm, 22 * mm, 54 * mm])
    table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, 0), 0.75, _RULE),
        ("LINEBELOW", (0, 1), (-1, -1), 0.5, _RULE),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(table)

    fu = report.followup
    if fu.duration or fu.instructions:
        story.append(Paragraph("ADVICE / FOLLOW-UP", st["heading"]))
        if fu.instructions:
            story.append(Paragraph(escape(fu.instructions.text), st["body"]))
        if fu.duration:
            story.append(Paragraph(f"Review: {escape(fu.duration.text)}", st["body"]))

    # Signature block
    story.append(Spacer(1, 22 * mm))
    sig = Table(
        [[Paragraph("", st["body"]), [
            Paragraph("_______________________", st["body"]),
            Paragraph(escape(doctor.full_name), st["body"]),
            Paragraph(
                f"Reg. No. {escape(doctor.registration_number or '-')}", st["footer"]
            ),
        ]]],
        colWidths=[100 * mm, 70 * mm],
    )
    sig.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    story.append(sig)

    story.append(Spacer(1, 6 * mm))
    story.append(_rule())
    story.append(Paragraph(
        "Prepared with AI assistance; reviewed and confirmed by the prescribing doctor. "
        "Take medicines only as directed.", st["footer"],
    ))

    doc.build(story)
    return buffer.getvalue()
