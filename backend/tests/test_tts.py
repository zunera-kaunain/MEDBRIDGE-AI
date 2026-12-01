"""Patient-card audio: spoken text, failure handling, endpoint. gTTS is mocked,
so these tests never touch the internet."""

from config import settings
from models.common import Language
from models.report import PatientCard
from services import tts
from tests.conftest import make_doctor, make_patient
from tests.test_hardening import _session_with_report


def _card(lang=Language.KANNADA):
    return PatientCard(
        session_id="s1",
        language=lang,
        greeting="Hello Asha Patient",
        condition_explanation="You have a fever.",
        medication_instructions=["Paracetamol 500 mg, three times a day"],
        followup_instructions="Come back in 3 days.",
        warning_signs=["Very high fever"],
    )


def test_spoken_text_has_no_patient_name_and_all_sections():
    text = tts.build_spoken_text(_card())
    assert "Asha" not in text and "Hello" not in text
    for part in ("fever", "Paracetamol", "3 days", "Very high fever"):
        assert part in text


def test_spoken_text_works_for_every_card_language():
    for lang in Language:
        assert tts.build_spoken_text(_card(lang))


def test_audio_returns_bytes_with_right_language(monkeypatch):
    seen = {}

    def fake(text, lang):
        seen["lang"] = lang
        return b"MP3DATA"

    monkeypatch.setattr(tts, "_synthesize", fake)
    assert tts.card_audio(_card(Language.HINDI)) == b"MP3DATA"
    assert seen["lang"] == "hi"


def test_audio_failure_returns_none_not_an_error(monkeypatch):
    def boom(text, lang):
        raise OSError("no internet")

    monkeypatch.setattr(tts, "_synthesize", boom)
    assert tts.card_audio(_card()) is None


def test_audio_can_be_switched_off(monkeypatch):
    monkeypatch.setattr(settings, "tts_enabled", False)
    monkeypatch.setattr(tts, "_synthesize", lambda t, l: b"x")
    assert tts.card_audio(_card()) is None


async def test_audio_endpoint(client, monkeypatch):
    import database as db

    headers, _ = await make_doctor(client)
    patient = await make_patient(client, headers)
    sid = await _session_with_report(client, headers, patient, confirmed=True)

    url = f"/api/sessions/{sid}/card/audio?language=kn"
    assert (await client.get(url, headers=headers)).status_code == 404  # no card yet

    card = _card()
    card.session_id = sid
    await db.patient_cards().insert_one(card.model_dump())

    monkeypatch.setattr(tts, "_synthesize", lambda t, l: b"MP3DATA")
    ok = await client.get(url, headers=headers)
    assert ok.status_code == 200 and ok.content == b"MP3DATA"
    assert ok.headers["content-type"] == "audio/mpeg"

    monkeypatch.setattr(tts, "_synthesize", lambda t, l: (_ for _ in ()).throw(OSError()))
    assert (await client.get(url, headers=headers)).status_code == 503

    assert (await client.get(url)).status_code in (401, 403)  # login required


async def test_card_email_is_html_with_pdf_and_audio(client, monkeypatch):
    import database as db
    from services import email as email_service

    headers, _ = await make_doctor(client)
    patient = await make_patient(client, headers)
    sid = await _session_with_report(client, headers, patient, confirmed=True)
    card = _card(Language.ENGLISH)
    card.session_id = sid
    card.condition_explanation = "Fever <b>& cough</b>"
    await db.patient_cards().insert_one(card.model_dump())

    sent = {}
    monkeypatch.setattr(
        email_service, "send_email_with_attachments", lambda **kw: sent.update(kw)
    )
    monkeypatch.setattr(tts, "_synthesize", lambda t, l: b"MP3DATA")

    r = await client.post(
        f"/api/sessions/{sid}/card/email?language=en",
        json={"to_email": "p@example.com"},
        headers=headers,
    )
    assert r.status_code == 200 and r.json()["audio_attached"] is True
    assert "<table" in sent["html"] and "&lt;b&gt;" in sent["html"]  # escaped
    assert "YOUR MEDICINES" in sent["body"]
    names = [a.filename for a in sent["attachments"]]
    assert any(n.endswith(".pdf") for n in names) and any(n.endswith(".mp3") for n in names)
