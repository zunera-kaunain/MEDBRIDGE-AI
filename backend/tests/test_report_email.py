"""Manual 'email the case sheet to any address' endpoint."""

from services import email as email_service
from tests.conftest import make_doctor, make_patient
from tests.test_hardening import _session_with_report


async def test_report_email_sends_pdf_to_typed_address(client, monkeypatch):
    sent = {}
    monkeypatch.setattr(
        email_service, "send_email_with_attachments", lambda **kw: sent.update(kw)
    )
    headers, _ = await make_doctor(client)
    patient = await make_patient(client, headers)
    sid = await _session_with_report(client, headers, patient, confirmed=True)

    r = await client.post(
        f"/api/sessions/{sid}/report/email",
        json={"to_email": "someone@example.com"},
        headers=headers,
    )
    assert r.status_code == 200 and r.json() == {"sent": True}
    assert sent["to_address"] == "someone@example.com"
    assert sent["attachments"][0].filename.endswith(".pdf")
    assert sent["attachments"][0].content[:4] == b"%PDF"


async def test_report_email_needs_confirmed_report_and_valid_address(client, monkeypatch):
    monkeypatch.setattr(email_service, "send_email_with_attachments", lambda **kw: None)
    headers, _ = await make_doctor(client)
    patient = await make_patient(client, headers)
    sid = await _session_with_report(client, headers, patient, confirmed=False)
    url = f"/api/sessions/{sid}/report/email"

    r = await client.post(url, json={"to_email": "a@example.com"}, headers=headers)
    assert r.status_code == 400  # not confirmed yet

    r = await client.post(url, json={"to_email": "not-an-email"}, headers=headers)
    assert r.status_code == 422

    r = await client.post(url, json={"to_email": "a@example.com"})
    assert r.status_code in (401, 403)  # login required
