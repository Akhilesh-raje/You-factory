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


def ambient_bed(n_samples: int) -> np.ndarray:
    """A quiet, royalty-free (procedurally generated, no licensed track needed) drone that sits
    under the whole mix so the ~0.7-0.8s gaps between narration lines are never true silence -
    measured on real renders, those gaps read as dead air and invite a swipe away on Shorts.
    Low root/fifth/octave sines with a slow detune wobble and an even slower volume "breath",
    kept far enough below the narration (~-27dB under a normalized peak) to stay subliminal."""
    t = np.arange(n_samples) / SR
    freqs = (55.0, 82.5, 110.0, 164.8)  # A1, E2, A2, E3: a simple open cinematic drone
    bed = np.zeros(n_samples, dtype=np.float32)
    for i, f in enumerate(freqs):
        detune = 1 + 0.0015 * np.sin(2 * np.pi * 0.06 * t + i * 1.7)
        bed += np.sin(2 * np.pi * f * detune * t).astype(np.float32)
    bed /= len(freqs)
    bed *= 0.6 + 0.4 * np.sin(2 * np.pi * t / 9.5 + 1.0)  # slow breathing swell
    fade = min(SR * 2, n_samples // 4)
    if fade > 0:
        bed[:fade] *= np.linspace(0, 1, fade, dtype=np.float32)
        bed[-fade:] *= np.linspace(1, 0, fade, dtype=np.float32)
    bed *= 0.045
    return np.stack([bed, bed], axis=1)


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
mix = np.zeros((total_samples, 2), dtype=np.float32)  # voice + sfx; the soundtrack is added at the end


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

# Polo's own soundtrack (scripts/music.py), ducked under the voice: louder in the pauses, quiet
# while she speaks, so the music carries the emotion without ever covering a word.
import os, sys
sys.path.insert(0, str(ROOT / "scripts"))
try:
    import music, score
    name = pathlib.Path(os.environ.get("MIX_OUT", "out/ep-audio.wav")).stem.replace("-audio", "")
    end = int(round(t * SR))
    if os.environ.get("MUSIC_ENGINE", "score") == "score":   # the composed scores picked in the auditions
        style, m = score.for_channel(os.environ.get("CHANNEL") or "main", end / SR + 0.1, music.seed_for(name))
        m = m[:end]
        print("score:", style)
    else:                                                    # the old generator, kept as a fallback
        m = music.make(end / SR, music.seed_for(name))[:end]
    mono = np.abs(mix[:end]).mean(axis=1)
    win = int(0.35 * SR)
    c = np.cumsum(np.concatenate([[0.0], mono]))
    env = (c[win:] - c[:-win]) / win
    env = np.concatenate([env, np.full(len(mono) - len(env), env[-1] if len(env) else 0.0)])
    active = np.clip(env / 0.04, 0, 1)
    k = int(0.25 * SR)  # smooth the ducking so it breathes instead of pumping
    c2 = np.cumsum(np.concatenate([[0.0], active]))
    smooth = np.concatenate([(c2[k:] - c2[:-k]) / k, np.full(k, active[-1] if len(active) else 0.0)])[: len(active)]
    gain = (0.15 - 0.10 * smooth).astype(np.float32)  # lo-fi is denser than the old score: a touch lower
    mix[:end] += m * gain[:, None]
    print(f"soundtrack: {end / SR:.1f}s, seed {music.seed_for(name)}")
except Exception as e:  # noqa: BLE001  never lose a video over the music
    print(f"soundtrack skipped ({e}); falling back to the ambient bed")
    mix += ambient_bed(len(mix))

peak = np.max(np.abs(mix))
if peak > 0.98:
    mix *= 0.98 / peak

import os
out_wav = ROOT / os.environ.get("MIX_OUT", "out/ep001-audio.wav")  # pipeline.mjs sets MIX_OUT=out/<name>-audio.wav
out_wav.parent.mkdir(parents=True, exist_ok=True)
sf.write(out_wav, mix[: int(round(t * SR))], SR)
print(f"Mixed {t:.2f}s ({t/60:.2f} min) audio -> {out_wav}")
