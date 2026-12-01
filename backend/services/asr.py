"""Speech recognition service.

Public surface used by the WebSocket handler. Routers and the frontend
never import faster-whisper directly — only this module does.

Live-path hardening (noisy rooms):
  * Speech/silence is judged against a noise floor learned from the room,
    not a fixed volume, so a fan or chatter doesn't look like "speech
    forever" and a quiet speaker doesn't look like "silence forever".
  * Buffers with no speech in them are never sent to Whisper (that is
    where "Thank you." style hallucinations come from).
  * Whisper's own voice detector is on, it no longer carries text over
    from the previous chunk, and low-confidence / no-speech output is
    thrown away.
  * Segments are force-finalised after _MAX_SEGMENT_SEC so a noisy room
    can never make the buffer grow without limit.
"""

import time
import asyncio
from collections import deque
from typing import AsyncIterator

import numpy as np

from utils.cuda_dlls import register_cuda_dlls

register_cuda_dlls()

from faster_whisper import WhisperModel

from config import settings
from models.common import LanguagePair
from models.session import (
    FinalEvent,
    PartialEvent,
    TranscriptEvent,
    TranscriptSegment,
)

from . import mocks

# Audio frames arrive as raw 16-bit PCM, mono, at this sample rate.
# Must match whatever the frontend/WebSocket handler actually records at.
SAMPLE_RATE = 16000

_model: WhisperModel | None = None

# --- Temporary diagnostics (off unless ASR_DEBUG=1 is set) ------------------
# Writes numbers only (no transcript text) to backend/_debug/asr_debug.log and
# keeps the raw audio the server received so a bad microphone path can be
# investigated. Delete backend/_debug afterwards: it holds a voice recording.
import os as _os
from pathlib import Path as _Path

_DEBUG = _os.environ.get("ASR_DEBUG") == "1"
_NO_VAD = _os.environ.get("ASR_NO_VAD") == "1"
_DEBUG_DIR = _Path(__file__).resolve().parent.parent / "_debug"


def _dbg(msg: str) -> None:
    if not _DEBUG:
        return
    _DEBUG_DIR.mkdir(exist_ok=True)
    with open(_DEBUG_DIR / "asr_debug.log", "a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%H:%M:%S')} {msg}\n")


def _get_model() -> WhisperModel:
    """Lazily load the streaming Whisper model once per process."""
    global _model
    if _model is None:
        device = settings.whisper_device
        print(f"[asr] loading whisper model '{settings.whisper_model}' on {device.upper()}, this may take a moment...")
        if device == "cuda":
            # CTranslate2 loads cuBLAS lazily, using the default DLL search
            # path, which ignores os.add_dll_directory. Pre-loading the DLLs
            # makes them resolvable. Without this, GPU inference fails with
            # "Library cublas64_12.dll is not found".
            import ctypes

            for dll in ("cublasLt64_12.dll", "cublas64_12.dll"):
                try:
                    ctypes.WinDLL(dll)
                except OSError:
                    pass
        _model = WhisperModel(
            settings.whisper_model,
            device=device,
            compute_type=settings.whisper_compute_type,
        )
        print("[asr] model loaded successfully")
    return _model


def _pcm_to_float32(pcm_bytes: bytes) -> np.ndarray:
    """Convert raw 16-bit PCM bytes into the float32 array faster-whisper wants."""
    pcm_bytes = pcm_bytes[: len(pcm_bytes) // 2 * 2]  # drop a stray odd byte
    audio = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32)
    return audio / 32768.0


def _rms(audio: np.ndarray) -> float:
    """Volume level of a chunk."""
    if audio.size == 0:
        return 0.0
    return float(np.sqrt(np.mean(np.square(audio))))


# --- Speech detection ------------------------------------------------------
# A frame counts as speech when it is clearly louder than the room's
# background level. The background level is the 20th percentile of the last
# _FLOOR_WINDOW frames (about 30 seconds), so it follows the room as it
# changes. _MIN_SPEECH_RMS stops a dead-quiet room from treating tiny
# sounds as speech.
#
# Loudness is measured in 20 ms slices, not whole seconds: even fast talkers
# dip between words, and those dips are what reveal the room's background
# level. (Measuring whole seconds made the "background" rise to the speech
# level whenever someone talked non-stop, so speech got thrown away.)
_MIN_SPEECH_RMS = 0.008
_SPEECH_OVER_FLOOR = 2.5
_FLOOR_WINDOW = 30
_SLICE = 320  # 20 ms at 16 kHz
_MIN_ACTIVE_FRACTION = 0.25  # share of slices that must be above the bar


def _slice_levels(audio: np.ndarray) -> np.ndarray:
    n = audio.size // _SLICE
    if n == 0:
        return np.array([_rms(audio)], dtype=np.float32)
    x = audio[: n * _SLICE].reshape(n, _SLICE)
    return np.sqrt(np.mean(x * x, axis=1)).astype(np.float32)


