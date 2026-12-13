"""
POLO score prototypes: composed, evolving cinematic music (no loops, no bells/pings, no binaural wobble).
  python scripts/score.py <style> <seconds> <out.wav> [seed]
styles:
  deep        A. Deep cinematic ambient: warm low drone, slow evolving pads, air, sparse low piano
  orchestral  B. Organic orchestral ambient: string ensemble (cello, violas, violins), sparse piano
  hybrid      C. Atmospheric hybrid: pads + a soft, humanised hand-drum heartbeat + low harp
  hindi       Polo Hindi identity: tanpura drone + warm pads + bansuri-like flute phrases (Raag Bhupali)
Every piece follows one arc: intro (atmosphere) -> development (gentle movement) -> revelation
(anticipation, more depth) -> ending (resolves on the home chord). Space is a natural stereo room
(decorrelated reverb), nothing moves or pulses.
"""
import sys
import numpy as np
from scipy.signal import fftconvolve, butter, sosfilt

SR = 48000


def hz(semi_from_a4):
    return 440.0 * 2 ** (semi_from_a4 / 12)


def note(name_oct):  # "D3" -> semitones from A4
    names = {"C": -9, "C#": -8, "Db": -8, "D": -7, "D#": -6, "Eb": -6, "E": -5, "F": -4, "F#": -3, "Gb": -3,
             "G": -2, "G#": -1, "Ab": -1, "A": 0, "A#": 1, "Bb": 1, "B": 2}
    n, o = name_oct[:-1], int(name_oct[-1])
    return names[n] + (o - 4) * 12


def lp(x, f, order=2):
    return sosfilt(butter(order, f, "low", fs=SR, output="sos"), x, axis=0)


def hp(x, f, order=2):
    return sosfilt(butter(order, f, "high", fs=SR, output="sos"), x, axis=0)


def env_ar(n, a, r, sustain_shape=None):
    t = np.arange(n) / SR
    e = np.minimum(1, t / max(a, 1e-3))
    tail = np.clip((n / SR - t) / max(r, 1e-3), 0, 1)
    e = e * tail
    return (np.sin(e * np.pi / 2) ** 2).astype(np.float32)  # smooth, no clicks


