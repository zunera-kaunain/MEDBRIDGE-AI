"""Doctor credential onboarding.

IMPORTANT — these credentials are COLLECTED, not verified. There is no
public NMC Indian Medical Register API available to us, so accounts remain
at verification_status = PENDING permanently.

Never write UI copy or report text implying real verification has occurred.
"""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel

import database as db
from middleware.auth import get_current_doctor
from services.admin_review import request_admin_review
from models.doctor import AboutUpdate, Doctor, DoctorProfile, DoctorPublic

router = APIRouter(prefix="/api/doctor", tags=["doctor"])


@router.post("/profile", response_model=DoctorPublic)
async def complete_profile(
    payload: DoctorProfile,
    current: Doctor = Depends(get_current_doctor),
) -> DoctorPublic:
    """Save professional credentials and mark onboarding complete.

    registration_number becomes the Practitioner identifier in the FHIR
    bundle, which is why profile_complete gates consultation access.

    verification_status is deliberately NOT touched here — it stays PENDING.
    """
    updates = payload.model_dump()
    updates["profile_complete"] = True

    await db.doctors().update_one({"id": current.id}, {"$set": updates})

    doc = await db.doctors().find_one({"id": current.id})
    # Ask the admin to review while the account is still pending.
    if doc.get("verification_status", "pending") == "pending":
        await request_admin_review(doc)
        doc = await db.doctors().find_one({"id": current.id})
    return DoctorPublic(**Doctor(**doc).model_dump())


@router.patch("/about", response_model=DoctorPublic)
async def update_about(
    payload: AboutUpdate,
    current: Doctor = Depends(get_current_doctor),
) -> DoctorPublic:
    """Edit the doctor's bio and profile picture."""
    updates = {k: (v or None) for k, v in payload.model_dump().items() if k in payload.model_fields_set}
    if updates:
        await db.doctors().update_one({"id": current.id}, {"$set": updates})
    doc = await db.doctors().find_one({"id": current.id})
    return DoctorPublic(**Doctor(**doc).model_dump())


MANUAL_MINUTES_PER_CONSULT = 8  # assumed time to write a case sheet by hand


class DoctorStats(BaseModel):
    consults_total: int
    consults_this_week: int
    minutes_saved: int
    minutes_saved_this_week: int
    assumed_minutes_per_consult: int = MANUAL_MINUTES_PER_CONSULT


@router.get("/stats", response_model=DoctorStats)
async def doctor_stats(current: Doctor = Depends(get_current_doctor)) -> DoctorStats:
    """Confirmed consultations and an estimated documentation time saved."""
    week_ago = datetime.now(timezone.utc) - timedelta(days=7)
    total = 0
    week = 0
    async for r in db.reports().find(
        {"doctor_id": current.id, "confirmed": True}, {"confirmed_at": 1}
    ):
        total += 1
        c = r.get("confirmed_at")
        if c is not None:
            if c.tzinfo is None:
                c = c.replace(tzinfo=timezone.utc)
            if c >= week_ago:
                week += 1
    m = MANUAL_MINUTES_PER_CONSULT
    return DoctorStats(
        consults_total=total,
        consults_this_week=week,
        minutes_saved=total * m,
        minutes_saved_this_week=week * m,
    )


@router.get("/profile", response_model=DoctorPublic)
async def get_profile(
    current: Doctor = Depends(get_current_doctor),
) -> DoctorPublic:
    return DoctorPublic(**current.model_dump())
