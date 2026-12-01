"""Report generation and retrieval.

A report is generated once per session, from that session's transcript.
Generation is triggered explicitly by the doctor (not automatic), since
extraction costs an API call once real NLP lands.

Reports are immutable once confirmed. The patient card may only be
generated from a confirmed report — a patient must never see clinical
content the doctor has not signed off on.
"""
from services import pdf as pdf_service
from services import prescription as prescription_service
from services import email as email_service
from services import tts as tts_service
from services import card_email
from fastapi.responses import Response
from datetime import datetime, timezone

import asyncio

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr

import database as db
from middleware.auth import get_approved_doctor
from models.common import Language
from models.doctor import Doctor
from models.patient import Patient
from models.report import PatientCard, Report
from models.session import Session
from models.report import PatientCard, ReferralCreate, ReferralSummary, Report, ReportUpdate
from config import settings
from services import auto_send
from services import card as card_service
from services import nlp
from services import fhir
from services import icd as icd_service
from services import drug_interactions as interaction_service
from services.allergy_check import SafetyCheck, run_safety_check
from services import reminders as reminder_service

router = APIRouter(prefix="/api/sessions", tags=["reports"])


class EmailCardRequest(BaseModel):
    to_email: str


class ReportEmailRequest(BaseModel):
    to_email: EmailStr


class EmailReferralRequest(BaseModel):
    to_email: str


class ConfirmRequest(BaseModel):
    # The doctor has seen the allergy / interaction warnings and still wants
    # to confirm. Without this, a report with warnings is not confirmed.
    acknowledge_warnings: bool = False


async def _send_email_or_502(**kwargs) -> None:
    """Send mail without freezing the server, and turn a mail failure into a
    clear error instead of a 500."""
    try:
        if kwargs.get("attachments") or kwargs.get("html"):
            kwargs.setdefault("attachments", [])
            await asyncio.to_thread(email_service.send_email_with_attachments, **kwargs)
        else:
            kwargs.pop("attachments", None)
            await asyncio.to_thread(email_service.send_email, **kwargs)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The email could not be sent. Check the address and try again.",
        )


async def _owned_session(session_id: str, doctor_id: str) -> Session:
    doc = await db.sessions().find_one({"id": session_id, "doctor_id": doctor_id})
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Session not found"
        )
    return Session(**doc)


async def _owned_patient(patient_id: str, doctor_id: str) -> Patient:
    doc = await db.patients().find_one({"id": patient_id, "doctor_id": doctor_id})
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found"
        )
    return Patient(**doc)


@router.post("/{session_id}/report", response_model=Report, status_code=201)
async def generate_report(
    session_id: str,
    current: Doctor = Depends(get_approved_doctor),
) -> Report:
    """Generate (or regenerate) the structured report for a session.

    Regenerating a CONFIRMED report is rejected — confirmed records are
    immutable, and regenerating would silently overwrite a signed-off
    document.
    """
    session = await _owned_session(session_id, current.id)

    # Nothing may be processed without the patient's consent (the recording
    # screen gates on it, but the server must not rely on the UI).
    if not session.consent_given:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Patient consent has not been recorded for this consultation",
        )

    existing = await db.reports().find_one({"session_id": session_id})
    if existing and existing.get("confirmed"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Case sheet is confirmed and cannot be regenerated",
        )

    if not (session.transcript or "").strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="There is no transcript yet - record the consultation first",
        )

    previous_status = session.status.value
    await db.sessions().update_one(
        {"id": session_id}, {"$set": {"status": "processing"}}
    )

    try:
        report = await nlp.extract_report(
            transcript=session.transcript,
            session_id=session.id,
            doctor_id=current.id,
            patient_id=session.patient_id,
        )
    except Exception:
        # Do not leave the session stuck on "processing" forever.
        await db.sessions().update_one(
            {"id": session_id}, {"$set": {"status": previous_status}}
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The case sheet could not be generated. Please try again.",
        )

    await db.reports().update_one(
        {"session_id": session_id},
        {"$set": report.model_dump()},
        upsert=True,
    )

    await db.sessions().update_one(
        {"id": session_id},
        {
            "$set": {
                "status": "ready",
                "report_generated_at": report.generated_at,
            }
        },
    )
    return report


