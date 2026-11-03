"""Doctor approval, handled privately.

There is NO admin page or admin login on the website. When a doctor submits
their credentials, the admin gets a plain notification email (no link). The
decision is made from the command line on the admin's own computer with
`python admin_tool.py` (see that file), so there is nothing on the public
site to attack.

This is a human review, NOT an automatic check against an official register,
so the UI says "Approved by admin", never "verified by NMC".
"""

import asyncio
import logging

import database as db
from config import settings
from models.common import VerificationStatus
from services.email import send_email

logger = logging.getLogger(__name__)


async def request_admin_review(doctor: dict) -> None:
    """Mark the doctor pending and tell the admin. Never raises."""
    try:
        await db.doctors().update_one(
            {"id": doctor["id"]},
            {"$set": {"verification_status": VerificationStatus.PENDING.value}},
        )
        body = (
            "A doctor has submitted their credentials on MedBridge AI.\n\n"
            f"Name: {doctor.get('full_name')}\n"
            f"Email: {doctor.get('email')}\n"
            f"Registration no.: {doctor.get('registration_number')}\n"
            f"State medical council: {doctor.get('state_medical_council')}\n"
            f"Qualification: {doctor.get('qualification')}\n"
            f"Clinic: {doctor.get('clinic_name') or '-'}\n\n"
            "To review, on the admin computer run in the backend folder:\n"
            "  python admin_tool.py pending\n"
            f"  python admin_tool.py approve {doctor.get('email')}\n"
        )
        try:
            await asyncio.to_thread(
                send_email, settings.admin_email, "Doctor approval needed - MedBridge AI", body
            )
        except Exception:
            logger.exception("Could not email admin")
            print(f"[admin-review] Could not email admin. Pending doctor: {doctor.get('email')}")
    except Exception:
        logger.exception("request_admin_review failed")


async def set_decision(email: str, approve: bool) -> dict | None:
    """Approve or reject the doctor with this email. Returns the doctor, or
    None if there is no such account. Emails the doctor the outcome."""
    doc = await db.doctors().find_one({"email": email.strip().lower()})
    if doc is None:
        return None
    status = VerificationStatus.VERIFIED if approve else VerificationStatus.REJECTED
    await db.doctors().update_one({"id": doc["id"]}, {"$set": {"verification_status": status.value}})
    body = (
        f"Hello {doc.get('full_name', '')},\n\n"
        + (
            "Your MedBridge AI account has been approved by the administrator."
            if approve
            else "Your MedBridge AI credentials could not be approved. "
            "Please check your registration details and contact the administrator."
        )
        + "\n\nMedBridge AI"
    )
    try:
        await asyncio.to_thread(
            send_email,
            doc["email"],
            "Your MedBridge AI account was " + ("approved" if approve else "not approved"),
            body,
        )
    except Exception:
        logger.exception("Could not email doctor about decision")
    doc["verification_status"] = status.value
    return doc
