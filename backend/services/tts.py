"""Spoken version of the patient card (MP3), for patients who cannot read.

Uses gTTS (Google Translate text-to-speech): free, no API key, but it is an
unofficial service and needs internet. Every failure returns None so that a
missing or blocked voice never breaks the card or the email.

Privacy: the patient's name is NOT spoken (the greeting line is skipped),
but the medical text is sent to Google's TTS service to be voiced. Switch
off with TTS_ENABLED=false in .env if that is not acceptable.

Medicine names and numbers can be mispronounced - have a native speaker
check samples before relying on this for a language.
"""

import io
import logging

from models.report import PatientCard

logger = logging.getLogger(__name__)

# Short spoken headings per card language: condition, medicines, follow-up, warning.
_LABELS = {
    "en": ("Your condition.", "Your medicines.", "Follow-up.", "Come back urgently if."),
    "hi": ("आपकी स्थिति।", "आपकी दवाइयाँ।", "अगली मुलाकात।", "इन स्थितियों में तुरंत आएँ।"),
    "kn": ("ನಿಮ್ಮ ಸ್ಥಿತಿ.", "ನಿಮ್ಮ ಔಷಧಿಗಳು.", "ಮುಂದಿನ ಭೇಟಿ.", "ಇವು ಕಂಡುಬಂದರೆ ತಕ್ಷಣ ಬನ್ನಿ."),
    "ta": ("உங்கள் நிலை.", "உங்கள் மருந்துகள்.", "அடுத்த சந்திப்பு.", "இவை இருந்தால் உடனே வாருங்கள்."),
    "te": ("మీ పరిస్థితి.", "మీ మందులు.", "తదుపరి సందర్శన.", "ఇవి ఉంటే వెంటనే రండి."),
    "ml": ("നിങ്ങളുടെ അവസ്ഥ.", "നിങ്ങളുടെ മരുന്നുകൾ.", "അടുത്ത സന്ദർശനം.", "ഇവ ഉണ്ടെങ്കിൽ ഉടൻ വരിക."),
}


def build_spoken_text(card: PatientCard) -> str:
    """Card text as it will be read out. Skips the greeting (has the name)."""
    cond, meds, follow, warn = _LABELS[card.language.value]
    parts = [cond, card.condition_explanation]
    if card.medication_instructions:
        parts.append(meds)
        parts.extend(card.medication_instructions)
    if card.followup_instructions:
        parts += [follow, card.followup_instructions]
    if card.warning_signs:
        parts.append(warn)
        parts.extend(card.warning_signs)
    return "\n".join(p.strip() for p in parts if p and p.strip())


def _synthesize(text: str, lang: str) -> bytes:
    from gtts import gTTS  # imported here so the app starts even if it is missing

    buf = io.BytesIO()
    gTTS(text=text, lang=lang).write_to_fp(buf)
    return buf.getvalue()


def card_audio(card: PatientCard) -> bytes | None:
    """MP3 bytes for the card, or None if disabled or anything fails.

    Blocking (network call) - run it with asyncio.to_thread.
    """
    from config import settings

    if not settings.tts_enabled:
        return None
    try:
        text = build_spoken_text(card)
        if not text:
            return None
        audio = _synthesize(text, card.language.value)
        return audio or None
    except Exception:
        logger.exception("Card audio could not be generated")
        return None