@router.get("/{session_id}/report", response_model=Report)
async def get_report(
    session_id: str,
    current: Doctor = Depends(get_approved_doctor),
) -> Report:
    await _owned_session(session_id, current.id)  # ownership check

    doc = await db.reports().find_one({"session_id": session_id})
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Case sheet not generated yet"
        )
    return Report(**doc)

@router.patch("/{session_id}/report", response_model=Report)
async def update_report(
    session_id: str,
    payload: ReportUpdate,
    current: Doctor = Depends(get_approved_doctor),
) -> Report:
    """Doctor edits to a report. Rejected once confirmed — confirmed
    records are immutable.
    """
    await _owned_session(session_id, current.id)  # ownership check

    existing = await db.reports().find_one({"session_id": session_id})
    if existing is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Case sheet not generated yet"
        )
    if existing.get("confirmed"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Case sheet is confirmed and cannot be edited",
        )

    sent = payload.model_dump(exclude_unset=True)
    updates = {k: v for k, v in sent.items() if v is not None}
    # The chief complaint can be cleared by sending null.
    if "chief_complaint" in sent and sent["chief_complaint"] is None:
        updates["chief_complaint"] = None
    # Nested models (medications, followup) need dict conversion for Mongo.
    for key in ("medications", "followup"):
        if key in updates:
            val = updates[key]
            updates[key] = (
                [m if isinstance(m, dict) else m.model_dump() for m in val]
                if key == "medications"
                else (val if isinstance(val, dict) else val.model_dump())
            )
    for key in ("chief_complaint", "symptoms", "diagnosis", "family_history"):
        if key in updates:
            val = updates[key]
            if key == "chief_complaint" and not isinstance(val, dict):
                updates[key] = val.model_dump()
            elif key in ("symptoms", "diagnosis", "family_history"):
                updates[key] = [f if isinstance(f, dict) else f.model_dump() for f in val]

    if updates:
        await db.reports().update_one(
            {"session_id": session_id},
            {"$set": updates},
        )

    updated = await db.reports().find_one({"session_id": session_id})
    return Report(**updated)


@router.post("/{session_id}/report/icd-codes", response_model=Report)
async def generate_icd_codes(
    session_id: str,
    current: Doctor = Depends(get_approved_doctor),
) -> Report:
    """Map this report's diagnoses to ICD-10-CM codes and attach them."""
    await _owned_session(session_id, current.id)  # ownership check

    doc = await db.reports().find_one({"session_id": session_id})
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Case sheet not generated yet"
        )
    report = Report(**doc)
    if report.confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Case sheet is confirmed and locked",
        )

    diagnosis_texts = [d.text for d in report.diagnosis]
    codes = await icd_service.code_report_diagnoses(diagnosis_texts)

    await db.reports().update_one(
        {"session_id": session_id},
        {"$set": {"icd_codes": [c.model_dump() for c in codes]}},
    )

    updated = await db.reports().find_one({"session_id": session_id})
    return Report(**updated)


@router.post("/{session_id}/report/interactions", response_model=Report)
async def check_drug_interactions(
    session_id: str,
    current: Doctor = Depends(get_approved_doctor),
) -> Report:
    """Check this report's medications against the curated interaction
    table and attach any flagged pairs."""
    await _owned_session(session_id, current.id)  # ownership check

    doc = await db.reports().find_one({"session_id": session_id})
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Case sheet not generated yet"
        )
    report = Report(**doc)
    if report.confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Case sheet is confirmed and locked",
        )

    medication_names = [m.name.text for m in report.medications]
    warnings = interaction_service.check_interactions(medication_names)

    await db.reports().update_one(
        {"session_id": session_id},
        {"$set": {"interaction_warnings": [w.model_dump() for w in warnings]}},
    )

    updated = await db.reports().find_one({"session_id": session_id})
    return Report(**updated)


