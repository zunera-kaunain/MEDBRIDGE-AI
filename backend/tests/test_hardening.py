"""Tests for the access and consent hardening."""

from config import settings
from tests.conftest import PASSWORD, make_doctor, make_patient


async def test_pending_doctor_is_blocked_from_clinical_routes(client):
    headers, _ = await make_doctor(client, approved=False)
    assert (await client.get("/api/patients", headers=headers)).status_code == 403
    # ...but can still see their own account and its status.
    me = await client.get("/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["verification_status"] == "pending"


async def test_approved_doctor_can_use_clinical_routes(client):
    headers, _ = await make_doctor(client, approved=True)
    assert (await client.get("/api/patients", headers=headers)).status_code == 200


async def test_approval_check_can_be_switched_off_for_a_demo(client, monkeypatch):
    monkeypatch.setattr(settings, "require_doctor_approval", False)
    headers, _ = await make_doctor(client, approved=False)
    assert (await client.get("/api/patients", headers=headers)).status_code == 200


async def test_report_cannot_be_generated_without_consent(client):
    headers, _ = await make_doctor(client)
    patient = await make_patient(client, headers)
    s = await client.post(
        "/api/sessions",
        json={"patient_id": patient["id"], "language_pair": "en"},
        headers=headers,
    )
    assert s.status_code == 201, s.text
    r = await client.post(f"/api/sessions/{s.json()['id']}/report", headers=headers)
    assert r.status_code == 403
    assert "consent" in r.json()["detail"].lower()


async def test_receptionist_signup_needs_the_clinic_invite_code(client, monkeypatch, no_real_email):
    monkeypatch.setattr(settings, "receptionist_invite_code", "clinic-code-1")
    body = {"full_name": "Front Desk", "email": "fd2@example.com", "password": PASSWORD}
    url = "/auth/receptionist/register"
    assert (await client.post(url, json=body)).status_code == 403
    assert (await client.post(url, json={**body, "invite_code": "wrong"})).status_code == 403
    assert (await client.post(url, json={**body, "invite_code": "clinic-code-1"})).status_code == 201

async def test_patient_email_must_look_like_an_email(client):
    headers, _ = await make_doctor(client)
    base = {"full_name": "Asha", "age": 40, "gender": "female", "preferred_language": "en"}
    bad = await client.post("/api/patients", json={**base, "email": "asha@gmailcom"}, headers=headers)
    assert bad.status_code == 422
    ok = await client.post("/api/patients", json={**base, "email": " Asha@Example.com "}, headers=headers)
    assert ok.status_code == 201, ok.text
    assert ok.json()["email"] == "asha@example.com"
    no_email = await client.post("/api/patients", json=base, headers=headers)
    assert no_email.status_code == 201

async def _session_with_report(client, headers, patient, meds=(), confirmed=False):
    import database as db
    from models.report import Report

    s = await client.post(
        "/api/sessions",
        json={"patient_id": patient["id"], "language_pair": "en"},
        headers=headers,
    )
    sid = s.json()["id"]
    me = (await client.get("/auth/me", headers=headers)).json()
    from models.report import ExtractedField, Medication

    report = Report(
        session_id=sid,
        doctor_id=me["id"],
        patient_id=patient["id"],
        chief_complaint=ExtractedField(text="BP <90 & dizzy", confidence=0.9),
        medications=[Medication(name=ExtractedField(text=m, confidence=0.9)) for m in meds],
        confirmed=confirmed,
    )
    await db.reports().insert_one(report.model_dump())
    return sid


async def test_confirmed_report_rejects_icd_and_interaction_changes(client):
    headers, _ = await make_doctor(client)
    patient = await make_patient(client, headers)
    sid = await _session_with_report(client, headers, patient, confirmed=True)
    for path in ("icd-codes", "interactions"):
        r = await client.post(f"/api/sessions/{sid}/report/{path}", headers=headers)
        assert r.status_code == 400, (path, r.text)


async def test_confirm_needs_acknowledgement_when_interaction_found(client):
    headers, _ = await make_doctor(client)
    patient = await make_patient(client, headers)
    sid = await _session_with_report(client, headers, patient, meds=("warfarin", "aspirin"))
    url = f"/api/sessions/{sid}/report/confirm"
    first = await client.post(url, headers=headers)
    assert first.status_code == 409
    second = await client.post(url, json={"acknowledge_warnings": True}, headers=headers)
    assert second.status_code == 200, second.text
    assert second.json()["confirmed"] is True
    assert second.json()["interaction_warnings"]


async def test_pdf_survives_angle_brackets_and_ampersands(client):
    from models.doctor import Doctor
    from models.patient import Patient
    from models.report import ExtractedField, Report
    import database as db
    from services.pdf import build_report_pdf

    headers, _ = await make_doctor(client)
    patient = await make_patient(client, headers)
    me = (await client.get("/auth/me", headers=headers)).json()
    report = Report(
        session_id="s", doctor_id=me["id"], patient_id=patient["id"],
        chief_complaint=ExtractedField(text="BP <90 & pain <b>", confidence=0.9),
        notes="x < y & z",
    )
    data = build_report_pdf(report, Patient(**patient), Doctor(**await db.doctors().find_one({"id": me["id"]})))
    assert data.startswith(b"%PDF")

def test_followup_parser_handles_ranges_and_frequencies():
    from services.followup import parse_followup_days as p

    assert p("come back in 3 days") == 3
    assert p("review in 2 weeks") == 14
    assert p("3-4 days") == 3
    assert p("1 to 2 weeks") == 7
    assert p("twice a day") is None
    assert p("take it daily") is None
    assert p("three times a day for 5 days") is None  # a dosing line, not a follow-up


def test_short_ids_encode_and_decode_round_trip():
    from services.short_id import _decode, _encode

    assert _encode(0) == "A01" and _encode(98) == "A99" and _encode(99) == "B01"
    assert _encode(2573) == "Z99" and _encode(2574) == "AA01"
    for i in (0, 1, 98, 99, 500, 2573, 2574, 5000):
        assert _decode(_encode(i)) == i


async def test_short_id_is_not_reused_after_a_delete(client):
    headers, _ = await make_doctor(client)
    a = await make_patient(client, headers, "One")
    b = await make_patient(client, headers, "Two")
    assert (a["short_id"], b["short_id"]) == ("A01", "A02")
    assert (await client.delete(f"/api/patients/{a['id']}", headers=headers)).status_code == 204
    c = await make_patient(client, headers, "Three")
    assert c["short_id"] == "A03"


async def test_patient_phone_and_email_can_be_cleared(client):
    headers, _ = await make_doctor(client)
    p = await make_patient(client, headers)
    await client.patch(f"/api/patients/{p['id']}", json={"phone": "9876543210", "email": "a@b.com"}, headers=headers)
    r = await client.patch(f"/api/patients/{p['id']}", json={"phone": "", "email": ""}, headers=headers)
    assert r.status_code == 200, r.text
    assert r.json()["phone"] is None and r.json()["email"] is None

def test_allergy_matching_is_whole_word_and_flags_cross_reactivity():
    from services.allergy_check import check_allergies

    assert check_allergies(["pan"], ["Pantoprazole 40mg"]) == []
    hit = check_allergies(["penicillin"], ["Cefixime 200mg"])
    assert hit and "cross-react" in hit[0].message
    assert check_allergies(["penicillin"], ["Amoxicillin 500mg"])


def test_interaction_check_understands_tablet_names_and_strengths():
    from services.drug_interactions import check_interactions

    found = check_interactions(["Tab Warfarin 5mg", "Aspirin 75 mg tablet"])
    assert len(found) == 1


async def test_change_password_needs_the_current_password(client):
    headers, _ = await make_doctor(client)
    url = "/auth/change-password"
    bad = await client.post(url, json={"current_password": "nope", "new_password": "NewPass#12345"}, headers=headers)
    assert bad.status_code == 401
    ok = await client.post(url, json={"current_password": PASSWORD, "new_password": "NewPass#12345"}, headers=headers)
    assert ok.status_code == 200, ok.text
    # The old token stops working once the password changes; the new one works.
    assert (await client.get("/auth/me", headers=headers)).status_code == 401
    fresh = {"Authorization": "Bearer " + ok.json()["access_token"]}
    assert (await client.get("/auth/me", headers=fresh)).status_code == 200


async def test_phone_and_abha_are_checked(client):
    headers, _ = await make_doctor(client)
    base = {"full_name": "Ravi", "age": 30, "gender": "male", "preferred_language": "en"}
    assert (await client.post("/api/patients", json={**base, "phone": "abc"}, headers=headers)).status_code == 422
    assert (await client.post("/api/patients", json={**base, "abha_id": "123"}, headers=headers)).status_code == 422
    ok = await client.post(
        "/api/patients",
        json={**base, "phone": "+91 98765 43210", "abha_id": "12-3456-7890-1234"},
        headers=headers,
    )
    assert ok.status_code == 201, ok.text


async def test_deleting_a_session_removes_its_reminders_and_referral(client):
    import database as db

    headers, _ = await make_doctor(client)
    patient = await make_patient(client, headers)
    s = await client.post(
        "/api/sessions", json={"patient_id": patient["id"], "language_pair": "en"}, headers=headers
    )
    sid = s.json()["id"]
    await db.reminders().insert_one({"id": "r1", "session_id": sid, "sent": False})
    await db.referral_summaries().insert_one({"id": "f1", "session_id": sid})
    assert (await client.delete(f"/api/sessions/{sid}", headers=headers)).status_code == 204
    assert await db.reminders().count_documents({"session_id": sid}) == 0
    assert await db.referral_summaries().count_documents({"session_id": sid}) == 0

async def test_logout_everywhere_revokes_existing_tokens(client):
    headers, _ = await make_doctor(client)
    assert (await client.get("/auth/me", headers=headers)).status_code == 200
    assert (await client.post("/auth/logout-all", headers=headers)).status_code == 204
    assert (await client.get("/auth/me", headers=headers)).status_code == 401


async def test_google_signin_removes_a_squatters_password(client, no_real_email):
    import database as db
    from routers.google_auth import _claim_unverified

    body = {"full_name": "Squatter", "email": "victim@example.com", "password": PASSWORD}
    assert (await client.post("/auth/register", json=body)).status_code == 201
    doc = await db.doctors().find_one({"email": "victim@example.com"})
    assert doc["email_verified"] is False and doc["hashed_password"]

    claimed = await _claim_unverified(db.doctors(), doc)
    assert claimed["hashed_password"] is None
    assert claimed["email_verified"] is True
    assert claimed["token_version"] == 1
    # The squatter's password no longer works.
    login = await client.post("/auth/login", json={"email": "victim@example.com", "password": PASSWORD})
    assert login.status_code == 400

async def test_fhir_bundle_is_a_proper_document(client):
    headers, _ = await make_doctor(client)
    patient = await make_patient(client, headers)
    sid = await _session_with_report(client, headers, patient, meds=("Paracetamol",), confirmed=True)
    r = await client.get(f"/api/sessions/{sid}/fhir", headers=headers)
    assert r.status_code == 200, r.text
    bundle = r.json()
    kinds = [e["resource"]["resourceType"] for e in bundle["entry"]]
    assert kinds[0] == "Composition"          # a document bundle starts with its Composition
    assert "Practitioner" in kinds and "Patient" in kinds and "MedicationRequest" in kinds
    assert all(e["fullUrl"] for e in bundle["entry"])
    assert bundle["identifier"]["value"]


async def test_unverified_icd_code_is_not_presented_as_the_diagnosis():
    from models.report import ExtractedField, IcdCode, Report
    from models.patient import Patient
    from models.session import Session
    from services.fhir import _condition_resources

    report = Report(
        session_id="s", doctor_id="d", patient_id="p",
        diagnosis=[ExtractedField(text="odd condition", confidence=0.9)],
        icd_codes=[IcdCode(diagnosis_text="odd condition", code="Z99.9", display="x", verified=False, source="ai")],
    )
    cond = _condition_resources(report, "p", "e")[0]
    assert "coding" not in cond["code"]
    assert any("suggested-icd10" in x["url"] for x in cond["extension"])


async def test_icd_lookup_flags_what_was_not_checked(monkeypatch):
    from services import icd

    plain = await icd.code_diagnosis("diabetes")
    assert plain.code == "E14.9" and plain.verified is True  # no type stated -> "unspecified"

    async def fake_nlm(text):
        return ("A00.0", "Some disease")

    monkeypatch.setattr(icd, "_lookup_via_nlm", fake_nlm)
    other = await icd.code_diagnosis("a diagnosis not in the table")
    assert other.verified is False and other.source == "nlm"


async def test_wrong_passwords_lock_only_the_caller_not_the_doctor(client, monkeypatch):
    monkeypatch.setattr(settings, "trust_proxy_headers", True)
    await make_doctor(client, email="lock@example.com")
    bad = {"email": "lock@example.com", "password": "wrong-password"}
    for _ in range(8):
        r = await client.post("/auth/login", json=bad, headers={"cf-connecting-ip": "9.9.9.9"})
        assert r.status_code == 401
    blocked = await client.post("/auth/login", json=bad, headers={"cf-connecting-ip": "9.9.9.9"})
    assert blocked.status_code == 429
    # The doctor, from their own address, can still sign in.
    ok = await client.post(
        "/auth/login",
        json={"email": "lock@example.com", "password": PASSWORD},
        headers={"cf-connecting-ip": "8.8.8.8"},
    )
    assert ok.status_code == 200, ok.text


async def test_email_delivery_status_is_recorded_and_can_be_retried(client, monkeypatch):
    from services import email as email_service

    headers, _ = await make_doctor(client)
    patient = await make_patient(client, headers)
    await client.patch(f"/api/patients/{patient['id']}", json={"email": "pat@example.com"}, headers=headers)
    sid = await _session_with_report(client, headers, patient, confirmed=True)

    def boom(**kwargs):
        raise RuntimeError("smtp down")

    monkeypatch.setattr(email_service, "send_email_with_attachments", boom)
    failed = await client.post(f"/api/sessions/{sid}/report/resend", headers=headers)
    assert failed.status_code == 200, failed.text
    assert failed.json()["delivery"]["status"] == "failed"
    assert failed.json()["delivery"]["to"] == "pat@example.com"

    monkeypatch.setattr(email_service, "send_email_with_attachments", lambda **kw: None)
    ok = await client.post(f"/api/sessions/{sid}/report/resend", headers=headers)
    assert ok.json()["delivery"]["status"] == "sent"