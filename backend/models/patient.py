"""Patient records.

Patients never log in. The doctor enters these details at the start of a
consultation, and the record belongs to that doctor's clinic.
"""

from datetime import datetime
import re

from pydantic import BaseModel, Field, field_validator

from .common import Gender, Language, new_id, utcnow


_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")


def _clean_phone(v):
    """Allow digits with the usual + - ( ) and spaces; 7 to 15 digits."""
    if v is None:
        return v
    v = v.strip()
    if not v:
        return None
    if not re.fullmatch(r"\+?[\d\s\-()]+", v) or not 7 <= len(re.sub(r"\D", "", v)) <= 15:
        raise ValueError("Enter a valid phone number")
    return v


def _clean_abha(v):
    """An ABHA number is 14 digits, often written 12-3456-7890-1234."""
    if v is None:
        return v
    v = v.strip()
    if not v:
        return None
    if len(re.sub(r"[\s\-]", "", v)) != 14 or not re.sub(r"[\s\-]", "", v).isdigit():
        raise ValueError("ABHA number must be 14 digits")
    return v

def _clean_email(v):
    """Trim and check the shape of an address. Reports and cards are emailed to
    this address automatically, so an obviously broken one is rejected up
    front instead of failing silently later. (A well-formed but wrong address
    can still not be caught here.)"""
    if v is None:
        return v
    v = v.strip().lower()
    if not v:
        return None
    if len(v) > 254 or not _EMAIL_RE.match(v):
        raise ValueError("Enter a valid email address")
    return v


def _clean_allergies(v):
    """Trim, drop blanks and repeats, keep it short."""
    if v is None:
        return v
    seen, out = set(), []
    for item in v:
        t = str(item).strip()[:60]
        if t and t.lower() not in seen:
            seen.add(t.lower())
            out.append(t)
    return out[:20]


class PatientCreate(BaseModel):
    full_name: str
    age: int = Field(ge=0, le=130)
    gender: Gender
    phone: str | None = None
    email: str | None = None

    @field_validator("email")
    @classmethod
    def _email_ok(cls, v):
        return _clean_email(v)

    @field_validator("phone")
    @classmethod
    def _phone_ok(cls, v):
        return _clean_phone(v)

    @field_validator("abha_id")
    @classmethod
    def _abha_ok(cls, v):
        return _clean_abha(v)
    abha_id: str | None = None          # optional, never validated by us
    preferred_language: Language = Language.ENGLISH
    allergies: list[str] = Field(default_factory=list)

    @field_validator("allergies")
    @classmethod
    def check_allergies(cls, v):
        return _clean_allergies(v)


class ReceptionistPatientCreate(BaseModel):
    """What a receptionist submits at intake.

    Separate from PatientCreate (the doctor's own version) because a
    receptionist additionally supplies chief_complaint (used only to
    suggest/confirm a doctor — it is not a clinical finding, so it is
    stored as intake_chief_complaint, never as Report.chief_complaint,
    which is the AI-extracted, doctor-confirmed clinical one) and
    doctor_id (her routing decision, not implied by who's logged in).
    """

    full_name: str
    age: int = Field(ge=0, le=130)
    gender: Gender
    phone: str = Field(min_length=1)       # mandatory at receptionist intake
    email: str = Field(min_length=1)       # mandatory at receptionist intake

    @field_validator("email")
    @classmethod
    def _email_ok(cls, v):
        return _clean_email(v)

    @field_validator("phone")
    @classmethod
    def _phone_ok(cls, v):
        return _clean_phone(v)

    @field_validator("abha_id")
    @classmethod
    def _abha_ok(cls, v):
        return _clean_abha(v)
    abha_id: str | None = None
    preferred_language: Language = Language.ENGLISH
    chief_complaint: str | None = None     # optional — not every intake states one
    doctor_id: str
    allergies: list[str] = Field(default_factory=list)

    @field_validator("allergies")
    @classmethod
    def check_allergies(cls, v):
        return _clean_allergies(v)


class PatientUpdate(BaseModel):
    """All fields optional — only what's being changed needs to be sent."""
    full_name: str | None = None
    age: int | None = Field(default=None, ge=0, le=130)
    gender: Gender | None = None
    phone: str | None = None
    email: str | None = None

    @field_validator("email")
    @classmethod
    def _email_ok(cls, v):
        return _clean_email(v)

    @field_validator("phone")
    @classmethod
    def _phone_ok(cls, v):
        return _clean_phone(v)

    @field_validator("abha_id")
    @classmethod
    def _abha_ok(cls, v):
        return _clean_abha(v)
    abha_id: str | None = None
    preferred_language: Language | None = None
    allergies: list[str] | None = None

    @field_validator("allergies")
    @classmethod
    def check_allergies(cls, v):
        return _clean_allergies(v)


class Patient(BaseModel):
    id: str = Field(default_factory=new_id)
    doctor_id: str                      # owning clinic
    short_id: str                       # e.g. "A01" — quick lookup, spoken aloud easily
    full_name: str
    age: int
    gender: Gender
    phone: str | None = None
    email: str | None = None
    abha_id: str | None = None
    preferred_language: Language = Language.ENGLISH
    allergies: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utcnow)

    # Only set when a receptionist registered this patient. Never the
    # clinical chief complaint (that's Report.chief_complaint, AI-extracted
    # and doctor-confirmed) — this is just what she typed to route them,
    # kept for the doctor's reference at the start of the consultation.
    intake_chief_complaint: str | None = None
    registered_by_receptionist_id: str | None = None


class ReceptionistPatientSummary(BaseModel):
    """Row shape for the receptionist's patient list — across every
    doctor, unlike PatientSummary (one doctor's own list). Shows that a
    consultation happened and its bare status, and whether a follow-up is
    due — never transcript/diagnosis/medication content. See DECISIONS.md
    on the receptionist privacy boundary.
    """

    id: str
    short_id: str
    full_name: str
    age: int
    gender: Gender
    doctor_id: str
    doctor_name: str | None = None
    doctor_specialization: str | None = None
    intake_chief_complaint: str | None = None
    latest_session_status: str | None = None   # SessionStatus value, or None
    next_followup_at: datetime | None = None    # soonest unsent reminder
    registered_at: datetime | None = None       # auto-stamped when the patient was registered


class ReceptionistPatientReassign(BaseModel):
    doctor_id: str


class PatientSummary(BaseModel):
    """Row shape for search results and the patient list."""

    id: str
    short_id: str
    full_name: str
    age: int
    gender: Gender
    preferred_language: Language
    last_visit: datetime | None = None
    visit_count: int = 0