@router.get("/{session_id}/report/safety", response_model=SafetyCheck)
async def report_safety_check(
    session_id: str,
    current: Doctor = Depends(get_approved_doctor),
) -> SafetyCheck:
    """Live safety screen: the report's medicines against the patient's
    recorded allergies and the curated interaction table. Nothing is stored;
    it is recomputed every time so it always reflects the latest edits."""
    session = await _owned_session(session_id, current.id)
    patient = await _owned_patient(session.patient_id, current.id)
    doc = await db.reports().find_one({"session_id": session_id})
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Case sheet not generated yet"
        )
    report = Report(**doc)
    names = [m.name.text for m in report.medications]
    return run_safety_check(patient.allergies, names)


@router.post("/{session_id}/report/confirm", response_model=Report)
async def confirm_report(
    session_id: str,
    background_tasks: BackgroundTasks,
    payload: ConfirmRequest | None = None,
    current: Doctor = Depends(get_approved_doctor),
) -> Report:
    """Lock the report as confirmed. Irreversible — no unconfirm endpoint.

    This is the doctor's sign-off. Once confirmed, the report is immutable,
    the patient card becomes generatable, and a follow-up reminder is
    scheduled if the report has a parseable follow-up duration and the
    patient has an email on file. The confirmed report PDF is also
    auto-sent to the patient (email + a WhatsApp heads-up), in the
    background — see services/auto_send.py.
    """
    session = await _owned_session(session_id, current.id)  # ownership check

    doc = await db.reports().find_one({"session_id": session_id})
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Case sheet not generated yet"
        )
    if doc.get("confirmed"):
        return Report(**doc)  # already confirmed — idempotent, not an error

    # The allergy and interaction screen always runs at confirm. If it finds
    # anything, the doctor must acknowledge it explicitly; the result is then
    # saved with the report so the signed-off record shows what was flagged.
    patient_for_check = await _owned_patient(session.patient_id, current.id)
    to_check = Report(**doc)
    safety = run_safety_check(
        patient_for_check.allergies, [m.name.text for m in to_check.medications]
    )
    flagged = [w.message for w in safety.allergy_warnings] + [
        f"{w.drug_a} + {w.drug_b}" for w in safety.interaction_warnings
    ]
    if flagged and not (payload and payload.acknowledge_warnings):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Safety warnings need your acknowledgement before confirming: "
            + "; ".join(flagged),
        )

    confirmed_at = datetime.now(timezone.utc)

    # Only one request can flip confirmed False -> True. A second, simultaneous
    # confirm matches nothing here and must not send the emails again.
    flipped = await db.reports().update_one(
        {"session_id": session_id, "confirmed": {"$ne": True}},
        {
            "$set": {
                "confirmed": True,
                "confirmed_at": confirmed_at,
                "interaction_warnings": [
                    w.model_dump() for w in safety.interaction_warnings
                ],
            }
        },
    )
    if flipped.matched_count == 0:
        return Report(**await db.reports().find_one({"session_id": session_id}))

    await db.sessions().update_one(
        {"id": session_id},
        {
            "$set": {
                "status": "confirmed",
                "encounter_end": confirmed_at,
                "confirmed_at": confirmed_at,
            }
        },
    )

    updated = await db.reports().find_one({"session_id": session_id})
    confirmed_report = Report(**updated)

    patient = await _owned_patient(session.patient_id, current.id)
    await reminder_service.schedule_followup_reminder(confirmed_report, patient)

    background_tasks.add_task(
        auto_send.send_report_to_patient, confirmed_report, patient, current
    )

    return confirmed_report


