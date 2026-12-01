"""Delete-your-own-account endpoints, for doctors and receptionists.

The caller must confirm with their password (accounts that only ever signed
in with Google have no password, so for them the signed-in session is the
confirmation). Deletion is permanent.

A doctor's deletion also removes everything that belongs to them: their
patients, consultations, reports, patient cards, referral letters and
reminders. A receptionist's deletion removes only the account; the patients
she registered belong to their doctors and stay.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

import database as db
from middleware.auth import get_current_doctor, get_current_receptionist
from models.doctor import Doctor
from models.receptionist import Receptionist
from utils.rate_limit import check_rate_limit
from utils.security import create_access_token, hash_password, verify_password

router = APIRouter(tags=["account"])


class DeleteAccountRequest(BaseModel):
    password: str | None = None


def _confirm_password(account_id: str, hashed: str | None, password: str | None) -> None:
    # Slows down someone guessing the password through this endpoint.
    check_rate_limit(f"delete-account:{account_id}", 5, 900)
    if hashed is None:
        return  # Google-only account: no password to check
    if not password or not verify_password(password, hashed):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect password",
        )


@router.delete("/auth/me", status_code=204)
async def delete_doctor_account(
    payload: DeleteAccountRequest,
    current: Doctor = Depends(get_current_doctor),
) -> None:
    _confirm_password(current.id, current.hashed_password, payload.password)

    sessions = await db.sessions().find({"doctor_id": current.id}).to_list(length=None)
    session_ids = [s["id"] for s in sessions]
    if session_ids:
        by_session = {"session_id": {"$in": session_ids}}
        await db.reports().delete_many(by_session)
        await db.patient_cards().delete_many(by_session)
        await db.referral_summaries().delete_many(by_session)
        await db.reminders().delete_many(by_session)
    await db.sessions().delete_many({"doctor_id": current.id})
    patient_ids = [
        p["id"] async for p in db.patients().find({"doctor_id": current.id}, {"id": 1})
    ]
    if patient_ids:
        await db.vitals().delete_many({"patient_id": {"$in": patient_ids}})
    await db.reminders().delete_many({"doctor_id": current.id})
    await db.patients().delete_many({"doctor_id": current.id})
    await db.password_resets().delete_many({"account_id": current.id, "role": "doctor"})
    await db.doctors().delete_one({"id": current.id})


@router.delete("/auth/receptionist/me", status_code=204)
async def delete_receptionist_account(
    payload: DeleteAccountRequest,
    current: Receptionist = Depends(get_current_receptionist),
) -> None:
    _confirm_password(current.id, current.hashed_password, payload.password)

    await db.password_resets().delete_many(
        {"account_id": current.id, "role": "receptionist"}
    )
    await db.receptionists().delete_one({"id": current.id})


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8)


def _change_password(account_id: str, hashed: str | None, payload: ChangePasswordRequest) -> str:
    check_rate_limit(f"change-password:{account_id}", 5, 900)
    if hashed is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This account signs in with Google and has no password to change",
        )
    if not verify_password(payload.current_password, hashed):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Current password is incorrect"
        )
    return hash_password(payload.new_password)


@router.post("/auth/change-password")
async def change_doctor_password(
    payload: ChangePasswordRequest,
    current: Doctor = Depends(get_current_doctor),
) -> dict:
    new_hash = _change_password(current.id, current.hashed_password, payload)
    # Every older token stops working; the caller gets a fresh one so this
    # browser stays signed in.
    await db.doctors().update_one(
        {"id": current.id},
        {"$set": {"hashed_password": new_hash}, "$inc": {"token_version": 1}},
    )
    return {"access_token": create_access_token(current.id, token_version=current.token_version + 1)}


@router.post("/auth/receptionist/change-password")
async def change_receptionist_password(
    payload: ChangePasswordRequest,
    current: Receptionist = Depends(get_current_receptionist),
) -> dict:
    new_hash = _change_password(current.id, current.hashed_password, payload)
    await db.receptionists().update_one(
        {"id": current.id},
        {"$set": {"hashed_password": new_hash}, "$inc": {"token_version": 1}},
    )
    return {
        "access_token": create_access_token(
            current.id, role="receptionist", token_version=current.token_version + 1
        )
    }


@router.post("/auth/logout-all", status_code=204)
async def doctor_logout_everywhere(current: Doctor = Depends(get_current_doctor)) -> None:
    """Server-side sign-out: every token issued so far stops working."""
    await db.doctors().update_one({"id": current.id}, {"$inc": {"token_version": 1}})


@router.post("/auth/receptionist/logout-all", status_code=204)
async def receptionist_logout_everywhere(
    current: Receptionist = Depends(get_current_receptionist),
) -> None:
    await db.receptionists().update_one({"id": current.id}, {"$inc": {"token_version": 1}})