class Score:
    def __init__(self, seconds, seed):
        self.n = int(seconds * SR)
        self.L = np.zeros(self.n, np.float32)
        self.R = np.zeros(self.n, np.float32)
        self.rng = np.random.default_rng(seed)
        self.sec = seconds

    def put(self, sig, start, pan=0.0, gain=1.0):
        i = int(start * SR)
        if i >= self.n or i + len(sig) <= 0:
            return
        if i < 0:
            sig, i = sig[-i:], 0
        s = sig[: self.n - i] * gain
        l, r = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
        self.L[i:i + len(s)] += s * l
        self.R[i:i + len(s)] += s * r

    # ---------- instruments ----------
    def pad(self, f, start, dur, gain=1.0, bright=1.0, pan=0.0, voices=3):
        n = int(dur * SR); t = np.arange(n) / SR
        out = np.zeros(n, np.float32)
        for v in range(voices):
            det = 2 ** ((v - (voices - 1) / 2) * 0.05 / 12)  # +-5 cents
            ph = self.rng.random(8) * 6.28
            for h in range(1, 7):
                a = (1 / h ** 1.8) * (bright ** (h - 1))
                # each harmonic breathes very slowly (warmth, not wobble)
                br = 1 + 0.15 * np.sin(2 * np.pi * (0.05 + 0.02 * h) * t + ph[h])
                out += (a * br * np.sin(2 * np.pi * f * det * h * t + ph[h])).astype(np.float32)
        out *= env_ar(n, min(3.5, dur * 0.4), min(4.0, dur * 0.5)) / voices
        self.put(out, start, pan, gain)

    def drone(self, f, start, dur, gain=1.0):
        n = int(dur * SR); t = np.arange(n) / SR
        x = np.zeros(n, np.float32)
        for h, a in ((1, 1), (2, 0.45), (3, 0.18), (4, 0.08)):
            x += a * np.sin(2 * np.pi * f * h * t + self.rng.random() * 6)
        sub = 0.6 * np.sin(2 * np.pi * f / 2 * t)
        x = (x + sub) * (1 + 0.1 * np.sin(2 * np.pi * 0.07 * t))
        self.put(x * env_ar(n, 5, 6), start, 0.0, gain)

    def air(self, start, dur, gain=1.0, center=900):
        n = int(dur * SR); t = np.arange(n) / SR
        for pan in (-0.6, 0.6):
            w = self.rng.standard_normal(n).astype(np.float32)
            w = lp(hp(w, center * 0.5), center * 1.6, 2)
            w *= (0.6 + 0.4 * np.sin(2 * np.pi * 0.04 * t + self.rng.random() * 6))
            self.put(w * env_ar(n, 6, 6), start, pan, gain)

    def piano(self, f, start, vel=0.5, dur=6.0, pan=0.0):
        n = int(dur * SR); t = np.arange(n) / SR
        x = np.zeros(n, np.float32)
        B = 0.0003
        for h in range(1, 9):
            fh = f * h * np.sqrt(1 + B * h * h)
            if fh > 4000:
                break
            a = vel ** (0.5 + h * 0.15) / h ** 1.3
            x += a * np.sin(2 * np.pi * fh * t) * np.exp(-t * (0.35 + 0.45 * h))
        x *= np.minimum(1, t / 0.006)  # felt hammer: soft onset
        x[-int(0.3 * SR):] *= np.linspace(1, 0, int(0.3 * SR))
        self.put(lp(x, 2200), start, pan, 0.5)

    def strings(self, f, start, dur, gain=1.0, pan=0.0, voices=5, cutoff=2500):
        n = int(dur * SR); t = np.arange(n) / SR
        out = np.zeros(n, np.float32)
        vib_in = np.clip((t - 0.8) / 1.5, 0, 1)
        for v in range(voices):
            det = 2 ** ((v - (voices - 1) / 2) * 0.07 / 12)
            vib = 1 + 0.0022 * vib_in * np.sin(2 * np.pi * (5.0 + 0.3 * v) * t + self.rng.random() * 6)
            phase = 2 * np.pi * np.cumsum(f * det * vib) / SR
            for h in range(1, 13):
                if f * h > cutoff * 1.5:
                    break
                out += (np.sin(h * phase + v) / h ** 1.15).astype(np.float32)
        out = lp(out / voices, cutoff, 2)
        bow = 1 + 0.08 * np.sin(2 * np.pi * 0.13 * t + self.rng.random() * 6)
        self.put(out * bow * env_ar(n, min(1.6, dur * 0.3), min(2.5, dur * 0.4)), start, pan, gain)

    def harp(self, f, start, vel=0.5, pan=0.0):
        n = int(3.5 * SR); t = np.arange(n) / SR
        x = np.zeros(n, np.float32)
        for h in range(1, 7):
            x += (vel / h ** 1.6) * np.sin(2 * np.pi * f * h * t) * np.exp(-t * (0.9 + 0.7 * h))
        x *= np.minimum(1, t / 0.004)
        self.put(lp(x, 1800), start, pan, 0.55)

    def handdrum(self, start, vel=0.5, low=True):
        n = int(0.6 * SR); t = np.arange(n) / SR
        f0 = 62 if low else 95
        body = np.sin(2 * np.pi * np.cumsum(f0 + 30 * np.exp(-t / 0.03)) / SR) * np.exp(-t / (0.22 if low else 0.14))
        skin = lp(self.rng.standard_normal(n), 900) * np.exp(-t / 0.02) * 0.25
        x = (body + skin) * vel * np.minimum(1, t / 0.003)
        self.put(x.astype(np.float32), start, 0.05 if low else -0.15, 0.8)

    def tanpura(self, f_sa, start, dur, gain=1.0):
        # Pa - Sa' - Sa' - Sa (low), plucked in a slow cycle; jawari = harmonics that bloom then fade
        strings_ = [f_sa * 0.75, f_sa, f_sa, f_sa / 2]
        period = 4.4
        t0 = start
        while t0 < start + dur - 1:
            for k, fs in enumerate(strings_):
                n = int(5.5 * SR); t = np.arange(n) / SR
                x = np.zeros(n, np.float32)
                for h in range(1, 16):
                    bloom = np.exp(-((t - 0.25 * h / 6) ** 2) / (0.5 + 0.1 * h)) * 0.6 + 0.4
                    x += (1 / h ** 1.1) * bloom * np.sin(2 * np.pi * fs * h * t + h) * np.exp(-t / (2.6 - 0.1 * h if h < 20 else 0.5))
                x *= np.minimum(1, t / 0.01)
                x[-int(0.5 * SR):] *= np.linspace(1, 0, int(0.5 * SR))
                self.put(lp(x, 2600), t0 + k * period / 4 + self.rng.normal(0, 0.02), -0.25 + 0.15 * k, gain * 0.35)
            t0 += period

    def flute(self, phrase, start, gain=1.0, pan=0.15):
        """phrase: list of (semitones_from_A4, duration). Glides (meend) into each note, breathy."""
        total = sum(d for _, d in phrase)
        n = int((total + 1.0) * SR); t = np.arange(n) / SR
        f = np.zeros(n)
        amp = np.zeros(n)
        pos = 0
        prev = hz(phrase[0][0])
        for semi, d in phrase:
            m = int(d * SR)
            target = hz(semi)
            g = int(min(0.18, d * 0.3) * SR)
            seg = np.full(m, target)
            seg[:g] = prev * (target / prev) ** (np.linspace(0, 1, g) ** 0.7)
            f[pos:pos + m] = seg
            a = np.ones(m); a[:int(0.08 * SR)] = np.linspace(0.55, 1, int(0.08 * SR)); a[-int(0.1 * SR):] *= np.linspace(1, 0.7, int(0.1 * SR))
            amp[pos:pos + m] = a
            pos += m; prev = target
        f[pos:] = prev
        amp[pos:] = np.linspace(amp[pos - 1] if pos else 0, 0, n - pos)
        vib = 1 + 0.004 * np.clip((t - 0.4) / 1, 0, 1) * np.sin(2 * np.pi * 5.2 * t)
        ph = 2 * np.pi * np.cumsum(f * vib) / SR
        tone_ = np.sin(ph) + 0.18 * np.sin(2 * ph) + 0.05 * np.sin(3 * ph)
        breath = lp(hp(self.rng.standard_normal(n), 900), 2500) * 0.05
        x = (tone_ + breath) * amp * env_ar(n, 0.15, 0.6)
        self.put(lp(x.astype(np.float32), 3200), start, pan, gain)

    # ---------- room + master ----------
    def finish(self, wet=0.38, rt=3.2):
        m = int(rt * SR)
        t = np.arange(m) / SR
        irs = []
        for _ in range(2):
            ir = self.rng.standard_normal(m).astype(np.float32) * np.exp(-t * 6.9 / rt)
            ir = lp(ir, 3500)
            ir[: int(0.025 * SR)] = 0
            irs.append(ir / np.sqrt((ir ** 2).sum()))
        dryL, dryR = self.L.copy(), self.R.copy()
        wL = fftconvolve(dryL + 0.3 * dryR, irs[0])[: self.n]
        wR = fftconvolve(dryR + 0.3 * dryL, irs[1])[: self.n]
        L = dryL * (1 - wet) + wL * wet * 3
        R = dryR * (1 - wet) + wR * wet * 3
        st = np.stack([L, R], 1)
        st = hp(st, 30, 2)
        st = lp(st, 7500, 2)  # no harsh highs
        fi, fo = int(2.5 * SR), int(5 * SR)
        st[:fi] *= np.linspace(0, 1, fi)[:, None] ** 2
        st[-fo:] *= np.linspace(1, 0, fo)[:, None] ** 1.5
        st /= max(np.abs(st).max(), 1e-6)
        return (st * 0.89).astype(np.float32)


# ---------- the compositions ----------
GEO_PROG = [  # D minor world: mysterious, open (add9 / maj7 colours), ends home on Dm(add9)
    ["D3", "A3", "E4", "F4"], ["Bb2", "F3", "A3", "D4"], ["F2", "C3", "A3", "E4"], ["C3", "G3", "D4", "E4"],
    ["G2", "D3", "Bb3", "F4"], ["Bb2", "F3", "D4", "A4"], ["A2", "E3", "C#4", "G4"], ["D3", "A3", "E4", "F4"],
]


def arc(sec):
    """section boundaries (seconds): intro, development, revelation, ending"""
    return 0.18 * sec, 0.55 * sec, 0.85 * sec


def chords_over(sec, n_ch):
    step = sec / n_ch
    return [(i * step, step) for i in range(n_ch)]


