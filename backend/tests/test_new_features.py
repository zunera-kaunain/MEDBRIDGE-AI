"""Email verification, admin approval, vitals, health check and prescription
access rules. Run from the backend folder with:  python -m pytest
"""

import re

from tests.conftest import PASSWORD, PROFILE, make_doctor, make_patient


def _token(box, to=None):
    for t, _s, body in reversed(box):
        if to is None or t == to:
            m = re.search(r"token=([\w\-]+)", body)
            if m:
                return m.group(1)
    raise AssertionError("no email with a token was sent")


# ------------------------------------------------------ email verification

async def test_unverified_account_cannot_sign_in_until_link_is_used(client, no_real_email):
    r = await client.post(
        "/auth/register",
        json={"email": "new@example.com", "password": PASSWORD, "full_name": "Dr New"},
    )
    assert r.status_code == 201
    assert "access_token" not in r.json()

    login = await client.post("/auth/login", json={"email": "new@example.com", "password": PASSWORD})
    assert login.status_code == 403
    assert login.json()["detail"].startswith("Please verify")

    token = _token(no_real_email, "new@example.com")
    ok = await client.post("/auth/verify-email", json={"token": token, "role": "doctor"})
    assert ok.status_code == 200
    login = await client.post("/auth/login", json={"email": "new@example.com", "password": PASSWORD})
    assert login.status_code == 200


async def test_bad_verification_token_is_rejected(client):
    r = await client.post("/auth/verify-email", json={"token": "nope" * 8, "role": "doctor"})
    assert r.status_code >= 400


# ---------------------------------------------------------- admin approval

async def test_admin_is_told_and_decides_privately(client, no_real_email):
    from services import admin_review

    headers, _ = await make_doctor(client, approved=False)  # submits the profile -> admin email
    notice = [m for m in no_real_email if m[0] == "medbridgeai@gmail.com"]
    assert notice and "admin_tool.py approve" in notice[0][2]
    assert "http" not in notice[0][2]  # no link to click

    me = await client.get("/auth/me", headers=headers)
    assert me.json()["verification_status"] == "pending"

    d = await admin_review.set_decision("doc@example.com", approve=True)
    assert d["verification_status"] == "verified"
    me = await client.get("/auth/me", headers=headers)
    assert me.json()["verification_status"] == "verified"
    assert await admin_review.set_decision("nobody@example.com", approve=True) is None


async def test_the_website_has_no_admin_endpoints(client):
    from main import app

    assert not [p for p in app.openapi()["paths"] if "admin" in p]


# ------------------------------------------------------------------ vitals

async def test_vitals_add_list_delete_and_validation(client):
    headers, _ = await make_doctor(client)
    patient = await make_patient(client, headers)
    url = f"/api/patients/{patient['id']}/vitals"

    bad = await client.post(url, json={"systolic": 80, "diastolic": 120}, headers=headers)
    assert bad.status_code == 422
    empty = await client.post(url, json={}, headers=headers)
    assert empty.status_code == 422

    ok = await client.post(
        url, json={"systolic": 130, "diastolic": 85, "pulse": 78, "sugar_mgdl": 110}, headers=headers
    )
    assert ok.status_code == 201
    rows = (await client.get(url, headers=headers)).json()
    assert len(rows) == 1 and rows[0]["systolic"] == 130

    gone = await client.delete(f"{url}/{rows[0]['id']}", headers=headers)
    assert gone.status_code == 204
    assert (await client.get(url, headers=headers)).json() == []


async def test_another_doctor_cannot_see_vitals(client):
    h1, _ = await make_doctor(client, email="a@example.com")
    patient = await make_patient(client, h1)
    h2, _ = await make_doctor(client, email="b@example.com")
    r = await client.get(f"/api/patients/{patient['id']}/vitals", headers=h2)
    assert r.status_code == 404


# ------------------------------------------------------- health, stats, rx

async def test_health_reports_database_status(client):
    r = await client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] in ("ok", "degraded")
    assert "database" in r.json()


async def test_stats_start_at_zero(client):
    headers, _ = await make_doctor(client)
    r = await client.get("/api/doctor/stats", headers=headers)
    assert r.status_code == 200
    assert r.json()["consults_total"] == 0


async def test_prescription_needs_login_and_a_confirmed_report(client):
    assert (await client.get("/api/sessions/x/prescription.pdf")).status_code == 401
    headers, _ = await make_doctor(client)
    r = await client.get("/api/sessions/does-not-exist/prescription.pdf", headers=headers)
    assert r.status_code == 404