@router.post("/{session_id}/report/resend", response_model=Report)
async def resend_report_email(
    session_id: str,
    current: Doctor = Depends(get_approved_doctor),
) -> Report:
    """Try the email to the patient again (after a failure, or once a wrong
    address has been corrected). Only for a confirmed case sheet."""
    session = await _owned_session(session_id, current.id)
    doc = await db.reports().find_one({"session_id": session_id})
    if doc is None or not doc.get("confirmed"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only a confirmed case sheet can be sent",
        )
    patient = await _owned_patient(session.patient_id, current.id)
    await auto_send.send_report_to_patient(Report(**doc), patient, current)
    return Report(**await db.reports().find_one({"session_id": session_id}))


@router.post("/{session_id}/report/email")
async def email_report(
    session_id: str,
    payload: ReportEmailRequest,
    current: Doctor = Depends(get_approved_doctor),
) -> dict:
    """Email the confirmed case sheet (PDF) to any address the doctor types.
    Separate from the automatic send, which goes to the email on file."""
    session = await _owned_session(session_id, current.id)
    doc = await db.reports().find_one({"session_id": session_id})
    if doc is None or not doc.get("confirmed"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only a confirmed case sheet can be sent",
        )
    report = Report(**doc)
    patient = await _owned_patient(session.patient_id, current.id)

    pdf_bytes = await asyncio.to_thread(
        pdf_service.build_report_pdf, report, patient, current
    )
    await _send_email_or_502(
        to_address=payload.to_email,
        subject=f"Your visit case sheet - {patient.full_name}",
        body=(
            f"Dear {patient.full_name},\n\n"
            f"Your visit case sheet from Dr. {current.full_name} is attached.\n\n"
            "Regards,\nMedBridge AI"
        ),
        attachments=[
            email_service.EmailAttachment(
                filename=f"case-sheet-{patient.short_id}.pdf", content=pdf_bytes
            )
        ],
    )
    return {"sent": True}


@router.post("/{session_id}/referral", response_model=ReferralSummary, status_code=201)
async def create_referral(
    session_id: str,
    payload: ReferralCreate,
    background_tasks: BackgroundTasks,
    current: Doctor = Depends(get_approved_doctor),
) -> ReferralSummary:
    """Generate (or regenerate) the referral summary for a session.

    Only permitted once the report is confirmed — same rule as the patient
    card, since this is a clinical handoff document. Any field left blank
    in the payload is pre-filled from the report where possible: `reason`
    from the extracted followup.referral text, the rest snapshotted from
    the confirmed report's diagnosis/ICD codes/medications.

    Auto-sends the full referral PDF to the patient in the background. The
    receptionist does NOT get this call's output — she sees a trimmed,
    logistics-only view via GET /api/receptionist/referrals (no diagnosis,
    ICD codes, or medications), since this document carries full clinical
    content and her access is deliberately scoped below that.
    """
    session = await _owned_session(session_id, current.id)  # ownership check

    report_doc = await db.reports().find_one({"session_id": session_id})
    if report_doc is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Generate the case sheet before the referral summary",
        )
    report = Report(**report_doc)

    if not report.confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Confirm the case sheet before generating the referral summary",
        )

    reason = payload.reason
    if not reason and report.followup.referral:
        reason = report.followup.referral.text
    if not reason:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No referral reason was extracted from the transcript — "
            "provide one in the request",
        )

    referral = ReferralSummary(
        session_id=session_id,
        specialist_name=payload.specialist_name,
        department=payload.department,
        reason=reason,
        chief_complaint=report.chief_complaint.text if report.chief_complaint else None,
        diagnosis=[d.text for d in report.diagnosis],
        icd_codes=[f"{c.code} - {c.display}" + ("" if c.verified else " (unverified - confirm before use)") for c in report.icd_codes],
        medications=[
            " — ".join(
                part
                for part in (
                    m.name.text,
                    m.dosage.text if m.dosage else None,
                    m.frequency.text if m.frequency else None,
                )
                if part
            )
            for m in report.medications
        ],
    )

    await db.referral_summaries().update_one(
        {"session_id": session_id},
        {"$set": referral.model_dump()},
        upsert=True,
    )

    patient = await _owned_patient(session.patient_id, current.id)
    background_tasks.add_task(
        auto_send.send_referral_to_patient, referral, patient, current
    )

    return referral


