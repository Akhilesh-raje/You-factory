"""
Free, local voice-over with Kokoro (Apache-2.0, OK for monetized videos). No API key, no credits.

  .venv-tts/bin/python scripts/tts_local.py episode/<name>.json [--voice bm_lewis] [--speed 1.0]

Each scene is synthesized on its own, one sentence at a time, with a natural pause between
sentences — so nothing is ever cut out of a longer recording and no word can be clipped.
Word timings come straight from Kokoro. Output: public/audio/<name>/scene-N.mp3 + src/timeline.json.

Voices: bm_lewis, bm_george, bm_fable, bm_daniel (British male), am_michael, am_adam (US male),
bf_emma, af_heart (female). Pin a choice with "localVoice" / "localSpeed" in the script JSON.
"""
import argparse, json, os, re, subprocess, pathlib
import numpy as np
import soundfile as sf
# espeak-ng (used by Kokoro for unusual words) cannot read its data from a very long folder path (it resolves
# links too) and then exits silently. If this project sits deep in the file system, use a short copy instead.
import os, shutil, tempfile
import espeakng_loader
_dp = espeakng_loader.get_data_path()
if len(_dp) > 120:
    _short = os.path.join(tempfile.gettempdir(), "espeak-ng-data-mhv")
    if not os.path.isdir(_short): shutil.copytree(_dp, _short)
    espeakng_loader.get_data_path = lambda: _short
import torch
from kokoro import KPipeline

ROOT = pathlib.Path(__file__).resolve().parent.parent
ap = argparse.ArgumentParser()
ap.add_argument("script", nargs="?", default="episode/script.json")
ap.add_argument("--voice"); ap.add_argument("--speed", type=float)
a = ap.parse_args()

script = json.loads((ROOT / a.script).read_text(encoding="utf-8"))
name = pathlib.Path(a.script).stem
voice = a.voice or script.get("localVoice", "am_michael")
speed = a.speed or script.get("localSpeed", 1.08)
SR = 24000
LEAD, SENT_GAP, TAIL, PAD_AFTER = 0.05, 0.12, 0.12, 0.08  # seconds
outdir = ROOT / "public/audio" / name
outdir.mkdir(parents=True, exist_ok=True)
_device = "cuda" if torch.cuda.is_available() else "cpu"
print(f"Kokoro TTS device: {_device}" + (f" ({torch.cuda.get_device_name(0)})" if _device == "cuda" else ""), flush=True)

# Voice providers. "sarvam:<speaker>" = Sarvam Bulbul v3 (natural Indian voices, paid per character, needs
# SARVAM_API_KEY); anything else is a free local Kokoro voice. If Sarvam fails (no key, out of credit,
# outage) the run switches to the Kokoro voice in "localVoiceFallback" for the rest of the video, so a
# video is never lost over the voice.
SARVAM = voice.startswith("sarvam:") and bool(os.environ.get("SARVAM_API_KEY"))
if voice.startswith("sarvam:") and not SARVAM:
    print("SARVAM_API_KEY not set - using the free Kokoro fallback voice", flush=True)
KOKORO_VOICE = script.get("localVoiceFallback", "af_heart") if voice.startswith("sarvam:") else voice
_pipe = None


def pipe(text, voice=None, speed=1.0, split_pattern=None):
    global _pipe
    if _pipe is None:
        _pipe = KPipeline(lang_code=KOKORO_VOICE[0], repo_id="hexgrad/Kokoro-82M", device=_device)
    return _pipe(text, voice=KOKORO_VOICE, speed=speed, split_pattern=split_pattern)


def sarvam(text, pace):
    """One sentence through Sarvam Bulbul v3 -> float32 mono at SR. Raises on any failure."""
    import base64, io, urllib.request
    body = json.dumps({"text": text[:2500], "target_language_code": script.get("languageCode", "hi-IN"),
                       "model": "bulbul:v3", "speaker": voice.split(":", 1)[1], "pace": max(0.5, min(2.0, pace)),
                       "speech_sample_rate": SR, "temperature": script.get("voiceTemperature", 0.7)}).encode()
    req = urllib.request.Request("https://api.sarvam.ai/text-to-speech", data=body, method="POST", headers={
        "api-subscription-key": os.environ["SARVAM_API_KEY"], "Content-Type": "application/json"})
    last = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                data = json.loads(r.read())
            wav, sr = sf.read(io.BytesIO(base64.b64decode("".join(data["audios"]))), dtype="float32")
            if wav.ndim > 1:
                wav = wav.mean(axis=1)
            if sr != SR:  # resample (linear is fine for speech at these rates)
                x = np.linspace(0, len(wav) - 1, int(len(wav) * SR / sr))
                wav = np.interp(x, np.arange(len(wav)), wav).astype(np.float32)
            return wav
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}: {e.read()[:200]}"
            if e.code in (400, 401, 402, 403):  # bad key / no credit / bad input: retrying won't help
                break
        except Exception as e:  # noqa: BLE001
            last = str(e)[:200]
        import time as _t; _t.sleep(3 * (attempt + 1))
    raise RuntimeError(f"Sarvam TTS failed: {last}")

