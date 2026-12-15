"""Voice-over for the money channel: neural voice per sentence + word-exact timings.
  python scripts/tv90_voice.py spec.json out_dir      (needs edge-tts, faster-whisper, ffmpeg)
Writes out_dir/voice_raw.wav (24 kHz) and out_dir/timing.json {sent:[[start,end]..], words:[{w,start,end,sent}..], total}"""
import asyncio, json, os, re, subprocess, sys
import numpy as np, soundfile as sf
spec = json.load(open(sys.argv[1], encoding="utf-8")); out = sys.argv[2]; os.makedirs(out, exist_ok=True)
VOICE = spec.get("edge_voice", "en-GB-RyanNeural"); RATE = spec.get("edge_rate", "-6%"); PITCH = spec.get("edge_pitch", "-2Hz")
SR, LEAD, GAP = 24000, 0.55, 0.42
import edge_tts

async def one(i, text):
    p = f"{out}/s{i}.mp3"
    for attempt in range(4):
        try:
            await edge_tts.Communicate(text, VOICE, rate=RATE, pitch=PITCH).save(p); break
        except Exception as e:  # noqa: BLE001
            print("edge-tts retry", i, str(e)[:100], flush=True); await asyncio.sleep(3 + attempt * 4)
    else:
        raise SystemExit("edge-tts failed")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", p, "-ar", str(SR), "-ac", "1", f"{out}/s{i}.wav"], check=True)

async def main():
    for i, s in enumerate(spec["sentences"]):
        await one(i, s)
asyncio.run(main())
parts, sent, t = [np.zeros(int(LEAD * SR), np.float32)], [], LEAD
for i in range(len(spec["sentences"])):
    a, _ = sf.read(f"{out}/s{i}.wav", dtype="float32")
    # trim the engine's own long silences at both ends
    nz = np.where(np.abs(a) > 0.01)[0]
    a = a[max(0, nz[0] - int(0.03 * SR)): nz[-1] + int(0.08 * SR)] if len(nz) else a
    sent.append([round(t, 3), round(t + len(a) / SR, 3)]); parts += [a, np.zeros(int(GAP * SR), np.float32)]; t += len(a) / SR + GAP
total = t + 1.4
sf.write(f"{out}/voice_raw.wav", np.concatenate(parts), SR)
from faster_whisper import WhisperModel
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f"{out}/voice_raw.wav", "-ar", "16000", "-ac", "1", f"{out}/v16.wav"], check=True)
_a16, _ = sf.read(f"{out}/v16.wav", dtype="float32")
segs, _ = WhisperModel("base.en", device="cpu", compute_type="int8").transcribe(_a16, word_timestamps=True, language="en", beam_size=5)
words = []
for s in segs:
    for w in s.words:
        mid = (w.start + w.end) / 2
        k = next((i for i, (a, b) in enumerate(sent) if a - 0.2 <= mid <= b + 0.2), None)
        if k is not None and w.word.strip():
            words.append({"w": w.word.strip(), "start": round(w.start, 3), "end": round(w.end, 3), "sent": k})
import difflib
norm = lambda t: re.sub(r"[^a-z0-9]", "", t.lower())
fixed = []
for k, text in enumerate(spec["sentences"]):
    toks = text.split(); wk = [w for w in words if w["sent"] == k]
    sm = difflib.SequenceMatcher(None, [norm(x) for x in toks], [norm(w["w"]) for w in wk], autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if i2 <= i1: continue                                   # whisper heard extra words: ignore them
        if tag == "equal":
            for d in range(i2 - i1): fixed.append({"w": toks[i1 + d], "start": wk[j1 + d]["start"], "end": wk[j1 + d]["end"], "sent": k})
            continue
        if j2 > j1: t0, t1 = wk[j1]["start"], wk[j2 - 1]["end"]            # misheard words: spread the script words over the same time
        else:
            t0 = fixed[-1]["end"] if fixed and fixed[-1]["sent"] == k else sent[k][0]
            t1 = wk[j1]["start"] if j1 < len(wk) else sent[k][1]
        wt = [max(1, len(x)) for x in toks[i1:i2]]; acc = t0
        for x, q in zip(toks[i1:i2], wt):
            nxt = acc + (t1 - t0) * q / sum(wt); fixed.append({"w": x, "start": round(acc, 3), "end": round(nxt, 3), "sent": k}); acc = nxt
if fixed: words = fixed
json.dump({"sent": sent, "words": words, "total": round(total, 2)}, open(f"{out}/timing.json", "w"))
print("voice", VOICE, "sentences", sent, "words", len(words), "total", round(total, 1))