@router.get("/{session_id}/referral", response_model=ReferralSummary)
async def get_referral(
    session_id: str,
    current: Doctor = Depends(get_approved_doctor),
) -> ReferralSummary:
    await _owned_session(session_id, current.id)  # ownership check

    doc = await db.referral_summaries().find_one({"session_id": session_id})
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Referral summary not generated yet"
        )
    return ReferralSummary(**doc)


@router.post("/{session_id}/referral/email")
async def email_referral(
    session_id: str,
    payload: EmailReferralRequest,
    current: Doctor = Depends(get_approved_doctor),
) -> dict:
    """Send the referral letter directly to the specialist by email —
    same pattern as email_card: real SMTP send, no mail-client popup.
    """
    session = await _owned_session(session_id, current.id)

    referral_doc = await db.referral_summaries().find_one({"session_id": session_id})
    if referral_doc is None:
        raise HTTPException(status_code=404, detail="Referral summary not generated yet")
    referral = ReferralSummary(**referral_doc)

    patient = await _owned_patient(session.patient_id, current.id)

    to_line = referral.specialist_name or "Colleague"
    if referral.department:
        to_line += f", {referral.department}"

    body_lines = [
        f"To: {to_line}",
        "",
        f"Re: {patient.full_name} "
        f"({patient.age} / {patient.gender.value.title()}, ID {patient.short_id})",
        "",
        "Reason for referral:",
        referral.reason,
    ]
    if referral.chief_complaint:
        body_lines += ["", "Chief complaint:", referral.chief_complaint]
    if referral.diagnosis:
        body_lines += ["", "Diagnosis:", *[f"- {d}" for d in referral.diagnosis]]
    if referral.icd_codes:
        body_lines += ["", "ICD-10-CM codes:", *[f"- {c}" for c in referral.icd_codes]]
    if referral.medications:
        body_lines += ["", "Current medications:", *[f"- {m}" for m in referral.medications]]

    body_lines += ["", "Regards,", current.full_name]
    if current.registration_number:
        signoff = f"Reg. No. {current.registration_number}"
        if current.state_medical_council:
            signoff += f" ({current.state_medical_council})"
        body_lines.append(signoff)

    await _send_email_or_502(
        to_address=payload.to_email,
        subject=f"Referral: {patient.full_name}",
        body="\n".join(body_lines),
    )
    return {"sent": True}


@router.get("/{session_id}/referral/pdf")
async def export_referral_pdf(
    session_id: str,
    current: Doctor = Depends(get_approved_doctor),
) -> Response:
    """Download the referral summary as a PDF letter."""
    session = await _owned_session(session_id, current.id)

    referral_doc = await db.referral_summaries().find_one({"session_id": session_id})
    if referral_doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Referral summary not generated yet"
        )
    referral = ReferralSummary(**referral_doc)

    patient = await _owned_patient(session.patient_id, current.id)

    pdf_bytes = pdf_service.build_referral_pdf(referral, patient, current)

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="referral-{patient.short_id}.pdf"'
        },
    )


@router.post("/{session_id}/card", response_model=PatientCard, status_code=201)
async def generate_card(
    session_id: str,
    language: Language,
    background_tasks: BackgroundTasks,
    current: Doctor = Depends(get_approved_doctor),
) -> PatientCard:
    """Generate the patient explanation card, in the given language.

    Only permitted once the report is confirmed — a patient must never see
    clinical content the doctor has not signed off on. Auto-sends the card
    PDF to the patient (email + WhatsApp heads-up) in the background.
    """
    session = await _owned_session(session_id, current.id)

    report_doc = await db.reports().find_one({"session_id": session_id})
    if report_doc is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Generate the case sheet before the patient card",
        )
    report = Report(**report_doc)

    if not report.confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Confirm the case sheet before generating the patient card",
        )

    patient = await _owned_patient(session.patient_id, current.id)

    card = await card_service.generate_card(report, language, patient.full_name)

    await db.patient_cards().update_one(
        {"session_id": session_id, "language": language.value},
        {"$set": card.model_dump()},
        upsert=True,
    )

    if settings.auto_send_card:
        background_tasks.add_task(auto_send.send_card_to_patient, card, patient)

    return card