def deep(sec, seed):
    S = Score(sec, seed)
    a, b, c = arc(sec)
    S.drone(hz(note("D2")), 0, sec, 0.38)
    S.air(0, sec, 0.10, 700)
    for i, (t0, st) in enumerate(chords_over(sec, 6)):
        ch = GEO_PROG[[0, 1, 2, 4, 6, 7][i]]
        lift = 1.0 if t0 < b else 1.25
        for k, nm in enumerate(ch):
            S.pad(hz(note(nm)), t0 - 1.5 if t0 else 0, st + 3.5, 0.22 * lift, bright=0.55 if t0 < b else 0.65, pan=(-0.45, -0.15, 0.15, 0.45)[k])
        if b <= t0 < c:  # revelation: a high, soft octave voice joins
            S.pad(hz(note(ch[-1]) + 12), t0, st + 3, 0.07, bright=0.4, pan=0.3)
    # sparse low piano: four notes, never a repeating motif
    for t_, nm, v in ((a + 2, "A3", 0.45), (a + 7.5, "F3", 0.4), (b + 1.5, "E4", 0.5), (b + 5.5, "D4", 0.45), (sec - 7, "A3", 0.35), (sec - 5.2, "D3", 0.4)):
        if t_ < sec - 3:
            S.piano(hz(note(nm)), t_, v, 7, pan=-0.1)
    return S.finish(0.42, 3.8)


def orchestral(sec, seed):
    S = Score(sec, seed)
    a, b, c = arc(sec)
    prog = [GEO_PROG[i] for i in (0, 1, 2, 3, 4, 5, 6, 7)]
    sl = chords_over(sec, len(prog))
    for i, (t0, st) in enumerate(sl):
        ch = prog[i]
        dyn = 0.7 if t0 < a else (1.0 if t0 < b else (1.25 if t0 < c else 0.8))
        S.strings(hz(note(ch[0]) - 12), max(0, t0 - 0.6), st + 1.6, 0.30 * dyn, pan=-0.35, voices=4, cutoff=1200)   # cellos/basses
        S.strings(hz(note(ch[1])), max(0, t0 - 0.6), st + 1.6, 0.18 * dyn, pan=0.25, voices=5, cutoff=1800)          # violas
        if t0 >= a:
            S.strings(hz(note(ch[2])), max(0, t0 - 0.6), st + 1.6, 0.13 * dyn, pan=-0.1, voices=6, cutoff=2400)     # 2nd violins
        if b <= t0 < sec - st:
            S.strings(hz(note(ch[3]) + 12), t0, st + 1.2, 0.08 * dyn, pan=0.4, voices=6, cutoff=3000)              # 1st violins, high and soft
    S.air(0, sec, 0.05, 600)
    # a small piano idea that appears twice, the second time answered differently
    motif1 = [("A4", 0), ("F4", 0.9), ("E4", 1.8), ("D4", 3.2)]
    motif2 = [("A4", 0), ("C5", 0.9), ("A4", 1.8), ("E4", 3.0), ("F4", 4.4)]
    for nm, dt in motif1:
        S.piano(hz(note(nm)), a + 0.5 + dt, 0.42, 6, pan=0.15)
    for nm, dt in motif2:
        if b + 0.5 + dt < sec - 4:
            S.piano(hz(note(nm)), b + 0.5 + dt, 0.45, 6, pan=0.15)
    S.piano(hz(note("D3")), sec - 6, 0.35, 6); S.piano(hz(note("A3")), sec - 5.6, 0.3, 6)
    return S.finish(0.36, 3.2)


def hybrid(sec, seed):
    S = Score(sec, seed)
    a, b, c = arc(sec)
    S.drone(hz(note("D2")), 0, sec, 0.35)
    for i, (t0, st) in enumerate(chords_over(sec, 6)):
        ch = GEO_PROG[[0, 1, 2, 3, 6, 7][i]]
        for k, nm in enumerate(ch[1:]):
            S.pad(hz(note(nm)), max(0, t0 - 1.5), st + 3, 0.17, bright=0.5, pan=(-0.4, 0, 0.4)[k])
    S.air(0, sec, 0.06, 800)
    # heartbeat hand drum at ~66 bpm: enters in development, fuller at the revelation, leaves before the end
    beat = 60 / 66
    t, k = a, 0
    while t < c + beat * 2:
        rev = t >= b
        S.handdrum(t + S.rng.normal(0, 0.012), (0.55 if rev else 0.42) * S.rng.uniform(0.85, 1.1), True)
        if k % 2 == 1 and S.rng.random() < (0.75 if rev else 0.45):
            S.handdrum(t + beat * 0.5 + S.rng.normal(0, 0.015), 0.22 * S.rng.uniform(0.8, 1.1), False)
        t += beat; k += 1
    # low harp: chord tones, free rhythm, no fixed pattern
    t = a + 1
    chs = chords_over(sec, 6)
    while t < sec - 6:
        idx = min(int(t / (sec / 6)), 5)
        ch = GEO_PROG[[0, 1, 2, 3, 6, 7][idx]]
        if S.rng.random() < 0.65:
            S.harp(hz(note(ch[S.rng.integers(1, 4)])), t, S.rng.uniform(0.35, 0.55), pan=S.rng.uniform(-0.3, 0.3))
        t += beat * S.rng.choice([1, 1, 1.5, 2])
    return S.finish(0.35, 3.0)


def hindi(sec, seed):
    S = Score(sec, seed)
    a, b, c = arc(sec)
    sa = hz(note("D3"))  # Sa = D
    S.tanpura(sa, 0, sec, 1.0)
    # warm pads on Sa-Pa and Sa-Ga (major, Bhupali colour), long and slow
    for t0, st, ch in ((0, sec * 0.35, ["D3", "A3", "F#4"]), (sec * 0.33, sec * 0.3, ["B2", "F#3", "D4"]),
                       (sec * 0.6, sec * 0.25, ["G2", "D3", "B3"]), (sec * 0.82, sec * 0.18 + 1, ["D3", "A3", "F#4"])):
        for k, nm in enumerate(ch):
            S.pad(hz(note(nm)), max(0, t0 - 1.5), st + 3, 0.15, bright=0.5, pan=(-0.35, 0.0, 0.35)[k])
    # bansuri phrases in Raag Bhupali (S R G P D): Sa=D -> D E F# A B
    D4, E4, Fs4, A4, B4, D5 = (note(x) for x in ("D4", "E4", "F#4", "A4", "B4", "D5"))
    p1 = [(A4, 1.2), (B4, 0.6), (A4, 0.5), (Fs4, 1.0), (E4, 0.7), (D4, 2.2)]
    p2 = [(Fs4, 0.8), (A4, 0.8), (B4, 1.0), (D5, 1.6), (B4, 0.6), (A4, 2.4)]
    S.flute(p1, a + 0.5, 0.20)
    if b + 0.5 + 7.4 < sec - 2:
        S.flute(p2, b + 0.5, 0.22)
    S.piano(hz(note("D3")), sec - 6, 0.3, 6)
    return S.finish(0.40, 3.4)


