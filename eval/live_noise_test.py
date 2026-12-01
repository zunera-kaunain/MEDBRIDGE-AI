"""Does the LIVE audio path survive background noise?

Plays a real clip through services.asr.transcribe_stream (the same code the
microphone uses) with noise mixed in at several loudness levels, and also
feeds it pure noise to count made-up text.

Run from inside backend/:
    python ..\\eval\\live_noise_test.py            # current services/asr.py
    python ..\\eval\\live_noise_test.py old        # services/asr_old.py, for before/after

Uses the same Whisper model as the app (WHISPER_MODEL in backend/.env).
"""
import asyncio
import importlib
import sys
from pathlib import Path

import numpy as np

BACKEND = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND))

from utils.cuda_dlls import register_cuda_dlls  # noqa: E402

register_cuda_dlls()

import jiwer  # noqa: E402
from faster_whisper.audio import decode_audio  # noqa: E402

from models.common import LanguagePair  # noqa: E402

AUDIO_DIR = BACKEND.parent / "eval" / "data" / "audio"
SR = 16000

REFS = {
    "en_01": None,  # filled from ground_truth.jsonl
    "hi_en_02": (
        "whats the problem doctor ive had a cough for four days its worse at night "
        "four days of cough worse at night any fever i have a mild fever low grade fever "
        "any difficulty in breathing no im breathing fine is there sputum yes yellow sputum "
        "what colour yellow purulent sputum let me listen to your chest breathe in there are "
        "crepitations in the right lower zone no wheeze air entry is equal on both sides do "
        "you smoke no doctor this is a lower respiratory tract infection chest xray isnt "
        "necessary at this point given theres no breathlessness you have a chest infection "
        "im giving you three days of medicine azithromycin five hundred milligram once daily "
        "after food for three days complete the full course even if the cough settles earlier "
        "warm fluids and rest come back in five days for review if breathlessness develops or "
        "the fever goes above one oh two or theres blood in the sputum come immediately"
    ),
}

transform = jiwer.Compose([
    jiwer.ToLowerCase(),
    jiwer.RemovePunctuation(),
    jiwer.RemoveMultipleSpaces(),
    jiwer.Strip(),
])


def load_en_reference() -> str:
    import json

    for line in (BACKEND.parent / "eval" / "data" / "ground_truth.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            d = json.loads(line)
            if d["id"] == "en_01":
                return d["transcript"]
    raise SystemExit("en_01 not in ground_truth.jsonl")


def make_noise(speech: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Fan-like rumble + hiss + mains hum + distant chatter (the clip itself,
    reversed and shifted, which has speech-like energy but no readable words)."""
    n = speech.size
    white = rng.standard_normal(n).astype(np.float32)
    brown = np.cumsum(rng.standard_normal(n)).astype(np.float32)
    brown -= np.convolve(brown, np.ones(8000) / 8000, mode="same")  # drop slow drift
    brown /= np.max(np.abs(brown)) + 1e-9
    t = np.arange(n) / SR
    hum = np.sin(2 * np.pi * 50 * t) + 0.5 * np.sin(2 * np.pi * 100 * t)
    babble = np.roll(speech[::-1], SR * 7)
    mix = 0.35 * white + 0.9 * brown + 0.15 * hum + 0.8 * babble
    return mix.astype(np.float32)


def mix_at_snr(speech: np.ndarray, noise: np.ndarray, snr_db: float) -> np.ndarray:
    rms = lambda x: float(np.sqrt(np.mean(np.square(x)))) + 1e-9  # noqa: E731
    noise = noise * (rms(speech) / rms(noise)) / (10 ** (snr_db / 20))
    out = speech + noise
    peak = float(np.max(np.abs(out)))
    return (out / peak * 0.9).astype(np.float32) if peak > 0.95 else out


async def run_stream(asr, audio: np.ndarray) -> str:
    q: asyncio.Queue = asyncio.Queue()
    pcm = (np.clip(audio, -1, 1) * 32767).astype(np.int16)
    for i in range(0, pcm.size, SR):
        chunk = pcm[i : i + SR]
        if chunk.size == SR:  # the browser only ever sends whole seconds
            await q.put(chunk.tobytes())
    await q.put(None)

    parts: list[str] = []
    async for ev in asr.transcribe_stream(q, LanguagePair.EN):
        if ev.type == "final":
            parts.append(ev.segment.text)
    return " ".join(parts)


def wer(ref: str, hyp: str) -> float:
    hyp = transform(hyp)
    return 1.0 if not hyp else jiwer.wer(transform(ref), hyp)


async def main(which: str) -> None:
    module = "services.asr_old" if which == "old" else "services.asr"
    asr = importlib.import_module(module)
    print(f"\n=== {module} (model: {asr.settings.whisper_model}) ===")
    REFS["en_01"] = load_en_reference()
    rng = np.random.default_rng(7)

    print(f"{'clip':10} {'condition':14} {'WER':>6}  words out")
    for clip, ref in REFS.items():
        speech = decode_audio(str(AUDIO_DIR / f"{clip}.wav"), sampling_rate=SR)
        noise = make_noise(speech, rng)
        for label, snr in [("clean", None), ("10 dB noise", 10), ("5 dB noise", 5), ("0 dB noise", 0)]:
            audio = speech if snr is None else mix_at_snr(speech, noise, snr)
            text = await run_stream(asr, audio)
            print(f"{clip:10} {label:14} {wer(ref, text):6.3f}  {len(text.split())}")

    # Nobody is talking: the right answer is empty.
    n = SR * 30
    for label, audio in [
        ("room noise only", 0.06 * rng.standard_normal(n).astype(np.float32)),
        ("hum+rumble only", make_noise(np.zeros(n, dtype=np.float32), rng) * 0.05),
        ("silence", np.zeros(n, dtype=np.float32)),
    ]:
        text = await run_stream(asr, audio)
        print(f"{'(no speech)':10} {label:14} {'':>6}  {len(text.split())} words invented: {text[:60]!r}")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "new"))
