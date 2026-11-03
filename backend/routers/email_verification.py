"""Confirm an email address from the emailed link, and resend the link."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr

import database as db
from routers.password_reset import MessageResponse, Role
from services.verification import hash_token, issue_verification
from utils.rate_limit import check_rate_limit, rate_limit

router = APIRouter(prefix="/auth", tags=["email-verification"])


class VerifyEmailRequest(BaseModel):
    token: str
    role: Role = "doctor"


class ResendVerificationRequest(BaseModel):
    email: EmailStr
    role: Role = "doctor"


def _accounts(role: str):
    return db.receptionists() if role == "receptionist" else db.doctors()


@router.post(
    "/verify-email",
    response_model=MessageResponse,
    dependencies=[Depends(rate_limit("verify-email", 20, 900))],
)
async def verify_email(payload: VerifyEmailRequest) -> MessageResponse:
    invalid = HTTPException(
        status_code=400,
        detail="This verification link is invalid or has expired. Request a new one.",
    )
    account = await _accounts(payload.role).find_one(
        {"verify_token_hash": hash_token(payload.token)}
    )
    if account is None:
        raise invalid

    expires = account.get("verify_expires_at")
    if expires is None:
        raise invalid
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires < datetime.now(timezone.utc):
        raise invalid

    # The token is left in place until it expires, so opening the link twice
    # (double click, page refresh) is harmless rather than an error.
    await _accounts(payload.role).update_one(
        {"id": account["id"]}, {"$set": {"email_verified": True}}
    )
    return MessageResponse(message="Email confirmed. You can sign in now.")


@router.post(
    "/resend-verification",
    response_model=MessageResponse,
    dependencies=[Depends(rate_limit("resend-verification", 10, 900))],
)
async def resend_verification(payload: ResendVerificationRequest) -> MessageResponse:
    check_rate_limit(f"verify:email:{payload.email.lower()}", 3, 900)
    # Same reply whether or not the account exists, so this can't be used to
    # find out which emails are registered.
    generic = MessageResponse(
        message="If that account is waiting for confirmation, a new link has been sent."
    )
    collection = _accounts(payload.role)
    account = await collection.find_one({"email": payload.email.lower()})
    if (
        account is None
        or account.get("hashed_password") is None
        or account.get("email_verified", True)
    ):
        return generic

    await issue_verification(collection, account, payload.role)
    return generic
