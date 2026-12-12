"""
Polo's own soundtrack, generated from scratch (no licensed music, no copyright claims, ever).

  python scripts/music.py <out.wav> <seconds> [seed]

Same identity every video, different every time:
  - the POLO SIGNATURE: a 4-note rising motif (A-C-E-A) on a soft bell, at the start and the very end
  - warm string-like pads on a cinematic minor progression, chosen per video from a small set
  - a gentle piano-like arpeggio that enters after the intro and drops out for the outro
  - a soft low root note underneath
Music is mastered to peak ~1.0; the caller sets the level and ducks it under the voice.
"""
import os, sys, zlib
import numpy as np

SR = 48000
A4 = 440.0
NOTE = {n: i for i, n in enumerate(["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"])}

# minor-key cinematic progressions (chords as note names, root first); the key is shifted per video
PROGRESSIONS = [
    [["A", "C", "E"], ["F", "A", "C"], ["C", "E", "G"], ["G", "B", "D"]],   # i  VI III VII  (epic, hopeful)
    [["A", "C", "E"], ["D", "F", "A"], ["F", "A", "C"], ["E", "G#", "B"]],  # i  iv VI  V    (dramatic)
    [["A", "C", "E"], ["F", "A", "C"], ["D", "F", "A"], ["E", "G#", "B"]],  # i  VI iv  V    (mysterious)
    [["A", "C", "E"], ["G", "B", "D"], ["F", "A", "C"], ["G", "B", "D"]],   # i VII VI VII   (adventure)
]


# bright major-key progressions for the kids channel (mood="happy")
HAPPY = [
    [["C", "E", "G"], ["G", "B", "D"], ["A", "C", "E"], ["F", "A", "C"]],   # I  V  vi IV
    [["C", "E", "G"], ["F", "A", "C"], ["G", "B", "D"], ["C", "E", "G"]],   # I  IV V  I
    [["F", "A", "C"], ["G", "B", "D"], ["C", "E", "G"], ["A", "C", "E"]],   # IV V  I  vi
]


def hz(name, octave):
    return A4 * 2 ** ((NOTE[name] - 9) / 12 + (octave - 4))


def tone(f, n, harmonics=6, rolloff=1.8, detune=0.0):
    t = np.arange(n) / SR
    out = np.zeros(n, np.float32)
    for k in range(1, harmonics + 1):
        for d in ((-detune, detune) if detune else (0.0,)):
            out += (np.sin(2 * np.pi * f * k * (1 + d) * t) / k ** rolloff).astype(np.float32)
    return out / (harmonics * (2 if detune else 1)) * 2


def pluck(f, dur=1.4, bright=5):
    n = int(dur * SR)
    t = np.arange(n) / SR
    env = np.minimum(t / 0.004, 1) * np.exp(-t * 3.2)
    return tone(f, n, harmonics=bright, rolloff=2.2) * env.astype(np.float32)


def bell(f, dur=2.6):
    n = int(dur * SR)
    t = np.arange(n) / SR
    env = (np.minimum(t / 0.003, 1) * np.exp(-t * 1.6)).astype(np.float32)
    # bell-like: a few slightly inharmonic partials
    s = sum(np.sin(2 * np.pi * f * r * t) * a for r, a in ((1, 1), (2.01, 0.45), (3.02, 0.2), (4.2, 0.12)))
    return (s * env).astype(np.float32)


def add(buf, x, at):
    i = int(at * SR)
    j = min(len(buf), i + len(x))
    if j > i:
        buf[i:j] += x[: j - i]


def space(x, taps=((0.19, 0.32), (0.31, 0.22), (0.47, 0.14), (0.71, 0.08))):
    """Cheap 'room': a few decaying echoes, so dry synth tones stop sounding like a test signal."""
    out = x.copy()
    for d, g in taps:
        k = int(d * SR)
        out[k:] += x[:-k] * g
    return out


def signature(buf, at, octave=5, vol=0.55, shift=0, notes=(("A", 0), ("C", 1), ("E", 1), ("A", 1))):
    for i, (n, o) in enumerate(notes):
        name = list(NOTE)[(NOTE[n] + shift) % 12]
        add(buf, bell(hz(name, octave + o)) * vol, at + i * 0.21)


