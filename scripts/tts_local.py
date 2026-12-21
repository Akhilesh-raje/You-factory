"""
Free, local voice-over with Kokoro (Apache-2.0, OK for monetized videos). No API key, no credits.

  .venv-tts/bin/python scripts/tts_local.py episode/<name>.json [--voice bm_lewis] [--speed 1.0]

Each scene is synthesized on its own, one sentence at a time, with a natural pause between
sentences — so nothing is ever cut out of a longer recording and no word can be clipped.
Word timings come straight from Kokoro. Output: public/audio/<name>/scene-N.mp3 + src/timeline.json.

Voices: bm_lewis, bm_george, bm_fable, bm_daniel (British male), am_michael, am_adam (US male),
bf_emma, af_heart (female). Pin a choice with "localVoice" / "localSpeed" in the script JSON.
"""
import argparse, json, os, re, subprocess, pathlib, sys, zlib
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
# "chatterbox:<lang>" = Chatterbox Multilingual (free, MIT, expressive), run in its own virtualenv
# (CHATTERBOX_PY = that venv's python). Voiced in one batch before the scenes are assembled; any group it
# could not voice falls back to the Kokoro voice in "localVoiceFallback".
CHATTER = voice.startswith("chatterbox:") and bool(os.environ.get("CHATTERBOX_PY"))
if voice.startswith("chatterbox:") and not CHATTER:
    print("CHATTERBOX_PY not set - using the free Kokoro fallback voice", flush=True)
_fb_default = "hf_alpha" if str(script.get("languageCode", "")).startswith("hi") or voice.endswith(":hi") else "af_heart"
KOKORO_VOICE = script.get("localVoiceFallback", _fb_default) if voice.startswith(("sarvam:", "chatterbox:")) else voice
_pipe = None


def pipe(text, voice=None, speed=1.0, split_pattern=None):
    global _pipe
    if _pipe is None:
        _pipe = KPipeline(lang_code=KOKORO_VOICE[0], repo_id="hexgrad/Kokoro-82M", device=_device)
    return _pipe(text, voice=KOKORO_VOICE, speed=speed, split_pattern=split_pattern)


# Spending cap: the total characters ever sent to Sarvam for this channel are counted in
# factory/state/<channel>/sarvam_usage.json; past "sarvamBudgetChars" the free voice takes over.
_CH = os.environ.get("CHANNEL") or "main"
USAGE_F = ROOT / "factory" / "state" / ("" if _CH == "main" else _CH) / "sarvam_usage.json"
BUDGET = int(script.get("sarvamBudgetChars") or 0)


def _usage():
    try:
        return json.loads(USAGE_F.read_text())["chars"]
    except Exception:  # noqa: BLE001
        return 0


def sarvam(text, pace):
    """One phrase group through Sarvam Bulbul v3 -> float32 mono at SR. Raises on any failure
    (including the spending cap being reached)."""
    import base64, io, urllib.request
    if BUDGET and _usage() + len(text) > BUDGET:
        raise RuntimeError(f"Sarvam spending cap reached ({_usage():,}/{BUDGET:,} characters)")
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
            USAGE_F.parent.mkdir(parents=True, exist_ok=True)
            USAGE_F.write_text(json.dumps({"chars": _usage() + len(text)}))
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


# --- narration engine: phrase groups, contextual pauses, silence trimming, spoken numbers ---
def phrase_groups(text, scene_i):
    """Join sentences into natural phrase groups so the voice flows across sentence ends instead of
    resetting after every full stop. A group ends early at a dramatic pause ("...") or a question.
    Returns [(group_text, pause_after_seconds, pace)]."""
    sents, out, buf = sentences(text), [], []
    def close(k):
        g = " ".join(buf).strip()
        last = buf[-1].strip()
        jitter = ((scene_i * 31 + k * 17) % 9) / 100      # 0-0.08 s, so no two gaps are identical
        end = last.rstrip("।").rstrip() + ("." if last.endswith("।") else "")
        if end.endswith(("...", "…")):
            gap, pace = 0.42 + jitter * 2, speed * 0.95    # dramatic pause 0.42-0.58 s
        elif end.endswith("?"):
            gap, pace = 0.26 + jitter, speed * 0.98
        elif end.endswith("!"):
            gap, pace = 0.18 + jitter, speed * 1.03
        elif len(g.split()) <= 5:
            gap, pace = 0.24 + jitter, speed * 0.95        # a short punchy line lands, then a beat
        else:
            gap, pace = 0.15 + jitter, speed               # ordinary sentence end: 150-230 ms
        out.append((g, gap, pace))
    for k, sent in enumerate(sents):
        buf.append(sent)
        st = sent.strip()
        chars = sum(len(b) for b in buf)
        if st.endswith(("...", "…", "?")) or len(buf) >= 3 or chars >= 240 or k == len(sents) - 1:
            close(k); buf = []
    return out