@router.get("/{session_id}/card", response_model=PatientCard)
async def get_card(
    session_id: str,
    language: Language,
    current: Doctor = Depends(get_approved_doctor),
) -> PatientCard:
    await _owned_session(session_id, current.id)

    doc = await db.patient_cards().find_one(
        {"session_id": session_id, "language": language.value}
    )
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Card not generated yet"
        )
    return PatientCard(**doc)


@router.post("/{session_id}/card/email")
async def email_card(
    session_id: str,
    language: Language,
    payload: EmailCardRequest,
    current: Doctor = Depends(get_approved_doctor),
) -> dict:
    """Actually send the patient card by email via SMTP — no browser
    mail-client popup, this really sends.
    """
    session = await _owned_session(session_id, current.id)

    card_doc = await db.patient_cards().find_one(
        {"session_id": session_id, "language": language.value}
    )
    if card_doc is None:
        raise HTTPException(status_code=404, detail="Card not generated yet")
    card = PatientCard(**card_doc)

    patient = await _owned_patient(session.patient_id, current.id)

    attachments = []
    try:
        pdf_bytes = await pdf_service.build_card_pdf(card, patient.full_name)
        attachments.append(
            email_service.EmailAttachment(
                filename=f"card-{patient.short_id}-{language.value}.pdf", content=pdf_bytes
            )
        )
    except Exception:
        pass  # the text body below still carries the whole card
    audio = await asyncio.to_thread(tts_service.card_audio, card)
    if audio:
        attachments.append(
            email_service.EmailAttachment(
                filename=f"card-{patient.short_id}-{language.value}.mp3",
                content=audio,
                mime_subtype="mpeg",
            )
        )

    plain, html = card_email.build_card_email(
        card,
        audio_attached=bool(audio),
        pdf_attached=any(a.filename.endswith(".pdf") for a in attachments),
    )
    await _send_email_or_502(
        to_address=payload.to_email,
        subject=f"Visit summary for {patient.full_name}",
        body=plain,
        html=html,
        attachments=attachments,
    )
    return {"sent": True, "audio_attached": bool(audio)}


@router.get("/{session_id}/fhir")
async def export_fhir(
    session_id: str,
    current: Doctor = Depends(get_approved_doctor),
) -> dict:
    """Export the confirmed report as a FHIR R4 Bundle.

    Schema-conformant export only — not live ABDM Health Stack submission.
    """
    session = await _owned_session(session_id, current.id)

    report_doc = await db.reports().find_one({"session_id": session_id})
    if report_doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Case sheet not generated yet"
        )
    report = Report(**report_doc)

    if not report.confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Case sheet must be confirmed before FHIR export",
        )

    patient = await _owned_patient(session.patient_id, current.id)

    return fhir.build_fhir_bundle(report, session, patient, current)

@router.get("/{session_id}/pdf")
async def export_pdf(
    session_id: str,
    current: Doctor = Depends(get_approved_doctor),
) -> Response:
    """Download the confirmed report as a PDF."""
    session = await _owned_session(session_id, current.id)

    report_doc = await db.reports().find_one({"session_id": session_id})
    if report_doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Case sheet not generated yet"
        )
    report = Report(**report_doc)

    if not report.confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Case sheet must be confirmed before PDF export",
        )

    patient = await _owned_patient(session.patient_id, current.id)

    pdf_bytes = pdf_service.build_report_pdf(report, patient, current)

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="case-sheet-{patient.short_id}.pdf"'
        },
    )

