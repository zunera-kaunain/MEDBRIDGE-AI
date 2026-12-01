"""Application settings, loaded from backend/.env."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database
    mongodb_url: str = ""
    db_name: str = "medbridge"

    # Auth
    jwt_secret: str = "dev-secret-change-me"
    jwt_algorithm: str = "HS256"
    jwt_expire_hours: int = 8
    google_client_id: str = ""
    google_client_secret: str = ""

    # Claude
    anthropic_api_key: str = ""
    nlp_model: str = "claude-haiku-4-5-20251001"   # extraction — cheap
    card_model: str = "claude-sonnet-5"            # patient card — quality

    # Whisper
    whisper_model: str = "medium"                  # streaming, 6GB VRAM
    eval_whisper_model: str = "medium"           # offline eval only
    whisper_compute_type: str = "int8"
    # "cpu" (default, works everywhere) or "cuda" (NVIDIA GPU, much more
    # accurate models become usable live). For cuda also set
    # WHISPER_MODEL=medium and WHISPER_COMPUTE_TYPE=float16 in .env.
    whisper_device: str = "cpu"
    # Gives Whisper a short list of common clinic words before it listens.
    # Helped symptom/medicine pick-up in the tiny-model test; set false to turn off.
    whisper_medical_prompt: bool = True
    stream_partial_interval_ms: int = 2000
    vad_silence_ms: int = 700
    # The translated patient card is AI-written and the doctor never reads it
    # in the target language, so it is NOT emailed automatically by default.
    # Set AUTO_SEND_CARD=true in .env to restore the old behaviour.
    auto_send_card: bool = False
    # Spoken (MP3) version of the patient card via gTTS. Sends the card's
    # medical text to Google's TTS service. Set TTS_ENABLED=false to turn off.
    tts_enabled: bool = True

    # Lets doctors re-run the paid / heavy evaluations from the UI.
    enable_eval_runs: bool = False

    # Set TRUE only when every request comes through a tunnel such as
    # cloudflared, so rate limits use the real visitor address.
    trust_proxy_headers: bool = False

    # Clinic invite code for NEW receptionist accounts. Empty = signup stays
    # open (old behaviour). When set (RECEPTIONIST_INVITE_CODE in .env), email
    # signup must supply it and Google sign-up of new receptionists is blocked.
    receptionist_invite_code: str = ""

    # Doctors must be approved by the admin (python admin_tool.py) before they
    # can use any clinical feature. Pending and rejected accounts can still sign
    # in, finish their profile and see their status, nothing more. Set
    # REQUIRE_DOCTOR_APPROVAL=false in .env only for a local demo.
    require_doctor_approval: bool = True

    # Development
    use_mock: bool = False
    cache_llm_responses: bool = True

    smtp_email: str = ""
    smtp_app_password: str = ""

    # Who approves new doctor accounts (gets the review email).
    admin_email: str = "medbridgeai@gmail.com"

    # Used to build the link in password-reset emails.
    frontend_url: str = "http://localhost:5173"

    # Deployment
    # "production" turns on startup safety checks (see main.py).
    environment: str = "development"
    # Comma-separated list of browser origins allowed to call the API.
    # Needed only when the frontend is served from somewhere else; when
    # FastAPI serves the built React app itself, everything is one origin.
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    # Where `npm run build` puts the React app. If it exists, FastAPI serves it.
    frontend_dist: str = "../frontend/dist"

    # WhatsApp (Twilio sandbox) — all optional; whatsapp.py no-ops with a
    # log line if these aren't set, same spirit as the SMTP guard above.
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_whatsapp_number: str = ""   # Twilio's sandbox number, "whatsapp:+1415..."


settings = Settings()

_DEFAULT_JWT_SECRET = "dev-secret-change-me"
if settings.jwt_secret == _DEFAULT_JWT_SECRET or len(settings.jwt_secret) < 32:
    raise RuntimeError(
        "JWT_SECRET is missing or too short. Set a random value of at least 32 "
        "characters in backend/.env (e.g. python -c 'import secrets; print(secrets.token_urlsafe(48))')."
    )