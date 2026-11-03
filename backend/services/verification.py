"""Email verification for new doctor and receptionist accounts.

A random token is emailed as a link; only its SHA-256 hash is stored on the
account (same idea as password-reset tokens), so a database leak does not
hand out working links.
"""

import asyncio
import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone

from config import settings
from services.email import send_email

logger = logging.getLogger(__name__)

VERIFY_TOKEN_HOURS = 24


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


async def issue_verification(collection, account: dict, role: str) -> None:
    """Create a fresh token for `account` and email the confirmation link.

    Never raises: a failed email must not break registration — the person
    can ask for another link from the "check your email" page.
    """
    token = secrets.token_urlsafe(32)
    await collection.update_one(
        {"id": account["id"]},
        {
            "$set": {
                "verify_token_hash": hash_token(token),
                "verify_expires_at": datetime.now(timezone.utc)
                + timedelta(hours=VERIFY_TOKEN_HOURS),
            }
        },
    )

    link = f"{settings.frontend_url.rstrip('/')}/verify-email?token={token}&role={role}"
    body = (
        f"Hello {account.get('full_name', '')},\n\n"
        "Welcome to MedBridge AI. Please confirm your email address by opening "
        f"this link (valid for {VERIFY_TOKEN_HOURS} hours):\n\n"
        f"{link}\n\n"
        "If you did not create this account, you can ignore this email.\n\n"
        "MedBridge AI"
    )
    try:
        await asyncio.to_thread(
            send_email, account["email"], "Confirm your MedBridge AI email", body
        )
    except Exception:
        logger.exception("Could not send verification email")
        # Development convenience: without working SMTP the flow can still
        # be tested from the server console.
        print(f"[email-verification] Could not send email. Verification link: {link}")
