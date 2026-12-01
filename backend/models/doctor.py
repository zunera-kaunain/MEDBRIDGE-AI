"""Doctor account and credential models.

Doctors are the only users of this system. Patients do not log in.
"""

from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator

from .common import AuthProvider, VerificationStatus, new_id, utcnow


class DoctorRegister(BaseModel):
    """Email/password signup. Google OAuth bypasses this."""

    email: EmailStr
    password: str = Field(min_length=8)
    full_name: str


class AboutUpdate(BaseModel):
    """Editable "about me": free-text bio + a small profile picture.

    The picture arrives as a data URL (the browser shrinks it to ~256px
    first), stored inline on the user's document — fine at this scale and
    avoids a file-storage dependency. Empty string clears it.
    """

    bio: str | None = Field(default=None, max_length=600)
    avatar: str | None = None

    @field_validator("avatar")
    @classmethod
    def _check_avatar(cls, v: str | None) -> str | None:
        if not v:
            return None
        if not v.startswith(("data:image/jpeg;base64,", "data:image/png;base64,", "data:image/webp;base64,")):
            raise ValueError("Profile picture must be a JPEG, PNG or WebP image")
        if len(v) > 150_000:
            raise ValueError("Profile picture is too large")
        return v


class DoctorLogin(BaseModel):
    email: EmailStr
    password: str


class DoctorProfile(BaseModel):
    """Credential onboarding, completed after first login.

    registration_number becomes the Practitioner identifier in the FHIR
    bundle, so it is required for ABDM-shaped export.
    """

    qualification: str          # MBBS, MD, MS, ...
    specialization: str         # General Medicine, Paediatrics, ...
    registration_number: str    # state medical council registration
    state_medical_council: str
    year_of_registration: int = Field(ge=1950, le=2100)
    clinic_name: str | None = None
    clinic_address: str | None = None


class Doctor(BaseModel):
    """Full stored document. Never returned to the client directly."""

    id: str = Field(default_factory=new_id)
    email: EmailStr
    hashed_password: str | None = None      # None for Google accounts
    auth_provider: AuthProvider
    full_name: str

    qualification: str | None = None
    specialization: str | None = None
    registration_number: str | None = None
    state_medical_council: str | None = None
    year_of_registration: int | None = None
    clinic_name: str | None = None
    clinic_address: str | None = None
    credential_document_url: str | None = None
    bio: str | None = None
    avatar: str | None = None

    # Accounts created before email verification existed have no stored
    # value, so they default to verified. New email sign-ups set False.
    email_verified: bool = True
    token_version: int = 0              # bump to invalidate every issued token

    verification_status: VerificationStatus = VerificationStatus.PENDING
    profile_complete: bool = False
    created_at: datetime = Field(default_factory=utcnow)


class DoctorPublic(BaseModel):
    """What the API returns. Never includes hashed_password."""

    id: str
    email: EmailStr
    full_name: str
    qualification: str | None
    specialization: str | None
    registration_number: str | None
    state_medical_council: str | None
    clinic_name: str | None
    verification_status: VerificationStatus
    profile_complete: bool
    created_at: datetime
    bio: str | None = None
    avatar: str | None = None


class DoctorForRouting(BaseModel):
    """What a receptionist sees to route a patient — name and specialty
    only. No email, no registration number, no verification status —
    she picks a doctor, she doesn't audit their credentials.
    """

    id: str
    full_name: str
    specialization: str | None
    qualification: str | None


class PendingVerification(BaseModel):
    """Returned by sign-up: the account exists but must confirm its email."""

    message: str
    email: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    doctor: DoctorPublic