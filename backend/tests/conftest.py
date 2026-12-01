import os
os.environ.setdefault("JWT_SECRET", "test-secret-for-pytest-only-0123456789abcdef")

"""Shared test setup.

Tests never touch the real MongoDB Atlas database: every test gets a fresh
in-memory fake (mongomock) swapped in for the app's database handle. The
password-reset email is captured instead of sent, and the in-memory rate
limiter is reset so tests cannot affect each other.
"""

import httpx
import pytest
from mongomock_motor import AsyncMongoMockClient

import database
from utils import rate_limit


@pytest.fixture(autouse=True)
def fake_db(monkeypatch):
    client = AsyncMongoMockClient(tz_aware=True)
    monkeypatch.setattr(database, "_client", client)
    monkeypatch.setattr(database, "_db", client["medbridge_test"])
    rate_limit._hits.clear()
    yield
    rate_limit._hits.clear()


@pytest.fixture(autouse=True)
def default_settings(monkeypatch):
    """Tests use the app defaults, not whatever is in the real .env."""
    from config import settings

    monkeypatch.setattr(settings, "receptionist_invite_code", "")
    monkeypatch.setattr(settings, "require_doctor_approval", True)


@pytest.fixture(autouse=True)
def no_real_email(monkeypatch):
    """Verification and admin-review emails are captured, never sent."""
    from services import admin_review
    from services import verification

    box: list[tuple[str, str, str]] = []
    monkeypatch.setattr(verification, "send_email", lambda to, s, b: box.append((to, s, b)))
    monkeypatch.setattr(admin_review, "send_email", lambda to, s, b: box.append((to, s, b)))
    return box


@pytest.fixture
def sent_emails(monkeypatch):
    """Collects (to, subject, body) instead of sending real email."""
    outbox: list[tuple[str, str, str]] = []

    def fake_send(to, subject, body):
        outbox.append((to, subject, body))

    from routers import password_reset

    monkeypatch.setattr(password_reset, "send_email", fake_send)
    return outbox


@pytest.fixture
async def client():
    from main import app

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


PASSWORD = "CorrectHorse#1"

PROFILE = {
    "qualification": "MBBS",
    "specialization": "General Medicine",
    "registration_number": "KMC-TEST-1",
    "state_medical_council": "Karnataka Medical Council",
    "year_of_registration": 2015,
}


async def make_doctor(client, email="doc@example.com", complete_profile=True, approved=True):
    """Registers a doctor and returns (auth headers, doctor dict)."""
    r = await client.post(
        "/auth/register",
        json={"email": email, "password": PASSWORD, "full_name": "Dr Test"},
    )
    assert r.status_code == 201, r.text
    # New accounts must confirm their email; tests mark it done directly.
    await database.doctors().update_one({"email": email}, {"$set": {"email_verified": True}})
    login = await client.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert login.status_code == 200, login.text
    body = login.json()
    headers = {"Authorization": f"Bearer {body['access_token']}"}
    if complete_profile:
        p = await client.post("/api/doctor/profile", json=PROFILE, headers=headers)
        assert p.status_code == 200, p.text
    if approved:
        # The admin has approved this doctor (clinical routes need that).
        await database.doctors().update_one({"email": email}, {"$set": {"verification_status": "verified"}})
    rate_limit._hits.clear()  # setup logins must not count toward a test's limits
    return headers, body["doctor"]


async def make_receptionist(client, email="fd@example.com"):
    """Registers a receptionist, marks the email confirmed, returns auth headers."""
    r = await client.post(
        "/auth/receptionist/register",
        json={"full_name": "Front Desk", "email": email, "password": PASSWORD},
    )
    assert r.status_code == 201, r.text
    await database.receptionists().update_one({"email": email}, {"$set": {"email_verified": True}})
    login = await client.post(
        "/auth/receptionist/login", json={"email": email, "password": PASSWORD}
    )
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


async def make_patient(client, headers, name="Asha Patient"):
    r = await client.post(
        "/api/patients",
        json={
            "full_name": name,
            "age": 40,
            "gender": "female",
            "phone": "9999999999",
            "preferred_language": "en",
        },
        headers=headers,
    )
    assert r.status_code == 201, r.text
    return r.json()