# ---------------------------------------------------------------- Polo Hindi: two more directions
def _santoor(S, f, start, vel=0.5, pan=0.0):
    n = int(2.6 * SR); t = np.arange(n) / SR
    x = np.zeros(n, np.float32)
    for det in (1.0, 1.0019):  # paired strings, very slightly apart
        for h in range(1, 8):
            fh = f * det * h * (1 + 0.0006 * h * h)
            x += (vel / h ** 1.4) * np.sin(2 * np.pi * fh * t) * np.exp(-t * (1.1 + 0.6 * h))
    x *= np.minimum(1, t / 0.005)
    S.put(lp(x * 0.5, 2000), start, pan, 0.5)


def _baya(S, start, vel=0.5):
    n = int(0.9 * SR); t = np.arange(n) / SR
    f = 70 + 22 * (1 - np.exp(-t / 0.12))  # the bass drum's gentle upward glide
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.35) * vel * np.minimum(1, t / 0.004)
    S.put(x.astype(np.float32), start, -0.05, 0.75)


BHUPALI = ["D4", "E4", "F#4", "A4", "B4", "D5"]


def hindi_strings(sec, seed):
    """H2: warm cinematic storytelling: tanpura bed + string ensemble, a cello sings a Bhupali line."""
    S = Score(sec, seed)
    a, b, c = arc(sec)
    S.tanpura(hz(note("D3")), 0, sec, 0.7)
    prog = [["D3", "A3", "F#4"], ["B2", "F#3", "D4"], ["G2", "D3", "B3"], ["E3", "B3", "G4"], ["G2", "D3", "B3"], ["D3", "A3", "F#4"]]
    for i, (t0, st) in enumerate(chords_over(sec, len(prog))):
        dyn = 0.75 if t0 < a else (1.0 if t0 < b else (1.2 if t0 < c else 0.8))
        S.strings(hz(note(prog[i][0])), max(0, t0 - 0.6), st + 1.6, 0.22 * dyn, pan=-0.3, voices=4, cutoff=1300)
        S.strings(hz(note(prog[i][1])), max(0, t0 - 0.6), st + 1.6, 0.14 * dyn, pan=0.3, voices=5, cutoff=1900)
        if t0 >= b and t0 < sec - st:
            S.strings(hz(note(prog[i][2]) + 12), t0, st + 1, 0.06 * dyn, pan=0.1, voices=6, cutoff=2800)
    line = [("A3", 2.0), ("B3", 1.0), ("D4", 2.4), ("B3", 1.0), ("A3", 1.4), ("F#3", 2.6)]
    t = a + 0.5
    for nm, dur in line:
        S.strings(hz(note(nm)), t, dur + 0.4, 0.16, pan=0.0, voices=3, cutoff=1600); t += dur
    S.piano(hz(note("D3")), sec - 6, 0.3, 6); S.piano(hz(note("F#3")), sec - 5.5, 0.25, 6)
    return S.finish(0.38, 3.4)


def hindi_santoor(sec, seed):
    """H3: intimate and atmospheric: deep pads, sparse santoor phrases, a soft hand-played bass drum heartbeat."""
    S = Score(sec, seed)
    a, b, c = arc(sec)
    S.drone(hz(note("D2")), 0, sec, 0.3)
    S.tanpura(hz(note("D3")), 0, sec, 0.45)
    for i, (t0, st) in enumerate(chords_over(sec, 4)):
        ch = [["D3", "A3", "F#4"], ["B2", "F#3", "D4"], ["G2", "D3", "B3"], ["D3", "A3", "E4"]][i]
        for k, nm in enumerate(ch):
            S.pad(hz(note(nm)), max(0, t0 - 1.5), st + 3, 0.15, bright=0.5, pan=(-0.35, 0.0, 0.35)[k])
    t = a
    while t < sec - 7:
        if S.rng.random() < 0.7:
            run = S.rng.integers(2, 5); start_i = S.rng.integers(0, 3)
            for j in range(run):
                _santoor(S, hz(note(BHUPALI[min(5, start_i + j)])), t + j * 0.28 + S.rng.normal(0, 0.01), S.rng.uniform(0.4, 0.6), pan=0.2)
        t += S.rng.choice([1.8, 2.4, 3.0])
    beat = 60 / 62
    t = b - 4 * beat
    while t < c:
        _baya(S, t + S.rng.normal(0, 0.015), S.rng.uniform(0.35, 0.5))
        t += beat * S.rng.choice([2, 2, 1.5, 2.5])
    return S.finish(0.40, 3.4)


# ---------------------------------------------------------------- Mini Polo: playful clay-world music
def _marimba(S, f, start, vel=0.5, pan=0.0):
    n = int(1.4 * SR); t = np.arange(n) / SR
    x = (np.sin(2 * np.pi * f * t) * np.exp(-t * 3.2) + 0.25 * np.sin(2 * np.pi * f * 3.93 * t) * np.exp(-t * 9)
         + 0.06 * np.sin(2 * np.pi * f * 9.2 * t) * np.exp(-t * 22)) * vel
    x *= np.minimum(1, t / 0.003)
    S.put(lp(x.astype(np.float32), 2500), start, pan, 0.6)


def _pizz(S, f, start, vel=0.5, pan=0.0):
    n = int(0.9 * SR); t = np.arange(n) / SR
    x = sum((1 / h ** 1.5) * np.sin(2 * np.pi * f * h * t) * np.exp(-t * (4 + 2.5 * h)) for h in range(1, 7)) * vel
    x *= np.minimum(1, t / 0.004)
    S.put(lp(x.astype(np.float32), 1800), start, pan, 0.6)