def make(seconds, seed=0, mood="cinematic"):
    if mood == "lofi":
        return _lofi(seconds, seed)
    rng = np.random.default_rng(seed)
    happy = mood == "happy"
    prog = (HAPPY if happy else PROGRESSIONS)[seed % len(HAPPY if happy else PROGRESSIONS)]
    shift = int(rng.choice([0, 2, -2, 3, -3]))  # key per video, within a pleasant range
    bpm = float(rng.choice([104, 108, 112]) if happy else rng.choice([72, 76, 80, 84]))
    bar = 4 * 60 / bpm
    n = int(seconds * SR) + SR
    pad, arp, bass, sig = (np.zeros(n, np.float32) for _ in range(4))
    names = list(NOTE)
    sh = lambda nm: names[(NOTE[nm] + shift) % 12]
    intro, outro = min(6.0, seconds * 0.15), max(seconds - 8.0, seconds * 0.8)

    t, b = 0.0, 0
    while t < seconds:
        chord = [sh(x) for x in prog[b % len(prog)]]
        m = int((bar + 1.2) * SR)  # overlap into the next bar for smooth crossfades
        env = np.ones(m, np.float32)
        a = int(1.1 * SR)
        env[:a] = np.linspace(0, 1, a) ** 2
        env[-a:] = np.linspace(1, 0, a) ** 2
        for i, nm in enumerate(chord):
            add(pad, tone(hz(nm, 3 if i == 0 else 4), m, harmonics=7, detune=0.0025) * env * 0.33, t)
        add(bass, tone(hz(chord[0], 2), m, harmonics=2) * env * 0.5, t)
        if intro <= t < outro:  # arpeggio: root-3rd-5th-octave-5th-3rd..., eighth notes
            pattern = [(chord[0], 4), (chord[1], 4), (chord[2], 4), (chord[0], 5), (chord[2], 4), (chord[1], 4), (chord[2], 4), (chord[0], 5)]
            step = bar / 8
            for k, (nm, o) in enumerate(pattern):
                add(arp, pluck(hz(nm, o)) * (0.22 + 0.06 * (k % 2 == 0)), t + k * step)
        t += bar
        b += 1

    motif = (("C", 0), ("E", 0), ("G", 0), ("C", 1)) if happy else (("A", 0), ("C", 1), ("E", 1), ("A", 1))
    signature(sig, 0.25, shift=shift, notes=motif)
    signature(sig, max(seconds - 3.2, 0.5), shift=shift, vol=0.45, notes=motif)
    mix = space(pad) * 0.9 + space(arp) * 0.8 + bass * 0.55 + space(sig, ((0.23, 0.4), (0.46, 0.25), (0.69, 0.14))) * 0.9
    # gentle swell in and out
    f_in, f_out = int(1.5 * SR), int(3.0 * SR)
    mix[:f_in] *= np.linspace(0, 1, f_in)
    end = int(seconds * SR)
    mix = mix[:end]
    mix[-f_out:] *= np.linspace(1, 0, min(f_out, len(mix)))
    mix /= max(np.abs(mix).max(), 1e-6)
    # slight stereo width: pad/arp drift between channels
    t_ = np.arange(len(mix)) / SR
    pan = (0.5 + 0.12 * np.sin(2 * np.pi * 0.05 * t_)).astype(np.float32)
    return np.stack([mix * (1 - pan) * 2 * 0.7, mix * pan * 2 * 0.7], axis=1).astype(np.float32)


# ---------------------------------------------------------------- lo-fi (default for Polo / Polo Hindi)
LOFI = [  # jazzy 7th chords: (root, [chord tones as semitones above C4])
    [("D", [2, 5, 9, 12]), ("G", [7, 11, 14, 17]), ("C", [0, 4, 7, 11]), ("A", [9, 12, 16, 19])],      # ii V I vi
    [("F", [5, 9, 12, 16]), ("E", [4, 7, 11, 14]), ("A", [9, 12, 16, 19]), ("D", [2, 5, 9, 12])],      # IV iii vi ii
    [("C", [0, 4, 7, 11]), ("A", [9, 12, 16, 19]), ("F", [5, 9, 12, 16]), ("G", [7, 11, 14, 17])],     # I vi IV V
]


def _rhodes(f, dur):
    n = int(dur * SR); t = np.arange(n) / SR
    tine = np.sin(2 * np.pi * f * t) + 0.32 * np.sin(2 * np.pi * 2 * f * t) * np.exp(-t / 0.6) + 0.08 * np.sin(2 * np.pi * 7.1 * f * t) * np.exp(-t / 0.08)
    trem = 1 + 0.12 * np.sin(2 * np.pi * 4.2 * t)
    e = np.minimum(t / 0.012, 1) * np.exp(-t / 2.2)
    return (tine * trem * e).astype(np.float32)