async def _confirmed_rx_context(session_id: str, current: Doctor):
    session = await _owned_session(session_id, current.id)
    report_doc = await db.reports().find_one({"session_id": session_id})
    if report_doc is None:
        raise HTTPException(status_code=404, detail="Case sheet not generated yet")
    report = Report(**report_doc)
    if not report.confirmed:
        raise HTTPException(
            status_code=400, detail="Confirm the case sheet before issuing a prescription"
        )
    patient = await _owned_patient(session.patient_id, current.id)
    return report, patient


@router.get("/{session_id}/prescription.pdf")
async def export_prescription_pdf(
    session_id: str,
    current: Doctor = Depends(get_approved_doctor),
) -> Response:
    """Printable prescription with the doctor's registration number."""
    report, patient = await _confirmed_rx_context(session_id, current)
    pdf_bytes = prescription_service.build_prescription_pdf(report, patient, current)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="prescription-{patient.short_id}.pdf"'
        },
    )


@router.post("/{session_id}/prescription/send")
async def send_prescription(
    session_id: str,
    current: Doctor = Depends(get_approved_doctor),
) -> dict:
    """Email the prescription PDF to the patient; WhatsApp gets a short note
    (WhatsApp here is text-only, see services/whatsapp.py)."""
    import asyncio

    from services import whatsapp as whatsapp_service

    report, patient = await _confirmed_rx_context(session_id, current)
    if not patient.email and not patient.phone:
        raise HTTPException(
            status_code=400, detail="This patient has no email or phone on record"
        )

    email_sent = False
    whatsapp_sent = False
    if patient.email:
        pdf_bytes = await asyncio.to_thread(
            prescription_service.build_prescription_pdf, report, patient, current
        )
        await asyncio.to_thread(
            email_service.send_email_with_attachments,
            to_address=patient.email,
            subject=f"Your prescription - {patient.full_name}",
            body=(
                f"Dear {patient.full_name},\n\n"
                f"Your prescription from Dr. {current.full_name} is attached.\n\n"
                "Regards,\nMedBridge AI"
            ),
            attachments=[
                email_service.EmailAttachment(
                    filename=f"prescription-{patient.short_id}.pdf", content=pdf_bytes
                )
            ],
        )
        email_sent = True
    if patient.phone:
        meds = ", ".join(m.name.text for m in report.medications[:6]) or "no medicines"
        whatsapp_sent = await whatsapp_service.send_whatsapp_message(
            patient.phone,
            f"Hi {patient.full_name}, your prescription from Dr. {current.full_name} "
            f"({meds}) "
            + ("has been emailed to you." if email_sent else "is ready at the clinic.")
            + " - MedBridge AI",
        )
    return {"email_sent": email_sent, "whatsapp_sent": whatsapp_sent}


@router.get("/{session_id}/card/audio")
async def card_audio(
    session_id: str,
    language: Language,
    current: Doctor = Depends(get_approved_doctor),
) -> Response:
    """Spoken (MP3) version of the patient card, in its own language."""
    await _owned_session(session_id, current.id)

    card_doc = await db.patient_cards().find_one(
        {"session_id": session_id, "language": language.value}
    )
    if card_doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Card not generated yet"
        )
    card = PatientCard(**card_doc)

    audio = await asyncio.to_thread(tts_service.card_audio, card)
    if audio is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Audio is not available right now. Check the internet connection.",
        )
    return Response(content=audio, media_type="audio/mpeg")


@router.get("/{session_id}/card/pdf")
async def export_card_pdf(
    session_id: str,
    language: Language,
    current: Doctor = Depends(get_approved_doctor),
) -> Response:
    """Download the patient card as a PDF, in its own script."""
    session = await _owned_session(session_id, current.id)

    card_doc = await db.patient_cards().find_one(
        {"session_id": session_id, "language": language.value}
    )
    if card_doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Card not generated yet"
        )
    card = PatientCard(**card_doc)

    patient = await _owned_patient(session.patient_id, current.id)

    pdf_bytes = await pdf_service.build_card_pdf(card, patient.full_name)

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="card-{patient.short_id}-{language.value}.pdf"'
        },
    )