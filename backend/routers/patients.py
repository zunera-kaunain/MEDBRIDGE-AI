"""Patient records.

Every patient belongs to exactly one doctor. doctor_id is always taken from
the JWT, never from the request — otherwise any doctor could read another
clinic's records by guessing an id.
"""

import re
import string
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel

import database as db
from middleware.auth import get_approved_doctor
from models.doctor import Doctor
from models.patient import Patient, PatientCreate, PatientSummary, PatientUpdate
from models.report import Report
from models.session import Session

from services.short_id import next_short_id

router = APIRouter(prefix="/api/patients", tags=["patients"])


def _next_short_id(existing_count: int) -> str:
    """A01, A02, ... A99, B01, ... — short enough to say out loud."""
    letter_index, number = divmod(existing_count, 99)
    letter = string.ascii_uppercase[letter_index]
    return f"{letter}{number + 1:02d}"


@router.post("", response_model=Patient, status_code=201)
async def create_patient(
    payload: PatientCreate,
    current: Doctor = Depends(get_approved_doctor),
) -> Patient:
    short_id = await next_short_id(current.id)

    patient = Patient(doctor_id=current.id, short_id=short_id, **payload.model_dump())
    await db.patients().insert_one(patient.model_dump())
    return patient


@router.get("", response_model=list[PatientSummary])
async def list_patients(
    q: str | None = Query(None, description="Search name, phone, or short ID"),
    limit: int = Query(50, le=200),
    current: Doctor = Depends(get_approved_doctor),
) -> list[PatientSummary]:
    """List or search this doctor's patients, most recently seen first.

    Search and listing are the same endpoint — an empty q just means no
    filter. A separate /search route would collide with /{patient_id}
    unless declared first, which is a footgun worth avoiding entirely.
    """
    match: dict = {"doctor_id": current.id}

    if q:
        safe = re.escape(q.strip())
        match["$or"] = [
            {"full_name": {"$regex": safe, "$options": "i"}},
            {"phone": {"$regex": safe, "$options": "i"}},
            {"short_id": {"$regex": safe, "$options": "i"}},
        ]

    pipeline = [
        {"$match": match},
        {
            "$lookup": {
                "from": "sessions",
                "localField": "id",
                "foreignField": "patient_id",
                "as": "visits",
            }
        },
        {
            "$addFields": {
                "visit_count": {"$size": "$visits"},
                "last_visit": {"$max": "$visits.encounter_start"},
            }
        },
        {"$sort": {"last_visit": -1, "created_at": -1}},
        {"$limit": limit},
    ]

    rows = await db.patients().aggregate(pipeline).to_list(length=limit)
    return [PatientSummary(**row) for row in rows]


def _aware(dt: datetime) -> datetime:
    """Mongo can hand back naive datetimes (UTC). Make them comparable."""
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


class QueueEntry(BaseModel):
    id: str
    short_id: str
    full_name: str
    age: int
    gender: str
    intake_chief_complaint: str | None = None
    allergies: list[str] = []
    registered_at: datetime
    waiting_minutes: int