def _is_speech(levels: np.ndarray, history: deque) -> bool:
    """levels: 20 ms loudness values for this frame. history: the same for
    recent frames (one array per frame)."""
    if len(history) < 3:
        bar = 0.012
    else:
        floor = float(np.percentile(np.concatenate(list(history)), 10))
        bar = max(_MIN_SPEECH_RMS, floor * _SPEECH_OVER_FLOOR)
    return float(np.mean(levels > bar)) >= _MIN_ACTIVE_FRACTION


# How many seconds of the most recent audio to use for a "partial" preview.
# Keeping this short means partials stay fast and don't slow down the
# longer someone talks — unlike re-transcribing the whole growing buffer.
_PARTIAL_WINDOW_SEC = 5
_BYTES_PER_SEC = SAMPLE_RATE * 2  # 16-bit PCM = 2 bytes per sample

# A segment is finalised after this long even if nobody ever goes quiet
# (noisy room, continuous talking).
_MAX_SEGMENT_SEC = 15

# Short vocabulary hint. Kept deliberately small: long prompts make tiny
# models echo the prompt back on noisy audio.
# REMOVED: with the prompt, the medium model dropped most Kannada-English
# speech (20 words vs 145 without it on the same clip). None = no prompt.
_MEDICAL_PROMPT = ("Doctor and patient consultation in an Indian clinic. Terms: BP, sugar, fever, cough, "
                   "headache, paracetamol, Metformin, Amlodipine, Pantoprazole, Azithromycin, ORS, HbA1c, tablet, review.")
_INITIAL_PROMPT = _MEDICAL_PROMPT if settings.whisper_medical_prompt else None

# Things Whisper invents when it hears noise but no speech.
_HALLUCINATIONS = {
    "thank you", "thank you.", "thanks", "thanks for watching",
    "thanks for watching!", "you", "bye", "bye.", "okay.", "so",
    "the end", "subtitles by the amara.org community",
}


def _clean_audio(audio: np.ndarray) -> np.ndarray:
    """Cut rumble below 80 Hz (fans, table thumps, handling noise) and bring
    the level up so a quiet speaker isn't lost. Gain is capped so that
    near-silence isn't blown up into loud noise."""
    if audio.size < 400:
        return audio
    spectrum = np.fft.rfft(audio)
    freqs = np.fft.rfftfreq(audio.size, d=1.0 / SAMPLE_RATE)
    spectrum[freqs < 80] = 0
    audio = np.fft.irfft(spectrum, n=audio.size).astype(np.float32)
    peak = float(np.max(np.abs(audio)))
    if peak > 0.01:
        audio = audio * min(0.9 / peak, 8.0)
    return audio


def _transcribe_buffer(audio: np.ndarray, whisper_hint: str) -> str:
    model = _get_model()
    audio = _clean_audio(audio)
    segments, _info = model.transcribe(
        audio,
        language=whisper_hint,
        task="transcribe",   # explicit — task="translate" is Whisper's other
                              # mode and is what silently rewrites sentences
                              # instead of transcribing them (see eval notes)
        vad_filter=not _NO_VAD,
        vad_parameters={"min_silence_duration_ms": 500, "speech_pad_ms": 200},
        condition_on_previous_text=False,
        # Needs more than one value: the repetition / low-confidence checks
        # below only trigger a retry at the next temperature in this list.
        temperature=[0.0, 0.2, 0.4],
        no_speech_threshold=0.6,
        log_prob_threshold=-1.0,
        compression_ratio_threshold=2.4,
        initial_prompt=_INITIAL_PROMPT,
    )

    kept: list[str] = []
    n_raw = 0
    for seg in segments:
        n_raw += 1
        # Whisper itself suspects "no speech" and is unsure of the words.
        if seg.no_speech_prob > 0.6 and seg.avg_logprob < -1.0:
            _dbg(f"  seg dropped: no_speech={seg.no_speech_prob:.2f} logprob={seg.avg_logprob:.2f}")
            continue
        # Stuck repeating itself ("and the and the and the ...") — a classic
        # Whisper failure on noise; better to show nothing than a loop.
        if getattr(seg, "compression_ratio", 0.0) > 2.4:
            _dbg(f"  seg dropped: compression={seg.compression_ratio:.2f}")
            continue
        _dbg(f"  seg kept: no_speech={seg.no_speech_prob:.2f} logprob={seg.avg_logprob:.2f} chars={len(seg.text.strip())}")
        kept.append(seg.text.strip())
    _dbg(f"whisper call: {len(audio)/SAMPLE_RATE:.1f}s audio, peak={float(np.max(np.abs(audio))) if audio.size else 0:.3f}, "
         f"raw segments={n_raw}, kept={len(kept)}, vad={'off' if _NO_VAD else 'on'}")
    text = " ".join(kept).strip()

    low = text.lower()
    if low in _HALLUCINATIONS or low.startswith("doctor and patient talking in a clinic") or low.startswith("doctor and patient consultation in an indian clinic"):
        text = ""

    # Length only — transcripts are patient data and must not go to log files.
    print(f"[asr] transcribed {len(audio) / SAMPLE_RATE:.1f}s -> {len(text)} chars")
    return text


