"""
Mini Polo's music: a different set for each part of a lesson, scored to the lesson's own timeline.
  python scripts/kids_music.py src/kids_timeline.json out/kids-music.wav [seed]

Sets (all bright major keys, simple repeating 2-bar motifs, steady pulse - what keeps toddlers
listening):
  jingle     the Mini Polo brand sting "Mi-ni Po-lo!" (xylophone + claps) - start and end of every video
  calm       music-box bells, no drums, slower: for tracing letters (focus)
  playful    marimba + plucked strings + shaker: drawing objects
  bouncy     claps on 2 and 4, kick on 1 and 3, bright bells: phonics / sing-along
  celebrate  rising sparkles + claps: "Great job!"
Scene type -> set: intro=jingle then playful, trace=calm, draw=playful, phonics=bouncy, outro=celebrate+jingle.
Our own synthesis only: no samples, no third-party music.
"""
import json, sys, pathlib
import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from music import SR, NOTE, hz, add  # noqa: E402

NAMES = list(NOTE)


def env(n, attack=0.004, tau=0.3):
    t = np.arange(n) / SR
    return (np.minimum(t / attack, 1) * np.exp(-t / tau)).astype(np.float32)


def marimba(f, dur=0.5):
    n = int(dur * SR); t = np.arange(n) / SR
    return ((np.sin(2 * np.pi * f * t) + 0.22 * np.sin(2 * np.pi * 4 * f * t) * np.exp(-t / 0.05)) * env(n, tau=0.22)).astype(np.float32)


def glock(f, dur=1.2):
    n = int(dur * SR); t = np.arange(n) / SR
    s = np.sin(2 * np.pi * f * t) + 0.35 * np.sin(2 * np.pi * 2.76 * f * t) + 0.12 * np.sin(2 * np.pi * 5.4 * f * t)
    return (s * env(n, attack=0.002, tau=0.45)).astype(np.float32) * 0.8


def musicbox(f, dur=1.6):
    n = int(dur * SR); t = np.arange(n) / SR
    s = np.sin(2 * np.pi * f * t) + 0.25 * np.sin(2 * np.pi * 3 * f * t) * np.exp(-t / 0.15)
    return (s * env(n, attack=0.003, tau=0.7)).astype(np.float32) * 0.6


def pluck(f, dur=0.6):
    n = int(dur * SR); t = np.arange(n) / SR
    s = sum(np.sin(2 * np.pi * f * k * t) / k ** 1.6 for k in range(1, 6))
    return (s * env(n, attack=0.003, tau=0.18)).astype(np.float32) * 0.5


def noise(n, seed):
    return np.random.default_rng(seed).standard_normal(n).astype(np.float32)


def clap(seed=0):
    n = int(0.18 * SR)
    x = noise(n, seed)
    x = np.diff(x, prepend=0)  # brighter
    e = np.zeros(n, np.float32)
    for k, a in ((0, 1), (0.011, 0.8), (0.022, 0.6)):  # a clap is a few fast bursts
        i = int(k * SR); e[i:] += a * np.exp(-np.arange(n - i) / SR / 0.025)
    return x * e * 0.35


def kick():
    n = int(0.22 * SR); t = np.arange(n) / SR
    f = 50 + 70 * np.exp(-t / 0.03)
    return (np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.12)).astype(np.float32) * 0.9


def shaker(seed=0):
    n = int(0.07 * SR)
    x = np.diff(np.diff(noise(n, seed), prepend=0), prepend=0)
    return x * np.exp(-np.arange(n) / SR / 0.02) * 0.06


PROG = [["C", "E", "G"], ["G", "B", "D"], ["A", "C", "E"], ["F", "A", "C"]]  # I V vi IV
MOTIFS = [[0, 1, 2, 1, 0, 2, 1, 2], [2, 1, 0, 1, 2, 2, 2, 0], [0, 0, 2, 2, 1, 1, 0, 2]]  # chord-tone indices


def sh(n, k):
    return NAMES[(NOTE[n] + k) % 12]