def sentences(text: str):
    parts = re.split(r'(?<=[.!?।])\s+|(?<=[.!?।]["”])\s+', text.strip())  # । = Hindi full stop
    return [p for p in parts if p]

def clean(w): return re.sub(r"[^\w\u0900-\u097F']", "", w.lower())  # \w = letters of ANY script (Hindi too)

def delivery(sent, i):
    """Human rhythm instead of one flat speed: a question slows a touch and leaves room to think,
    a "..." is a real dramatic pause, a short punchy line lands slower, a surprise is a bit quicker.
    Small deterministic variation so no two gaps are identical."""
    s, n = sent.strip(), len(sent.split())
    jitter = ((i * 37) % 7) / 100  # 0-0.06 s
    s = s.rstrip("।").rstrip() + ("." if s.endswith("।") else "")  # Hindi full stop counts as "."
    if s.endswith(("...", "…")):
        return speed * 0.93, 0.48 + jitter
    if s.endswith("?"):
        return speed * 0.96, 0.30 + jitter
    if s.endswith("!"):
        return speed * 1.03, 0.22 + jitter
    if n <= 4:
        return speed * 0.92, 0.30 + jitter
    if n >= 22:
        return speed * 1.02, 0.16 + jitter
    return speed, SENT_GAP + jitter

scenes, total = [], 0.0
for i, s in enumerate(script["scenes"]):
    text = (s.get("narration") or "").strip()
    if not text:
        scenes.append({**s, "audio": None, "words": [], "duration": s.get("hold", 3)})
        continue
    audio = [np.zeros(int(SR * LEAD), np.float32)]
    t, words = LEAD, []
    for si, sent in enumerate(sentences(text)):
        cur = None
        sp, gap = delivery(sent, si + i)
        t0, n0 = t, len(words)
        if SARVAM:
            try:
                seg = sarvam(sent, sp)
                audio.append(seg); t += len(seg) / SR
            except Exception as e:  # noqa: BLE001  switch the rest of the video to the free voice
                print(f"  ! {e} - switching to the free Kokoro voice {KOKORO_VOICE}", flush=True)
                SARVAM = False
        for r in ([] if SARVAM else pipe(sent, speed=sp, split_pattern=None)):
            seg = r.audio.cpu().numpy() if hasattr(r.audio, "cpu") else np.asarray(r.audio, np.float32)
            for tok in r.tokens or []:
                if tok.start_ts is None:
                    continue
                if cur is None:
                    cur = {"w": "", "start": t + tok.start_ts, "end": t + tok.end_ts}
                cur["w"] += tok.text
                cur["end"] = t + (tok.end_ts or tok.start_ts)
                if tok.whitespace:
                    words.append(cur); cur = None
            audio.append(seg); t += len(seg) / SR
        if cur: words.append(cur)
        if len(words) == n0 and t > t0:
            # Kokoro gives word timings only for English. For other languages (Hindi...), spread the
            # sentence's words over its audio by length, so captions and shot cues still line up.
            ws = sent.split()
            total_chars = sum(len(w) for w in ws) or 1
            pos = t0 + 0.04
            span = max(t - t0 - 0.08, 0.1)
            for w in ws:
                d = span * len(w) / total_chars
                words.append({"w": w, "start": pos, "end": pos + d * 0.92})
                pos += d
        audio.append(np.zeros(int(SR * gap), np.float32)); t += gap
    audio[-1] = np.zeros(int(SR * TAIL), np.float32)  # last gap becomes the tail
    wav = np.concatenate(audio)
    # punctuation-only "words" (a stray quote mark) are merged into the previous word
    merged = []
    for w in words:
        if merged and not clean(w["w"]):
            merged[-1]["w"] += w["w"]; merged[-1]["end"] = w["end"]
        else:
            merged.append(w)
    words = [{"w": w["w"], "start": round(w["start"], 3), "end": round(w["end"], 3)} for w in merged]
    file = f"audio/{name}/scene-{i}.mp3"
    tmp = outdir / f"scene-{i}.wav"
    sf.write(tmp, wav, SR)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(tmp), "-ar", "44100", "-b:a", "192k", str(ROOT / "public" / file)], check=True)
    tmp.unlink()
    dur = len(wav) / SR + PAD_AFTER
    for d in s.get("dialogue", []):  # let the last speech bubble finish before the cut
        hit = next((w for w in words if d.get("cue") and clean(w["w"]).startswith(d["cue"].lower())), None)
        dur = max(dur, (d.get("at") if d.get("at") is not None else (hit["start"] if hit else 0)) + d.get("hold", 2) + 0.3)
    scenes.append({**s, "audio": file, "words": words, "duration": round(dur, 3)})
    total += dur
    print(f"scene {i + 1}: {len(wav) / SR:.1f}s, {len(words)} words", flush=True)

meta = {k: script.get(k) for k in ("title", "captions", "guide", "thumbnail")}
meta["captions"] = meta["captions"] or False
meta["guide"] = True if meta["guide"] is None else meta["guide"]
(ROOT / os.environ.get("TL_OUT", "src/timeline.json")).write_text(json.dumps({**meta, "episode": name, "voice": voice, "scenes": scenes}, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"done: {sum(x['duration'] for x in scenes) / 60:.1f} min, voice {voice}, 0 credits")