def _wood(S, start, vel=0.3, pitch=520, pan=0.0):
    n = int(0.12 * SR); t = np.arange(n) / SR
    x = (np.sin(2 * np.pi * pitch * t) * np.exp(-t / 0.025) + lp(S.rng.standard_normal(n), 1500) * 0.15 * np.exp(-t / 0.008)) * vel
    S.put(lp(x.astype(np.float32), 1800), start, pan, 0.6)


def _woodwind(S, f, start, dur, vel=0.5, pan=0.1, odd=True):
    n = int((dur + 0.3) * SR); t = np.arange(n) / SR
    vib = 1 + 0.003 * np.clip((t - 0.25) / 0.4, 0, 1) * np.sin(2 * np.pi * 5 * t)
    ph = 2 * np.pi * np.cumsum(f * vib) / SR
    x = np.sin(ph) + (0.3 * np.sin(3 * ph) + 0.12 * np.sin(5 * ph) if odd else 0.15 * np.sin(2 * ph))
    S.put(lp((x * env_ar(n, 0.06, 0.25) * vel).astype(np.float32), 2600), start, pan, 0.5)


KIDS_PROG = [["C3", "E4", "G4", "C5"], ["A2", "E4", "A4", "C5"], ["F2", "F4", "A4", "C5"], ["G2", "D4", "G4", "B4"]]
# a composed tune in C major: phrases A, A', B, A'' (scale-degree melodies, beats)
KIDS_TUNE = {
    "A": [("E5", 1), ("G5", 1), ("E5", 0.5), ("D5", 0.5), ("C5", 1), ("D5", 1), ("E5", 1), ("D5", 2)],
    "A2": [("E5", 1), ("G5", 1), ("E5", 0.5), ("D5", 0.5), ("C5", 1), ("D5", 1), ("D5", 1), ("C5", 2)],
    "B": [("A4", 1), ("C5", 1), ("F5", 1.5), ("E5", 0.5), ("D5", 1), ("B4", 1), ("D5", 2)],
    "A3": [("G5", 1), ("E5", 1), ("C5", 1), ("D5", 0.5), ("E5", 0.5), ("C5", 3)],
}


def _kids_frame(sec, seed, bpm, lead, perc, bass="pizz", warm=0.12):
    S = Score(sec, seed)
    beat = 60 / bpm
    bars = int(sec / (beat * 4))
    order = ["A", "A2", "B", "A3"]
    for bar in range(bars):
        t0 = bar * 4 * beat
        ch = KIDS_PROG[bar % 4] if bar < bars - 1 else KIDS_PROG[0]
        intro, outro = bar < 2, bar >= bars - 1
        # warm pad underneath, quiet
        for k, nm in enumerate(ch[1:]):
            S.pad(hz(note(nm) - 12), t0, beat * 4 + 1.2, warm * (0.6 if intro else 1), bright=0.45, pan=(-0.3, 0, 0.3)[k], voices=2)
        # bass: root on 1 and 3, a passing note sometimes
        for bt in (0, 2):
            f = hz(note(ch[0]) + (7 if bt == 2 and S.rng.random() < 0.5 else 0))
            if bass == "pizz":
                _pizz(S, f, t0 + bt * beat + S.rng.normal(0, 0.006), 0.6 if not intro else 0.4, -0.1)
            else:
                _marimba(S, f, t0 + bt * beat, 0.6, -0.1)
        if not intro and not outro:
            perc(S, t0, beat, bar)
    # tune enters after the intro, phrase order A A' B A'', then ends on the home note
    t = 2 * 4 * beat
    for ph in order * 3:
        for nm, d in KIDS_TUNE[ph]:
            if t + d * beat > sec - 4 * beat:
                break
            lead(S, hz(note(nm) - 12), t + S.rng.normal(0, 0.008), d * beat)
            t += d * beat
        if t > sec - 4 * beat:
            break
    lead(S, hz(note("C4")), sec - 4 * beat, beat * 3)
    return S.finish(0.22, 1.6)


def kids_marimba(sec, seed):
    """K1: marimba tune, pizzicato bass, soft wood blocks on 2 and 4"""
    def lead(S, f, t, d): _marimba(S, f, t, 0.55, 0.15)
    def perc(S, t0, beat, bar):
        for bt in (1, 3):
            _wood(S, t0 + bt * beat + S.rng.normal(0, 0.008), S.rng.uniform(0.18, 0.26), 520 if bt == 1 else 600, -0.2)
    return _kids_frame(sec, seed, 104, lead, perc)


def kids_storybook(sec, seed):
    """K2: clarinet-like tune over soft strings, pizzicato and a gentle pat on the knee"""
    def lead(S, f, t, d): _woodwind(S, f, t, d * 0.95, 0.5, 0.1, odd=True)
    def perc(S, t0, beat, bar):
        if bar % 2 == 0:
            _wood(S, t0 + 2 * beat, 0.15, 380, 0.2)
    return _kids_frame(sec, seed, 96, lead, perc, warm=0.18)


def kids_clayband(sec, seed):
    """K3: a little clay band: flute-like tune, marimba bass, wood blocks + soft 'shaker' made from wood ticks"""
    def lead(S, f, t, d): _woodwind(S, f * 2, t, d * 0.9, 0.38, 0.15, odd=False)
    def perc(S, t0, beat, bar):
        for k in range(8):
            if k % 2 == 1 or S.rng.random() < 0.3:
                _wood(S, t0 + k * beat / 2 + S.rng.normal(0, 0.008), 0.09 if k % 2 else 0.06, 900, 0.3)
        _wood(S, t0 + beat, 0.2, 480, -0.2); _wood(S, t0 + 3 * beat, 0.2, 480, -0.2)
    return _kids_frame(sec, seed, 110, lead, perc, bass="marimba")


STYLES = {"deep": deep, "orchestral": orchestral, "hybrid": hybrid, "hindi": hindi, "hindi_strings": hindi_strings,
          "hindi_santoor": hindi_santoor, "kids_marimba": kids_marimba, "kids_storybook": kids_storybook, "kids_clayband": kids_clayband}


# ---------------------------------------------------------------- Mini Polo: dance grooves (bouncy but soft)
def _kick(S, t, vel=0.6):
    n = int(0.3 * SR); tt = np.arange(n) / SR
    x = np.sin(2 * np.pi * np.cumsum(48 + 70 * np.exp(-tt / 0.03)) / SR) * np.exp(-tt / 0.13) * vel
    S.put(x.astype(np.float32) * np.minimum(1, tt / 0.002), t, 0.0, 0.9)