def trim(wav, keep_head=False, keep_tail=False, return_lead=False, thr=0.012, pad=0.035):
    """Cut the voice model's own leading/trailing silence (keeping ~35 ms), so the pauses we add are
    the pauses you hear - not ours plus a random amount of the model's."""
    a = np.abs(wav)
    idx = np.where(a > thr)[0]
    lead = 0.0
    if len(idx):
        p = int(pad * SR)
        s0 = 0 if keep_head else max(idx[0] - p, 0)
        s1 = len(wav) if keep_tail else min(idx[-1] + p, len(wav))
        lead = s0 / SR
        wav = wav[s0:s1]
    return (wav, lead) if return_lead else wav


_H = ("शून्य एक दो तीन चार पाँच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस बीस इक्कीस "
      "बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस तीस इकतीस बत्तीस तैंतीस चौंतीस पैंतीस छत्तीस सैंतीस "
      "अड़तीस उनतालीस चालीस इकतालीस बयालीस तैंतालीस चवालीस पैंतालीस छियालीस सैंतालीस अड़तालीस उनचास पचास इक्यावन "
      "बावन तिरपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ साठ इकसठ बासठ तिरसठ चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर "
      "सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर पचहत्तर छिहत्तर सतहत्तर अठहत्तर उन्यासी अस्सी इक्यासी बयासी तिरासी "
      "चौरासी पचासी छियासी सत्तासी अट्ठासी नवासी नब्बे इक्यानवे बानवे तिरानवे चौरानवे पचानवे छियानवे सत्तानवे "
      "अट्ठानवे निन्यानवे").split()
assert len(_H) == 100


def hindi_number(n):
    if n < 100:
        return _H[n]
    for size, word in ((10**7, "करोड़"), (10**5, "लाख"), (1000, "हज़ार"), (100, "सौ")):
        if n >= size:
            head, rest = divmod(n, size)
            return (hindi_number(head) + " " + word + (" " + hindi_number(rest) if rest else "")).strip()
    return str(n)


