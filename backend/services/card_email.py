"""Readable email for the patient card: a clean HTML version plus a
tidy plain-text fallback (for email apps that don't show HTML).

Everything that comes from the card is HTML-escaped.
"""

from html import escape

from models.report import PatientCard

_FONT = "Segoe UI, Noto Sans, Noto Sans Devanagari, Noto Sans Kannada, Noto Sans Tamil, Noto Sans Telugu, Noto Sans Malayalam, Arial, sans-serif"


def _section(title: str, inner: str, color: str = "#1f6f54") -> str:
    return (
        f'<tr><td style="padding:18px 28px 0 28px;">'
        f'<div style="font-size:11px;letter-spacing:1.4px;text-transform:uppercase;'
        f'color:{color};font-weight:600;">{escape(title)}</div>'
        f'<div style="margin-top:6px;font-size:15px;line-height:1.6;color:#1b1f1d;">{inner}</div>'
        f"</td></tr>"
    )


def _bullets(items: list[str]) -> str:
    lis = "".join(f'<li style="margin:0 0 6px 0;">{escape(i)}</li>' for i in items)
    return f'<ul style="margin:0;padding-left:20px;">{lis}</ul>'


def build_card_email(card: PatientCard, audio_attached: bool, pdf_attached: bool) -> tuple[str, str]:
    """Returns (plain_text, html)."""
    # ---- plain text
    lines = [card.greeting, "", "YOUR CONDITION", card.condition_explanation]
    if card.medication_instructions:
        lines += ["", "YOUR MEDICINES", *[f"  - {m}" for m in card.medication_instructions]]
    if card.followup_instructions:
        lines += ["", "FOLLOW-UP", card.followup_instructions]
    if card.warning_signs:
        lines += ["", "COME BACK URGENTLY IF", *[f"  - {w}" for w in card.warning_signs]]
    notes = []
    if audio_attached:
        notes.append("an audio version (MP3) you can listen to")
    if pdf_attached:
        notes.append("a printable PDF")
    if notes:
        lines += ["", "Attached: " + " and ".join(notes) + "."]
    lines += ["", "Regards,", "MedBridge AI"]
    plain = "\n".join(lines)

    # ---- html
    rows = [
        f'<tr><td style="padding:24px 28px 0 28px;font-size:16px;color:#1b1f1d;">'
        f"{escape(card.greeting)}</td></tr>",
        _section("Your condition", escape(card.condition_explanation)),
    ]
    if card.medication_instructions:
        rows.append(_section("Your medicines", _bullets(card.medication_instructions)))
    if card.followup_instructions:
        rows.append(_section("Follow-up", escape(card.followup_instructions)))
    if card.warning_signs:
        rows.append(
            f'<tr><td style="padding:18px 28px 0 28px;">'
            f'<div style="background:#fdf1ee;border-left:4px solid #c0392b;padding:12px 16px;">'
            f'<div style="font-size:11px;letter-spacing:1.4px;text-transform:uppercase;'
            f'color:#c0392b;font-weight:600;">Come back urgently if</div>'
            f'<div style="margin-top:6px;font-size:15px;line-height:1.6;color:#1b1f1d;">'
            f"{_bullets(card.warning_signs)}</div></div></td></tr>"
        )
    if notes:
        rows.append(
            f'<tr><td style="padding:20px 28px 0 28px;font-size:13px;color:#5a625e;">'
            f"Attached: {escape(' and '.join(notes))}.</td></tr>"
        )
    html = (
        '<!DOCTYPE html><html><body style="margin:0;padding:0;background:#f3f5f4;">'
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        f'style="background:#f3f5f4;padding:24px 0;font-family:{_FONT};"><tr><td align="center">'
        '<table role="presentation" width="600" cellpadding="0" cellspacing="0" '
        'style="max-width:600px;width:100%;background:#ffffff;border:1px solid #dfe5e2;">'
        '<tr><td style="background:#1f6f54;padding:16px 28px;color:#ffffff;'
        'font-size:13px;letter-spacing:1.6px;text-transform:uppercase;">Your visit summary</td></tr>'
        + "".join(rows)
        + '<tr><td style="padding:24px 28px;font-size:12px;color:#8a928e;">'
        "Sent by MedBridge AI. This summary is for you; please follow your doctor's advice."
        "</td></tr></table></td></tr></table></body></html>"
    )
    return plain, html