def _clap(S, t, vel=0.3, pan=0.0):  # a soft "pat" clap: band-limited, no sharp crack
    n = int(0.25 * SR); tt = np.arange(n) / SR
    x = lp(hp(S.rng.standard_normal(n), 700), 2800) * (np.exp(-tt / 0.06) + 0.5 * np.exp(-np.maximum(0, tt - 0.012) / 0.05) * (tt > 0.012))
    S.put((x * vel).astype(np.float32), t, pan, 0.5)


def _shaker(S, t, vel=0.1, pan=0.25):
    n = int(0.09 * SR); tt = np.arange(n) / SR
    x = lp(hp(S.rng.standard_normal(n), 2500), 5000) * np.sin(np.pi * tt / tt[-1]) * vel
    S.put(x.astype(np.float32), t, pan, 0.5)


def _bass(S, f, t, dur, vel=0.6):
    n = int((dur + 0.05) * SR); tt = np.arange(n) / SR
    x = (np.sin(2 * np.pi * f * tt) + 0.3 * np.sin(4 * np.pi * f * tt)) * env_ar(n, 0.01, 0.06) * vel
    S.put(lp(x.astype(np.float32), 900), t, 0.0, 0.7)


def _kalimba(S, f, t, vel=0.4, pan=0.0):
    n = int(1.0 * SR); tt = np.arange(n) / SR
    x = (np.sin(2 * np.pi * f * tt) * np.exp(-tt * 4.5) + 0.18 * np.sin(2 * np.pi * f * 5.4 * tt) * np.exp(-tt * 14)) * vel
    S.put(lp((x * np.minimum(1, tt / 0.003)).astype(np.float32), 2600), t, pan, 0.55)


DANCE_PROG = [["C3", "E4", "G4", "C5"], ["A2", "C4", "E4", "A4"], ["F2", "C4", "F4", "A4"], ["G2", "D4", "G4", "B4"]]
DANCE_HOOK = [  # call ... and response, so it never repeats bar-for-bar
    [("G4", 0.5), ("G4", 0.5), ("A4", 0.5), ("G4", 0.5), ("E4", 1.0), ("C4", 1.0)],
    [("D4", 0.5), ("E4", 0.5), ("G4", 0.5), ("E4", 0.5), ("D4", 2.0)],
    [("G4", 0.5), ("G4", 0.5), ("A4", 0.5), ("C5", 0.5), ("A4", 1.0), ("G4", 1.0)],
    [("E4", 0.5), ("D4", 0.5), ("C4", 0.5), ("D4", 0.5), ("C4", 2.0)],
]