def _lofi(seconds, seed, binaural=True):
    rng = np.random.default_rng(seed)
    prog = LOFI[seed % len(LOFI)]
    shift = int(rng.choice([0, 2, -2, 3, -1]))
    bpm = float(rng.choice([70, 72, 75, 78]))
    beat, swing = 60 / bpm, 0.11
    n = int(seconds * SR) + SR
    keys, drums, bass, bell = (np.zeros(n, np.float32) for _ in range(4))
    t, b = 0.0, 0
    pent = [0, 2, 4, 7, 9]
    while t < seconds:
        root, tones = prog[(b // 4) % 4]
        if b % 4 == 0:  # chord every bar, gently rolled
            for k, st in enumerate(tones):
                add(keys, _rhodes(A4 * 2 ** ((st + shift - 9) / 12 - 1 + 1), beat * 4.5) * 0.22, t + k * 0.018)
            rf = A4 * 2 ** ((NOTE[root] + shift - 9) / 12 - 2)
            add(bass, tone(rf, int(beat * 3.6 * SR), harmonics=2) * np.exp(-np.arange(int(beat * 3.6 * SR)) / SR / 1.6).astype(np.float32) * 0.5, t)
        if b % 2 == 0:   # soft kick on 1 and 3
            m = int(0.25 * SR); tt = np.arange(m) / SR
            add(drums, (np.sin(2 * np.pi * np.cumsum(45 + 55 * np.exp(-tt / 0.04)) / SR) * np.exp(-tt / 0.16)).astype(np.float32) * 0.45, t)
        else:            # brushed snare on 2 and 4
            m = int(0.22 * SR); x = rng.standard_normal(m).astype(np.float32)
            x = np.convolve(x, np.ones(6) / 6, "same")
            add(drums, x * np.exp(-np.arange(m) / SR / 0.07) * 0.13, t)
        for h in (0.5,):  # swung, quiet hat
            m = int(0.04 * SR); x = np.diff(rng.standard_normal(m + 1)).astype(np.float32)
            add(drums, x * np.exp(-np.arange(m) / SR / 0.012) * 0.035, t + beat * (h + swing))
        if rng.random() < 0.18:  # an occasional music-box note
            add(bell, _rhodes(A4 * 2 ** ((pent[rng.integers(5)] + shift + 3) / 12 + 0.25), 2.0) * 0.12, t + beat * 0.5)
        t += beat; b += 1
    mono = keys + bass + drums + space(bell)
    crackle = (rng.random(n) < 0.0009).astype(np.float32) * rng.standard_normal(n).astype(np.float32) * 0.05
    hiss = np.convolve(rng.standard_normal(n).astype(np.float32), np.ones(40) / 40, "same") * 0.012
    mono = (mono + crackle + hiss)[: int(seconds * SR)]
    f_in, f_out = int(2.0 * SR), int(3.0 * SR)
    mono[:f_in] *= np.linspace(0, 1, f_in); mono[-f_out:] *= np.linspace(1, 0, min(f_out, len(mono)))
    mono /= max(np.abs(mono).max(), 1e-6)
    L, R = mono * 0.8, mono * 0.8
    if binaural:  # very quiet alpha binaural layer (10 Hz): only headphones "hear" the beat; speakers just a soft tone
        tt = np.arange(len(mono)) / SR
        lvl = 0.035 * np.minimum(1, np.minimum(tt / 6, (tt[-1] - tt) / 6 + 1e-9))
        L = L + (np.sin(2 * np.pi * 180 * tt) * lvl).astype(np.float32)
        R = R + (np.sin(2 * np.pi * 190 * tt) * lvl).astype(np.float32)
    return np.stack([L, R], axis=1).astype(np.float32)


def seed_for(name):
    return zlib.crc32(name.encode()) & 0xFFFF


if __name__ == "__main__":
    import soundfile as sf
    out, secs = sys.argv[1], float(sys.argv[2])
    seed = int(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3].isdigit() else seed_for(sys.argv[3] if len(sys.argv) > 3 else out)
    mood = sys.argv[4] if len(sys.argv) > 4 else os.environ.get("MUSIC_MOOD", "cinematic")
    sf.write(out, make(secs, seed, mood), SR)
    print(f"music: {secs:.1f}s -> {out}")