def hindi_year(n):
    if 1100 <= n <= 1999:
        return _H[n // 100] + " सौ" + (" " + _H[n % 100] if n % 100 else "")
    return hindi_number(n)


def speakable(text):
    """Text as it should be SPOKEN (the captions keep the original). For Hindi: numbers become words,
    years read the Indian way (1857 -> अठारह सौ सत्तावन), % -> प्रतिशत, so numbers flow into the
    sentence instead of being read as isolated digit blocks."""
    if not str(script.get("languageCode", "")).startswith("hi"):
        return text
    try:  # the fuller normaliser (ordinals, units, money, lakh/crore, Devanagari digits)
        sys.path.insert(0, str(ROOT / "scripts"))
        from hindi_norm import speak_hi
        return speak_hi(text)
    except Exception:  # noqa: BLE001
        pass
    def num(m):
        raw = m.group(0)
        if "." in raw:
            a, b = raw.replace(",", "").split(".", 1)
            return hindi_number(int(a)) + " दशमलव " + " ".join(_H[int(d)] for d in b)
        v = int(raw.replace(",", ""))
        if "," not in raw and len(raw) == 4 and 1000 <= v <= 2099:
            return hindi_year(v)
        return hindi_number(v) if v < 10**9 else raw
    text = re.sub(r"(?<![\w.])\d{1,3}(?:,\d{2,3})+(?:\.\d+)?|(?<![\w.])\d+(?:\.\d+)?", num, text)
    return text.replace("%", " प्रतिशत")

CB_DIR = outdir / "cb"


def cb_key(text):
    return f"{zlib.crc32(text.encode('utf-8')):08x}"


if CHATTER:
    try:
        jobs, seen = [], set()
        for i, s in enumerate(script["scenes"]):
            text = (s.get("narration") or "").strip()
            for group, _g, _sp in (phrase_groups(text, i) if text else []):
                sp_ = speakable(group); k = cb_key(sp_)
                if k not in seen:
                    seen.add(k); jobs.append({"key": k, "text": sp_, "lang": voice.split(":", 1)[1] or "hi"})
        CB_DIR.mkdir(parents=True, exist_ok=True)
        ref = ROOT / str(script.get("voiceReference") or f"channels/{_CH}/voice_ref.wav")
        if not ref.exists():  # the reference timbre: our own Kokoro voice, never a real person
            ref_text = script.get("voiceReferenceText") or "राजस्थान के जैसलमेर में एक गांव है जिसका नाम है कुलधरा। आज हम उसका राज़ जानेंगे।"
            ref_wav = np.concatenate([np.asarray(r.audio, np.float32) if not hasattr(r.audio, "cpu") else r.audio.cpu().numpy()
                                      for r in pipe(ref_text, speed=1.0, split_pattern=None)])
            ref = CB_DIR / "ref.wav"; sf.write(ref, ref_wav, SR)
        (CB_DIR / "jobs.json").write_text(json.dumps(jobs, ensure_ascii=False), encoding="utf-8")
        subprocess.run([os.environ["CHATTERBOX_PY"], str(ROOT / "scripts" / "tts_chatterbox.py"), str(CB_DIR / "jobs.json"), str(CB_DIR), str(ref)],
                       check=True, timeout=int(os.environ.get("CHATTERBOX_TIMEOUT", 3 * 3600)),
                       env={**os.environ, **({"HF_HOME": os.environ["CB_HF_HOME"]} if os.environ.get("CB_HF_HOME") else {})})
    except Exception as e:  # noqa: BLE001  never lose a video over the voice
        print(f"  ! Chatterbox batch failed ({str(e)[:200]}) - groups without audio use Kokoro {KOKORO_VOICE}", flush=True)


def cb_audio(spoken):
    if not CHATTER:
        return None
    f = CB_DIR / f"{cb_key(spoken)}.wav"
    if not f.exists():
        return None
    wav, sr = sf.read(f, dtype="float32")
    if wav.ndim > 1:
        wav = wav.mean(axis=1)
    if sr != SR:
        x = np.linspace(0, len(wav) - 1, int(len(wav) * SR / sr))
        wav = np.interp(x, np.arange(len(wav)), wav).astype(np.float32)
    return wav


scenes, total = [], 0.0
for i, s in enumerate(script["scenes"]):
    text = (s.get("narration") or "").strip()
    if not text:
        scenes.append({**s, "audio": None, "words": [], "duration": s.get("hold", 3)})
        continue
    audio = [np.zeros(int(SR * LEAD), np.float32)]
    t, words = LEAD, []
    for si, (group, gap, sp) in enumerate(phrase_groups(text, i)):
        cur = None
        t0, n0 = t, len(words)
        spoken = speakable(group)  # numbers -> words etc., for the voice only (captions keep the digits)
        cbw = cb_audio(spoken)
        if cbw is not None:
            seg = trim(cbw); audio.append(seg); t += len(seg) / SR
        elif SARVAM:
            try:
                seg = trim(sarvam(spoken, sp))
                audio.append(seg); t += len(seg) / SR
            except Exception as e:  # noqa: BLE001  switch the rest of the video to the free voice
                print(f"  ! {e} - switching to the free Kokoro voice {KOKORO_VOICE}", flush=True)
                SARVAM = False
        if not SARVAM and cbw is None:
            if str(script.get("languageCode", "")).startswith("hi"):
                # owner's rule (14 Dec): Hindi is only ever spoken by the Hindi voice. The free Kokoro voice
                # sounds like a foreigner reading Hindi - better no video than that one.
                sys.exit("Hindi voice unavailable - stopping instead of using the foreign-accented backup voice")
            parts = [r for r in pipe(spoken, speed=sp, split_pattern=None)]
            for k, r in enumerate(parts):
                seg = r.audio.cpu().numpy() if hasattr(r.audio, "cpu") else np.asarray(r.audio, np.float32)
                lead = 0.0
                if k == 0 or k == len(parts) - 1:  # trim the model's own silence at the group's edges
                    seg, lead = trim(seg, keep_head=(k != 0), keep_tail=(k != len(parts) - 1), return_lead=True)
                for tok in (r.tokens or []) if spoken == group else []:  # token timings only when text is unchanged
                    if tok.start_ts is None:
                        continue
                    if cur is None:
                        cur = {"w": "", "start": t + tok.start_ts - lead, "end": t + tok.end_ts - lead}
                    cur["w"] += tok.text
                    cur["end"] = t + (tok.end_ts or tok.start_ts) - lead
                    if tok.whitespace:
                        words.append(cur); cur = None
                audio.append(seg); t += len(seg) / SR
        if cur: words.append(cur)
        if len(words) == n0 and t > t0:
            # No word timings (Sarvam, Hindi, or text the voice got in spoken form): spread the
            # group's ORIGINAL words over its audio, giving punctuation extra time for the pause it gets.
            ws = group.split()
            weight = [len(w) + (5 if w.endswith(("...", "…")) else 3 if w.endswith((".", "।", "?", "!")) else 1 if w.endswith((",", ";", ":", "—")) else 0) for w in ws]
            total_w = sum(weight) or 1
            pos = t0 + 0.03
            span = max(t - t0 - 0.06, 0.1)
            for w, wt in zip(ws, weight):
                d = span * wt / total_w
                words.append({"w": w, "start": pos, "end": pos + d * (len(w) / wt if wt else 1) * 0.95})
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
