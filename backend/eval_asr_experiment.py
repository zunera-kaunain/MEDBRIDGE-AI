"""ASR experiment: does the language hint / task / prompt change the result?

Run from backend/:   python eval_asr_experiment.py tiny      (fast, the live model)
                     python eval_asr_experiment.py medium    (slow, the eval model)

Scores each setting two ways:
  * WER/CER against the English reference (only fair when the output is English)
  * end-to-end: extract_report() on the transcript, scored against ground truth
Transcripts are cached so an interrupted run can resume.
"""
import asyncio, json, sys, time
from pathlib import Path

from utils.cuda_dlls import register_cuda_dlls
register_cuda_dlls()

import jiwer
from faster_whisper import WhisperModel

from config import settings
from eval_extraction import _prf1, _score_list
from eval_wer import ENGLISH_GLOSS, transform
from services.nlp import extract_report

ROOT = Path(__file__).parent.parent / "eval"
GT = ROOT / "data" / "ground_truth.jsonl"
AUDIO = ROOT / "data" / "audio"
PROMPT = ("Doctor and patient consultation in an Indian clinic. Terms: BP, sugar, fever, cough, "
          "headache, paracetamol, Metformin, Amlodipine, Pantoprazole, Azithromycin, ORS, HbA1c, tablet, review.")
NATIVE = {"kn-en": "kn", "hi-en": "hi", "en": "en"}

CONFIGS = {
    "1_en_hint_transcribe (current)": dict(hint="en", task="transcribe", prompt=None),
    "2_en_hint_plus_prompt":          dict(hint="en", task="transcribe", prompt=PROMPT),
    "3_auto_detect_translate":        dict(hint=None, task="translate", prompt=None),
    "4_native_hint_translate":        dict(hint="native", task="translate", prompt=None),
    "5_auto_detect_transcribe":       dict(hint=None, task="transcribe", prompt=None),
}


async def main(size: str):
    entries = [json.loads(l) for l in open(GT, encoding="utf-8") if l.strip()]
    entries = [e for e in entries if (AUDIO / f"{e['id']}.wav").exists()]
    cache_path = ROOT / "results" / f"asr_cache_{size}.json"
    cache = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {}
    model = WhisperModel(size, device="cpu", compute_type=settings.whisper_compute_type)
    summary = {}
    for name, cfg in CONFIGS.items():
        wers, cers, tot = [], [], {k: {"tp": 0, "fp": 0, "fn": 0} for k in ("symptoms", "diagnosis", "medications")}
        secs = 0.0
        per = []
        for e in entries:
            cid = e["id"]
            hint = NATIVE.get(e["language_pair"], "en") if cfg["hint"] == "native" else cfg["hint"]
            key = f"{name}|{cid}"
            if key not in cache:
                t0 = time.perf_counter()
                segs, info = model.transcribe(str(AUDIO / f"{cid}.wav"), language=hint, task=cfg["task"],
                                              vad_filter=True, initial_prompt=cfg["prompt"])
                text = " ".join(s.text.strip() for s in segs).strip()
                cache[key] = {"text": text, "sec": time.perf_counter() - t0, "lang": info.language}
                cache_path.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
            hyp = cache[key]["text"]; secs += cache[key]["sec"]
            if cfg["task"] == "translate" or cfg["hint"] == "en":   # English output: WER is meaningful
                r, h = transform(ENGLISH_GLOSS.get(cid, e["transcript"])), transform(hyp)
                wers.append(jiwer.wer(r, h)); cers.append(jiwer.cer(r, h))
            rep = await extract_report(transcript=hyp or " ", session_id=f"x-{cid}", doctor_id="x", patient_id="x")
            exp = e["entities"]
            for field, pred, gold in (
                ("symptoms", [s.text for s in rep.symptoms], exp.get("symptoms", [])),
                ("diagnosis", [d.text for d in rep.diagnosis], exp.get("diagnosis", [])),
                ("medications", [m.name.text for m in rep.medications], [m["name"] for m in exp.get("medications", [])]),
            ):
                sc = _score_list(pred, gold)
                for k in ("tp", "fp", "fn"): tot[field][k] += sc[k]
            per.append({"clip": cid, "lang": cache[key]["lang"], "hyp": hyp[:90]})
            print(f"  [{size}] {name} {cid}: lang={cache[key]['lang']} '{hyp[:60]}'", flush=True)
        summary[name] = {
            "mean_wer": round(sum(wers) / len(wers), 3) if wers else None,
            "mean_cer": round(sum(cers) / len(cers), 3) if cers else None,
            "extraction": {k: _prf1(**v) for k, v in tot.items()},
            "asr_seconds_total": round(secs, 1),
        }
        print(f"== {size} {name}: {json.dumps(summary[name])}", flush=True)
    (ROOT / "results" / f"asr_experiment_{size}.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("DONE", size, flush=True)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "tiny"))