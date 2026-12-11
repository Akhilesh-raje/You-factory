"""
Pre-mixes all scene narration MP3s and SFX (whoosh, pop, hit) from src/timeline.json
into a single 48kHz stereo WAV (MIX_OUT, default out/ep001-audio.wav) so Remotion can render with --muted
and never hit multi-track ffmpeg temp-dir limits on long videos.
"""
import json, pathlib, subprocess
import numpy as np
import soundfile as sf

ROOT = pathlib.Path(__file__).resolve().parent.parent
tl = json.loads((ROOT / "src/timeline.json").read_text(encoding="utf-8"))
SR = 48000
FPS = 24


def load_audio(rel_path: str) -> np.ndarray:
    p = ROOT / "public" / rel_path
    tmp = ROOT / "out" / f".tmp_{p.stem}.wav"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", str(p), "-ar", str(SR), "-ac", "2", str(tmp)],
        check=True,
    )
    data, _ = sf.read(tmp, dtype="float32")
    tmp.unlink()
    if data.ndim == 1:
        data = np.stack([data, data], axis=1)
    return data


sfx_whoosh = load_audio("sfx/whoosh.wav")
sfx_pop = load_audio("sfx/pop.wav")
sfx_hit = load_audio("sfx/hit.wav")


def cue_time(words, cue, default=-1.0):
    if not cue:
        return default
    c = cue.lower()
    for w in words:
        clean = "".join(ch for ch in w["w"].lower() if ch.isalnum() or ch == "'")
        if clean.startswith(c):
            return w["start"]
    return default


total_frames = sum(round(s["duration"] * FPS) for s in tl["scenes"])
total_samples = int(total_frames / FPS * SR) + SR
mix = np.zeros((total_samples, 2), dtype=np.float32)


def add(buf: np.ndarray, start_sec: float, vol: float = 1.0):
    idx = max(0, int(round(start_sec * SR)))
    end = min(len(mix), idx + len(buf))
    if end > idx:
        mix[idx:end] += buf[: end - idx] * vol


t = 0.0
for idx, s in enumerate(tl["scenes"]):
    dur_frames = round(s["duration"] * FPS)
    dur = dur_frames / FPS
    if s.get("audio"):
        add(load_audio(s["audio"]), t, 1.0)
    if s.get("type") == "title":
        add(sfx_hit, t, 0.45)
    elif idx > 0:
        add(sfx_whoosh, t, 0.20)

    words = s.get("words", [])
    shots = s.get("shots", [])
    for sh in shots:
        st = sh.get("at")
        if st is None:
            st = cue_time(words, sh.get("cue"), -1.0)
        if st >= 0:
            add(sfx_whoosh, t + st, 0.16)
            for lbl in sh.get("labels", []):
                la = lbl.get("at")
                if la is None:
                    la = cue_time([w for w in words if w["start"] >= st], lbl.get("cue"), -1.0)
                if la >= 0:
                    add(sfx_pop, t + st + la, 0.22)
    t += dur

peak = np.max(np.abs(mix))
if peak > 0.98:
    mix *= 0.98 / peak

import os
out_wav = ROOT / os.environ.get("MIX_OUT", "out/ep001-audio.wav")  # pipeline.mjs sets MIX_OUT=out/<name>-audio.wav
out_wav.parent.mkdir(parents=True, exist_ok=True)
sf.write(out_wav, mix[: int(round(t * SR))], SR)
print(f"Mixed {t:.2f}s ({t/60:.2f} min) audio -> {out_wav}")