def segment(kind, seconds, seed, key=0):
    """One scene's music, `seconds` long."""
    bpm = {"calm": 92, "playful": 116, "bouncy": 124, "celebrate": 128, "jingle": 118}[kind]
    beat = 60 / bpm
    n = int(seconds * SR) + SR
    buf = np.zeros(n, np.float32)
    motif = MOTIFS[seed % len(MOTIFS)]
    t, b = 0.0, 0
    while t < seconds:
        chord = [sh(x, key) for x in PROG[(b // 4) % 4]]
        if kind == "calm":
            if b % 2 == 0:
                add(buf, musicbox(hz(chord[motif[(b // 2) % 8]], 5)) * 0.5, t)
            if b % 4 == 0:
                add(buf, musicbox(hz(chord[0], 4), 2.4) * 0.35, t)
        else:
            if kind in ("playful", "celebrate"):
                add(buf, marimba(hz(chord[0], 3)) * 0.6, t) if b % 2 == 0 else None
                add(buf, pluck(hz(chord[1], 4)) * 0.5, t + beat / 2)
                add(buf, pluck(hz(chord[2], 4)) * 0.4, t + beat / 2)
                add(buf, shaker(b), t + beat / 2)
            if kind in ("bouncy", "celebrate", "jingle"):
                if b % 2 == 0:
                    add(buf, kick() * 0.5, t)
                else:
                    add(buf, clap(b), t)
            inst = glock if kind in ("bouncy", "jingle") else marimba
            add(buf, inst(hz(chord[motif[b % 8]], 5)) * (0.5 if kind != "playful" else 0.35), t)
            if kind == "celebrate" and b % 2:
                add(buf, glock(hz(chord[(b // 2) % 3], 6)) * 0.3, t + beat / 2)  # sparkles
        t += beat; b += 1
    buf = buf[: int(seconds * SR)]
    return buf


def jingle(key=0):
    """The Mini Polo sting: "Mi - ni   Po - lo!" (four notes, the last one held)."""
    beat = 60 / 118
    notes = [("G", 5, 0.5), ("E", 5, 0.5), ("C", 6, 0.75), ("G", 5, 1.75)]
    total = sum(x[2] for x in notes) * beat + 1.0
    buf = np.zeros(int(total * SR), np.float32)
    t = 0.0
    for name, octv, beats in notes:
        add(buf, glock(hz(sh(name, key), octv), 1.4) * 0.9, t)
        add(buf, marimba(hz(sh(name, key), octv - 2)) * 0.5, t)
        add(buf, clap(int(t * 100)), t)
        t += beats * beat
    add(buf, glock(hz(sh("C", key), 6), 1.8) * 0.5, t - 0.75 * beat)  # little shimmer on "lo!"
    return buf


SET_OF = {"intro": "playful", "trace": "calm", "draw": "playful", "phonics": "bouncy", "outro": "celebrate"}


def score(timeline, seed=0):
    scenes = timeline["scenes"]
    total = sum(s.get("duration", 3) for s in scenes)
    out = np.zeros(int((total + 1) * SR), np.float32)
    key = [0, 2, -3, 5][seed % 4]
    at, fade = 0.0, int(0.35 * SR)
    for i, s in enumerate(scenes):
        dur = s.get("duration", 3)
        seg = segment(SET_OF.get(s.get("type"), "playful"), dur + 0.35, seed + i, key)
        seg[:fade] *= np.linspace(0, 1, fade); seg[-fade:] *= np.linspace(1, 0, fade)   # crossfade between sets
        add(out, seg, at)
        at += dur
    j = jingle(key)
    add(out, j * 1.1, 0.0)                           # brand sting at the start...
    add(out, j * 1.1, max(total - len(j) / SR, 0))   # ...and at the end
    out = out[: int(total * SR)]
    out /= max(np.abs(out).max(), 1e-6)
    return np.stack([out * 0.85, out * 0.85], axis=1)


if __name__ == "__main__":
    import soundfile as sf
    tl = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
    seed = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    sf.write(sys.argv[2], score(tl, seed), SR)
    print(f"kids music: {sum(s.get('duration', 3) for s in tl['scenes']):.1f}s")