async def transcribe_stream(
    audio_queue,
    language_pair: LanguagePair,
) -> AsyncIterator[TranscriptEvent]:
    """Consume audio frames, emit partial and final transcript events.

    audio_queue: asyncio.Queue of raw PCM byte frames (~1s each) pushed by
    the WebSocket handler. Push None onto the queue to signal end of stream
    and flush any remaining audio as a final segment.

    Partials only re-transcribe the last _PARTIAL_WINDOW_SEC of audio, so
    latency stays roughly constant instead of growing with sentence length.
    Finals always transcribe the full segment since the buffer resets after.
    """
    if settings.use_mock:
        async for event in mocks.mock_transcript_stream():
            yield event
        return

    whisper_hint = language_pair.whisper_hint

    buffer = bytearray()
    cursor = 0
    silence_ms = 0.0
    speech_in_buffer = False
    level_history: deque = deque(maxlen=_FLOOR_WINDOW)
    last_partial_at = time.monotonic()
    segment_start_sec = 0.0
    elapsed_sec = 0.0
    frame_ms = 1000  # frames are ~1s each, per the queue contract

    while True:
        frame: bytes | None = await audio_queue.get()

        if frame is None:
            # Only transcribe the leftover if someone actually spoke in it.
            if buffer and speech_in_buffer:
                audio = _pcm_to_float32(bytes(buffer))
                text = await asyncio.to_thread(_transcribe_buffer, audio, whisper_hint)
                if text:
                    yield FinalEvent(
                        segment=TranscriptSegment(
                            text=text,
                            start_sec=round(segment_start_sec, 2),
                            end_sec=round(elapsed_sec, 2),
                            char_offset=(cursor, cursor + len(text)),
                        )
                    )
            return

        buffer.extend(frame)
        elapsed_sec += frame_ms / 1000

        levels = _slice_levels(_pcm_to_float32(frame))
        speaking = _is_speech(levels, level_history)
        if _DEBUG:
            _DEBUG_DIR.mkdir(exist_ok=True)
            with open(_DEBUG_DIR / "received.pcm", "ab") as _f:
                _f.write(frame)
            _dbg(
                f"frame {int(elapsed_sec)}: bytes={len(frame)} mean_rms={float(np.mean(levels)):.4f} "
                f"p90={float(np.percentile(levels, 90)):.4f} max={float(levels.max()):.4f} "
                f"speaking={speaking} in_buffer={speech_in_buffer} buf_s={len(buffer)/_BYTES_PER_SEC:.0f}"
            )
        level_history.append(levels)

        if speaking:
            speech_in_buffer = True
            silence_ms = 0.0
        else:
            silence_ms += frame_ms

        if not speech_in_buffer:
            # Nothing but background so far: don't let it pile up and never
            # send it to Whisper. Keep one frame as lead-in for the next word.
            buffer = bytearray(frame)
            segment_start_sec = max(0.0, elapsed_sec - frame_ms / 1000)
            continue

        now = time.monotonic()
        buffer_sec = len(buffer) / _BYTES_PER_SEC
        should_finalise = (
            silence_ms >= settings.vad_silence_ms or buffer_sec >= _MAX_SEGMENT_SEC
        )
        should_partial = (
            not should_finalise
            and (now - last_partial_at) * 1000 >= settings.stream_partial_interval_ms
        )

        if should_finalise:
            # Full segment — buffer is about to be cleared, so this is the
            # only chance to transcribe all of it.
            audio = _pcm_to_float32(bytes(buffer))
            text = await asyncio.to_thread(_transcribe_buffer, audio, whisper_hint)
            if text:
                yield FinalEvent(
                    segment=TranscriptSegment(
                        text=text,
                        start_sec=round(segment_start_sec, 2),
                        end_sec=round(elapsed_sec, 2),
                        char_offset=(cursor, cursor + len(text)),
                    )
                )
                cursor += len(text) + 1

            buffer.clear()
            silence_ms = 0.0
            speech_in_buffer = False
            segment_start_sec = elapsed_sec
            last_partial_at = now

        elif should_partial:
            # Only the recent tail — keeps this fast no matter how long
            # the sentence has been running.
            window_bytes = _PARTIAL_WINDOW_SEC * _BYTES_PER_SEC
            tail = bytes(buffer[-window_bytes:])
            audio = _pcm_to_float32(tail)
            text = await asyncio.to_thread(_transcribe_buffer, audio, whisper_hint)
            if text:
                yield PartialEvent(text=text)
            last_partial_at = now


async def transcribe_file(path: str, language_pair: LanguagePair) -> str:
    """Batch transcription of a complete audio file.

    Used by the evaluation harness, not by the live consultation flow.
    Evaluation is not latency-bound, so this uses the larger eval model.
    """
    if settings.use_mock:
        return mocks.MOCK_TRANSCRIPT

    model = WhisperModel(
        settings.eval_whisper_model,
        device="cpu",
        compute_type=settings.whisper_compute_type,
    )
    segments, _info = model.transcribe(
        path,
        language=language_pair.whisper_hint,
        task="transcribe",
        vad_filter=True,
    )
    return " ".join(seg.text.strip() for seg in segments).strip()
