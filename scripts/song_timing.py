"""
Listen to a sung song and write the timing the animation follows.
  python scripts/song_timing.py <song.mp3> <song.json> <out_timing.json>
-> {"beats": [s...], "bpm": x, "words": [{"w","start","end"}...], "lines": [{"text","start","end"}...], "duration": s}
Beats: librosa beat tracker. Words: faster-whisper word timestamps. Lines: the KNOWN lyric lines (from the
song json) placed on the sung audio by matching their words in order, so on-screen lyrics are always correct.
"""
import json, re, sys
import numpy as np, librosa
from faster_whisper import WhisperModel

audio, song_f, out_f = sys.argv[1:4]
song = json.load(open(song_f, encoding="utf-8"))
y, sr = librosa.load(audio, sr=22050, mono=True)
dur = len(y) / sr
tempo, beats = librosa.beat.beat_track(y=y, sr=sr, units="time", start_bpm=song.get("bpm", 120))
tempo = float(np.atleast_1d(tempo)[0])
m = WhisperModel("small.en", device="cpu", compute_type="int8")
segs, _ = m.transcribe(audio, language="en", word_timestamps=True, beam_size=5, vad_filter=False)
words = [{"w": re.sub(r"[^a-z']", "", w.word.lower()), "start": round(w.start, 2), "end": round(w.end, 2)}
         for s in segs for w in (s.words or []) if re.sub(r"[^a-z']", "", w.word.lower())]
print(f"{len(beats)} beats at ~{tempo:.0f} bpm, {len(words)} sung words heard")

# known lines, in order, matched onto the heard words
lines = []
for raw in song["lyrics"].splitlines():
    raw = raw.strip()
    if raw and not raw.startswith("["):
        lines.append({"text": raw, "key": [re.sub(r"[^a-z']", "", t.lower()) for t in raw.split() if re.sub(r"[^a-z']", "", t.lower())]})
pos, placed = 0, []
for ln in lines:
    best = None
    for i in range(pos, min(len(words), pos + 40)):
        hits = sum(1 for k, t in enumerate(ln["key"][:4]) if i + k < len(words) and words[i + k]["w"] == t)
        if hits >= min(2, len(ln["key"])) and (best is None or hits > best[1]):
            best = (i, hits)
            if hits >= 3:
                break
    if best:
        i = best[0]
        placed.append({"text": ln["text"], "start": words[i]["start"], "i": i})
        pos = i + max(1, len(ln["key"]) - 1)
# lines the ear missed: spread them between the heard neighbours, by word count
by_text = {}
for p in placed:
    by_text.setdefault(p["text"], []).append(p)
full, j = [], 0
for ln in lines:
    if j < len(placed) and placed[j]["text"] == ln["text"]:
        full.append(dict(placed[j])); j += 1
    else:
        full.append({"text": ln["text"], "start": None, "i": None})
starts = [f["start"] for f in full]
for k, f in enumerate(full):
    if f["start"] is None:
        a = next((q for q in range(k - 1, -1, -1) if starts[q] is not None), None)
        b = next((q for q in range(k + 1, len(full)) if starts[q] is not None), None)
        t_a = starts[a] if a is not None else 0.5
        t_b = starts[b] if b is not None else dur - 2
        n_a = a if a is not None else -1
        n_b = b if b is not None else len(full)
        f["start"] = round(t_a + (t_b - t_a) * (k - n_a) / (n_b - n_a), 2)
        f["i"] = None
placed = full
for k, p in enumerate(placed):
    nxt = placed[k + 1]["start"] if k + 1 < len(placed) else dur
    last_word_end = words[min(len(words) - 1, p["i"] + 12)]["end"] if p["i"] is not None and words else nxt
    p["end"] = round(min(nxt - 0.05, max(p["start"] + 1.2, min(last_word_end, nxt))), 2)
    p.pop("i")
print(f"{len(placed)}/{len(lines)} lyric lines placed")
json.dump({"bpm": tempo, "beats": [round(float(b), 3) for b in beats], "words": words, "lines": placed, "duration": round(dur, 2)},
          open(out_f, "w"), indent=1)