def _dance(sec, seed, bpm, groove, lead_fn, swing=0.0):
    S = Score(sec, seed)
    beat = 60 / bpm
    bars = int(sec / (4 * beat))
    for bar in range(bars):
        t0 = bar * 4 * beat
        ch = DANCE_PROG[bar % 4] if bar < bars - 1 else DANCE_PROG[0]
        section = "intro" if bar < 2 else ("break" if bars > 10 and bar in (bars // 2, bars // 2 + 1) else ("end" if bar >= bars - 1 else "groove"))
        for k, nm in enumerate(ch[1:]):  # soft pad, always
            S.pad(hz(note(nm) - 12), t0, beat * 4 + 1.0, 0.07, bright=0.4, pan=(-0.3, 0, 0.3)[k], voices=2)
        groove(S, t0, beat, bar, ch, section, swing)
        if section in ("groove", "break") and bar >= 2:
            hook = DANCE_HOOK[(bar - 2) % 4]
            tt = t0
            for nm, d in hook:
                lead_fn(S, hz(note(nm)), tt + (swing * beat * 0.5 if round((tt - t0) / beat * 2) % 2 else 0), d * beat)
                tt += d * beat
    _kalimba(S, hz(note("C5")), (bars - 1) * 4 * beat, 0.45)
    return S.finish(0.18, 1.4)


def _off(beat, k, swing):  # 8th-note position with optional swing
    return k * beat / 2 + (swing * beat / 2 if k % 2 else 0)


def kids_disco(sec, seed):
    """D1 clay disco: soft four-on-the-floor, offbeat bass, kalimba stabs, gentle claps (118 bpm)"""
    def groove(S, t0, beat, bar, ch, sec_, sw):
        root = hz(note(ch[0]))
        for b in range(4):
            if sec_ != "break":
                _kick(S, t0 + b * beat, 0.5 if sec_ == "groove" else 0.3)
            if sec_ != "intro":
                _bass(S, root * (2 if b % 2 else 1), t0 + b * beat + beat / 2, beat * 0.4, 0.5)
            if b in (1, 3) and sec_ == "groove":
                _clap(S, t0 + b * beat + S.rng.normal(0, 0.004), 0.25)
            _shaker(S, t0 + b * beat + beat / 2, 0.08)
        if sec_ != "end":
            for k in (3, 6):
                for nm in ch[1:]:
                    _kalimba(S, hz(note(nm)), t0 + _off(beat, k, sw), 0.2, 0.2)
    return _dance(sec, seed, 118, groove, lambda S, f, t, d: _woodwind(S, f, t, d * 0.85, 0.42, 0.1, odd=False))


def kids_jungle(sec, seed):
    """D2 jungle shuffle: swung hand drums, marimba bass and riffs, pat-claps (110 bpm)"""
    def groove(S, t0, beat, bar, ch, sec_, sw):
        root = hz(note(ch[0]))
        for k in range(8):
            t = t0 + _off(beat, k, sw)
            if k in (0, 3, 4) and sec_ != "break":
                S.handdrum(t + S.rng.normal(0, 0.006), 0.5 if k != 3 else 0.35, True)
            if k in (2, 6) and sec_ == "groove":
                S.handdrum(t, 0.3, False)
            if k % 2 and sec_ != "intro":
                _shaker(S, t, 0.07)
        if sec_ != "intro":
            for k, mult in ((0, 1), (3, 1.5), (4, 2), (6, 1.5)):
                _marimba(S, root * mult, t0 + _off(beat, k, sw), 0.45, -0.1)
        if sec_ == "groove":
            _clap(S, t0 + beat, 0.18); _clap(S, t0 + 3 * beat, 0.18)
    return _dance(sec, seed, 110, groove, lambda S, f, t, d: _marimba(S, f, t, 0.5, 0.15), swing=0.32)


def kids_bubble(sec, seed):
    """D3 bubble pop: a light bouncy 'dembow-ish' skip, round bass, kalimba melody (100 bpm)"""
    def groove(S, t0, beat, bar, ch, sec_, sw):
        root = hz(note(ch[0]))
        for b in range(4):
            if sec_ != "break":
                _kick(S, t0 + b * beat, 0.42)
            if sec_ == "groove":
                _clap(S, t0 + b * beat + beat * 0.75, 0.14, -0.15)   # the skip
                if b % 2:
                    _clap(S, t0 + b * beat + beat * 0.5, 0.12, 0.15)
            if sec_ != "intro":
                _bass(S, root, t0 + b * beat, beat * 0.7, 0.45)
            _shaker(S, t0 + b * beat + beat / 2, 0.06)
    return _dance(sec, seed, 100, groove, lambda S, f, t, d: _kalimba(S, f * 2, t, 0.5, 0.1))


STYLES.update({"kids_disco": kids_disco, "kids_jungle": kids_jungle, "kids_bubble": kids_bubble})


def make(seconds, seed=0, style="deep", start=None):
    """start: begin from somewhere inside the piece (seconds), not always from its opening,
    so videos don't all open the same way. None = from the top. A short fade-in hides the cut."""
    if not start:
        return STYLES[style](seconds, seed)
    full = STYLES[style](seconds + start, seed)
    n = int(seconds * SR)
    out = full[int(start * SR):int(start * SR) + n].copy()
    if len(out) < n:
        out = np.concatenate([out, np.zeros((n - len(out), 2), np.float32)])
    fi = int(1.2 * SR)
    out[:fi] *= np.linspace(0, 1, fi)[:, None] ** 1.5
    return out


def start_for(style, seconds, seed):
    """a different entry point per video: somewhere in the development or the revelation"""
    rng = np.random.default_rng(seed + 991)
    return float(rng.uniform(0.25, 0.6) * seconds)


if __name__ == "__main__":
    import soundfile as sf
    style, secs, out = sys.argv[1], float(sys.argv[2]), sys.argv[3]
    seed = int(sys.argv[4]) if len(sys.argv) > 4 else 1
    sf.write(out, make(secs, seed, style), SR)
    print("wrote", out)


def make_long(seconds, seed=0, style="deep", start=None, movement=150.0, xfade=6.0):
    """Long videos: a chain of ~2.5-minute movements (each its own seed, its own arc), crossfaded, so the
    score keeps developing instead of looping or stretching one idea over ten minutes."""
    if seconds <= movement * 1.3:
        return make(seconds, seed, style, start=start)
    n = int(seconds * SR); out = np.zeros((n, 2), np.float32)
    pos, i, xf = 0.0, 0, int(xfade * SR)
    while pos < seconds:
        length = min(movement, seconds - pos + xfade)
        seg_ = make(length, seed * 31 + i, style, start=start if i == 0 else None)
        a = int(pos * SR); seg_ = seg_[: max(0, n - a)]
        if i > 0:
            k = min(xf, len(seg_))
            seg_[:k] *= np.linspace(0, 1, k)[:, None]
            out[a:a + k] *= np.linspace(1, 0, k)[:, None] ** 0.8 if a + k <= n else 1
        out[a:a + len(seg_)] += seg_
        pos += length - xfade; i += 1
    return out / max(1.0, float(np.abs(out).max()) / 0.89)


# which score each channel uses (owner's picks from the auditions, 2026-12-13)
CHANNEL_STYLE = {"bharat": ["hindi_santoor"], "main": ["deep", "orchestral", "hybrid"], "kids": ["kids_disco", "kids_jungle", "kids_bubble"]}


def for_channel(channel, seconds, seed):
    styles = CHANNEL_STYLE.get(channel, CHANNEL_STYLE["main"])
    style = styles[seed % len(styles)]
    start = start_for(style, min(seconds, 150), seed) if channel == "bharat" else None   # Hindi: a new entry point every video
    return style, make_long(seconds, seed, style, start=start)


# ================================================================ Mini Polo kid-pop v2 (grid-locked "perfect beat")
# Song form kids channels use: jingle -> groove -> build -> catchy chorus -> clap-along break -> chorus -> jingle.
# Everything is quantised exactly to the beat (no humanising), soft timbres, bright major keys,
# a short hook repeated with small changes (repetition + predictability = what holds little listeners).
def _uke(S, freqs, t, vel=0.35, up=False, pan=-0.15):
    order = freqs[::-1] if up else freqs
    for k, f in enumerate(order):
        n = int(0.9 * SR); tt = np.arange(n) / SR
        x = sum((1 / h ** 1.2) * np.sin(2 * np.pi * f * h * tt) * np.exp(-tt * (5 + 2.2 * h)) for h in range(1, 7))
        S.put(lp((x * vel * np.minimum(1, tt / 0.002)).astype(np.float32), 3200), t + k * 0.011, pan, 0.45)


def _glock(S, f, t, vel=0.3, pan=0.2):  # soft glockenspiel: rounded, filtered, quick decay (not a sharp bell)
    n = int(1.2 * SR); tt = np.arange(n) / SR
    x = (np.sin(2 * np.pi * f * tt) * np.exp(-tt * 3.0) + 0.25 * np.sin(2 * np.pi * f * 2.76 * tt) * np.exp(-tt * 9)) * vel
    S.put(lp((x * np.minimum(1, tt / 0.004)).astype(np.float32), 3000), t, pan, 0.5)


def _riser(S, t, dur, vel=0.05):
    n = int(dur * SR); tt = np.arange(n) / SR
    w = S.rng.standard_normal(n).astype(np.float32)
    cut = np.linspace(400, 3500, n)
    out = np.zeros(n, np.float32); blk = 2048
    for i in range(0, n, blk):  # a filter sweep, block by block
        out[i:i + blk] = lp(w[i:i + blk], float(cut[i]), 2)
    S.put(out * (tt / dur) ** 2 * vel, t, 0.0, 1.0)


KP_CHORDS = {"I": [0, 4, 7], "V": [7, 11, 14], "vi": [9, 12, 16], "IV": [5, 9, 12], "ii": [2, 5, 9]}
KP_SONGS = {  # name: (bpm, key root, verse prog, chorus prog, hook (degree, beats), feel)
    "polo_party": (120, "C", ["I", "V", "vi", "IV"], ["IV", "V", "I", "vi"],
                   [(4, 1), (4, .5), (5, .5), (4, 1), (2, 1), (0, 1), (2, .5), (4, .5), (2, 2)], "four"),
    "clap_along": (112, "D", ["I", "IV", "I", "V"], ["I", "IV", "V", "I"],
                   [(0, .5), (0, .5), (2, .5), (4, .5), (4, 1), (2, 1), (5, .5), (4, .5), (2, .5), (0, .5), (1, 2)], "clap"),
    "bouncy_learn": (100, "F", ["I", "vi", "IV", "V"], ["I", "V", "IV", "I"],
                     [(2, 1), (4, 1), (5, .5), (4, .5), (2, 1), (0, 1.5), (2, .5), (1, 2)], "bounce"),
    "dance_break": (126, "G", ["vi", "IV", "I", "V"], ["IV", "I", "V", "vi"],
                    [(4, .5), (5, .5), (4, .5), (2, .5), (4, 1), (7, 1), (5, .5), (4, .5), (2, 1), (4, 2)], "four"),
}
_SCALE = [0, 2, 4, 5, 7, 9, 11, 12, 14]


def kidpop(sec, seed, song="polo_party"):
    bpm, key, vprog, cprog, hook, feel = KP_SONGS[song]
    S = Score(sec, seed)                      # music (pumped gently by the kick)
    D = Score(sec, seed + 1)                  # drums
    beat = 60 / bpm; bar = 4 * beat
    root = note(key + "4")
    bars = max(8, int(sec / bar))
    # the song form, stretched to the video's length (chorus/verse repeat; jingle at both ends)
    form = ["jingle"] * 2 + ["verse"] * 4 + ["build"] * 2 + ["chorus"] * 8 + ["break"] * 2 + ["chorus"] * 8
    while len(form) < bars - 2:
        form += ["verse"] * 4 + ["build"] * 2 + ["chorus"] * 8
    form = form[:bars - 2] + ["jingle"] * 2
    kicks = []
    for b, part in enumerate(form):
        t0 = b * bar
        prog = cprog if part == "chorus" else vprog
        ch = KP_CHORDS[prog[b % 4]]
        chord_f = [hz(root + c - 12) for c in ch] + [hz(root + ch[0])]
        bass_f = hz(root + ch[0] - 24)
        if part == "jingle":                   # "Mi-ni Po-lo!" signature on the glock + a uke hit
            for k, (deg, at) in enumerate(((4, 0), (2, 1), (7, 2), (4, 3)) if b % 2 == 0 else ((5, 0), (4, 1), (2, 2), (0, 3))):
                _glock(S, hz(root + _SCALE[deg]), t0 + at * beat, 0.4)
            _uke(S, chord_f, t0, 0.4)
            if b == len(form) - 1 or b == 1:
                _kick(D, t0 + 3 * beat, 0.5); _clap(D, t0 + 3 * beat, 0.25)
            continue
        drums = part in ("verse", "chorus", "build")
        for k in range(4):
            t = t0 + k * beat
            if drums and (feel == "four" or k in (0, 2) or (feel == "bounce" and k == 3)):
                _kick(D, t, 0.55 if part == "chorus" else 0.45); kicks.append(t)
            if k in (1, 3) and part != "build":
                _clap(D, t, 0.3 if part == "chorus" or feel == "clap" else 0.22)
            if part == "break":                 # clap-along: just claps + bass on the beat, room to join in
                _clap(D, t, 0.26); _bass(S, bass_f, t, beat * 0.4, 0.45)
            if drums:
                _shaker(D, t + beat / 2, 0.09 if part == "chorus" else 0.06)
        if part in ("verse", "chorus"):         # bass: bouncy octave pattern
            for k, mult in enumerate((1, 1, 2, 1, 1, 2, 1, 2) if part == "chorus" else (1, 0, 2, 0, 1, 0, 2, 0)):
                if mult:
                    _bass(S, bass_f * mult, t0 + k * beat / 2, beat * 0.35, 0.5)
            for k, up in ((0, False), (1.5, False), (2, True), (3, False), (3.5, True)):   # uke strum D-DU-DU
                _uke(S, chord_f, t0 + k * beat, 0.3 if not up else 0.22, up)
        if part == "build":                     # 8ths -> 16ths claps rising, filter riser into the chorus
            n_hits = 8 if b % 2 == 0 else 16
            for k in range(n_hits):
                _clap(D, t0 + k * bar / n_hits, 0.08 + 0.2 * (k / n_hits) * (1 if b % 2 else 0.6))
            if b % 2 == 0:
                _riser(S, t0, 2 * bar, 0.06)
            _uke(S, chord_f, t0, 0.3)
        if part in ("chorus", "verse") and (part == "chorus" or b % 2 == 1):  # the hook (verse: answer phrases only)
            tt = t0; idx = 0
            phrase = hook if (b % 2 == 0 or part == "verse") else hook[:-2] + [(hook[-2][0], hook[-2][1]), (0, hook[-1][1])]
            for deg, d in phrase:
                f = hz(root + _SCALE[min(deg, 8)])
                if tt + d * beat > t0 + 2 * bar:
                    break
                if part == "chorus":
                    _woodwind(S, f, tt, d * beat * 0.9, 0.42, 0.1, odd=False)
                    _glock(S, f * 2, tt, 0.12)
                else:
                    _marimba(S, f, tt, 0.4, 0.15)
                tt += d * beat; idx += 1
        for k, c in enumerate(ch):              # soft pad glue
            S.pad(hz(root + c - 12), t0, bar + 0.3, 0.05 if part != "break" else 0.03, bright=0.4, pan=(-0.3, 0, 0.3)[k % 3], voices=2)
    # gentle "pump": the music breathes with the kick (the dance feel), never fully ducked
    n = S.n; g = np.ones(n, np.float32)
    for t in kicks:
        i = int(t * SR); m = min(n - i, int(0.25 * SR))
        if m > 0:
            g[i:i + m] = np.minimum(g[i:i + m], 1 - 0.22 * np.exp(-np.arange(m) / SR / 0.09))
    S.L *= g; S.R *= g
    S.L += D.L; S.R += D.R
    return S.finish(0.14, 1.2)


for _name in KP_SONGS:
    STYLES["kp_" + _name] = (lambda nm: (lambda sec, seed: kidpop(sec, seed, nm)))(_name)
CHANNEL_STYLE["kids"] = ["kp_" + k for k in KP_SONGS]