@router.get("/queue", response_model=list[QueueEntry])
async def waiting_queue(
    current: Doctor = Depends(get_approved_doctor),
) -> list[QueueEntry]:
    """Patients the front desk registered for this doctor in the last 24
    hours who have not started a consultation yet, longest-waiting first.

    Declared before /{patient_id} so "queue" is not read as a patient id.
    """
    now = datetime.now(timezone.utc)
    rows = (
        await db.patients()
        .find(
            {
                "doctor_id": current.id,
                "registered_by_receptionist_id": {"$ne": None},
                "created_at": {"$gte": now - timedelta(hours=24)},
            }
        )
        .sort("created_at", 1)
        .to_list(length=100)
    )
    if not rows:
        return []

    ids = [r["id"] for r in rows]
    seen = {
        s["patient_id"]
        async for s in db.sessions().find({"patient_id": {"$in": ids}}, {"patient_id": 1})
    }

    out: list[QueueEntry] = []
    for r in rows:
        if r["id"] in seen:
            continue
        registered = _aware(r["created_at"])
        out.append(
            QueueEntry(
                id=r["id"],
                short_id=r["short_id"],
                full_name=r["full_name"],
                age=r["age"],
                gender=str(getattr(r["gender"], "value", r["gender"])),
                intake_chief_complaint=r.get("intake_chief_complaint"),
                allergies=r.get("allergies") or [],
                registered_at=registered,
                waiting_minutes=max(0, int((now - registered).total_seconds() // 60)),
            )
        )
    return out


class VisitSummary(BaseModel):
    session_id: str
    visit_date: datetime
    chief_complaint: str | None = None
    symptoms: list[str] = []
    diagnosis: list[str] = []
    medications: list[str] = []
    followup: str | None = None


class PatientBrief(BaseModel):
    allergies: list[str] = []
    intake_complaint: str | None = None
    visit_count: int = 0
    last_visit: VisitSummary | None = None
    recent_diagnoses: list[str] = []
    next_followup: datetime | None = None


class PatientOverview(BaseModel):
    brief: PatientBrief
    timeline: list[VisitSummary]


def _med_line(m) -> str:
    parts = [m.name.text]
    for extra in (m.dosage, m.frequency, m.duration, m.instructions):
        if extra and extra.text:
            parts.append(extra.text)
    return ", ".join(parts)


@router.get("/{patient_id}/overview", response_model=PatientOverview)
async def patient_overview(
    patient_id: str,
    current: Doctor = Depends(get_approved_doctor),
) -> PatientOverview:
    """Pre-consultation brief + visit timeline, built only from CONFIRMED
    case sheets (the same rule as the patient chat and the patient card):
    unreviewed AI output never feeds a summary the doctor relies on."""
    patient = await _owned_patient(patient_id, current.id)

    sessions = (
        await db.sessions()
        .find({"patient_id": patient_id, "doctor_id": current.id})
        .sort("encounter_start", -1)
        .to_list(length=100)
    )

    timeline: list[VisitSummary] = []
    for s in sessions:
        doc = await db.reports().find_one({"session_id": s["id"]})
        if not doc or not doc.get("confirmed"):
            continue
        r = Report(**doc)
        follow = " · ".join(
            f.text for f in (r.followup.duration, r.followup.instructions) if f and f.text
        )
        timeline.append(
            VisitSummary(
                session_id=s["id"],
                visit_date=_aware(s["encounter_start"]),
                chief_complaint=r.chief_complaint.text if r.chief_complaint else None,
                symptoms=[x.text for x in r.symptoms],
                diagnosis=[x.text for x in r.diagnosis],
                medications=[_med_line(m) for m in r.medications],
                followup=follow or None,
            )
        )

    recent: list[str] = []
    for v in timeline[:3]:
        for d in v.diagnosis:
            if d.lower() not in (x.lower() for x in recent):
                recent.append(d)

    reminder = (
        await db.reminders()
        .find({"patient_id": patient_id, "sent": False})
        .sort("send_at", 1)
        .to_list(length=1)
    )

    brief = PatientBrief(
        allergies=patient.allergies,
        intake_complaint=patient.intake_chief_complaint,
        visit_count=len(timeline),
        last_visit=timeline[0] if timeline else None,
        recent_diagnoses=recent,
        next_followup=_aware(reminder[0]["send_at"]) if reminder else None,
    )
    return PatientOverview(brief=brief, timeline=timeline)


async def _owned_patient(patient_id: str, doctor_id: str) -> Patient:
    """Fetch a patient, scoped to the owning doctor.

    Returns 404 rather than 403 when the patient belongs to someone else —
    confirming that an id exists but is off-limits leaks information.
    """
    doc = await db.patients().find_one({"id": patient_id, "doctor_id": doctor_id})
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found"
        )
    return Patient(**doc)


@router.get("/{patient_id}", response_model=Patient)
async def get_patient(
    patient_id: str,
    current: Doctor = Depends(get_approved_doctor),
) -> Patient:
    return await _owned_patient(patient_id, current.id)


@router.patch("/{patient_id}", response_model=Patient)
async def update_patient(
    patient_id: str,
    payload: PatientUpdate,
    current: Doctor = Depends(get_approved_doctor),
) -> Patient:
    await _owned_patient(patient_id, current.id)  # ownership check

    sent = payload.model_dump(exclude_unset=True)
    updates = {k: v for k, v in sent.items() if v is not None}
    # Optional contact fields can be cleared by sending an empty value.
    for key in ("phone", "email", "abha_id"):
        if key in sent and not sent[key]:
            updates[key] = None
    if updates:
        await db.patients().update_one(
            {"id": patient_id, "doctor_id": current.id},
            {"$set": updates},
        )

    return await _owned_patient(patient_id, current.id)


@router.delete("/{patient_id}", status_code=204)
async def delete_patient(
    patient_id: str,
    current: Doctor = Depends(get_approved_doctor),
) -> None:
    """Permanently delete a patient and every session, report, and patient
    card belonging to them. Irreversible — no undo, no soft-delete.
    """
    await _owned_patient(patient_id, current.id)  # ownership check

    session_docs = (
        await db.sessions().find({"patient_id": patient_id}).to_list(length=1000)
    )
    session_ids = [s["id"] for s in session_docs]

    if session_ids:
        await db.reports().delete_many({"session_id": {"$in": session_ids}})
        await db.patient_cards().delete_many({"session_id": {"$in": session_ids}})
        await db.sessions().delete_many({"patient_id": patient_id})
    await db.vitals().delete_many({"patient_id": patient_id})
    await db.reminders().delete_many({"patient_id": patient_id})
    await db.referral_summaries().delete_many({"session_id": {"$in": session_ids}})

    await db.patients().delete_one({"id": patient_id, "doctor_id": current.id})


@router.get("/{patient_id}/history", response_model=list[Session])
async def patient_history(
    patient_id: str,
    current: Doctor = Depends(get_approved_doctor),
) -> list[Session]:
    """Consultation history, newest first."""
    await _owned_patient(patient_id, current.id)  # ownership check

    rows = (
        await db.sessions()
        .find({"patient_id": patient_id})
        .sort("encounter_start", -1)
        .to_list(length=200)
    )
    return [Session(**row) for row in rows]