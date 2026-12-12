"""
Music auditions: three composed directions per channel under the SAME narration (4 s of music first,
then the voice, then the music resolves). The voice is ducked over exactly like the factory mixer does.
  python scripts/audition_music.py <aud_dir>
"""
import sys, pathlib
import numpy as np, soundfile as sf
from scipy.signal import resample_poly

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import score

D = pathlib.Path(sys.argv[1])
SR = score.SR
PLAN = {
    "geo": (["aud-geo-kokoro-af_heart"], [("deep", "A-deep-cinematic"), ("orchestral", "B-organic-orchestral"), ("hybrid", "C-atmospheric-hybrid")]),
    "hindi": (["aud-hindi-chatterbox-warm", "aud-hindi-kokoro-hf_alpha"], [("hindi", "H1-tanpura-bansuri"), ("hindi_strings", "H2-tanpura-strings"), ("hindi_santoor", "H3-santoor-atmosphere")]),
    "kids": (["aud-kids-kokoro-af_sky"], [("kids_marimba", "K1-marimba-garden"), ("kids_storybook", "K2-storybook"), ("kids_clayband", "K3-clay-band")]),
}

for ch, (voices, styles) in PLAN.items():
    vf = next((D / f"{v}.wav" for v in voices if (D / f"{v}.wav").exists()), None)
    if not vf:
        print("no narration for", ch); continue
    v, vsr = sf.read(vf, dtype="float32")
    if v.ndim > 1:
        v = v.mean(1)
    if vsr != SR:
        from math import gcd
        g = gcd(SR, vsr); v = resample_poly(v, SR // g, vsr // g).astype("float32")
    off, tail = 4.0, 6.0
    sec = off + len(v) / SR + tail
    n = int(sec * SR)
    voice = np.zeros(n, "float32"); voice[int(off * SR):int(off * SR) + len(v)] = v * 0.9
    win = int(0.35 * SR); c = np.cumsum(np.concatenate([[0.0], np.abs(voice)]))
    e = (c[win:] - c[:-win]) / win; e = np.concatenate([e, np.zeros(n - len(e))])
    act = np.clip(e / 0.04, 0, 1); k = int(0.4 * SR); c2 = np.cumsum(np.concatenate([[0.0], act]))
    act = np.concatenate([(c2[k:] - c2[:-k]) / k, np.zeros(k)])[:n]
    gain = (0.28 if ch != "kids" else 0.24) - (0.19 if ch != "kids" else 0.15) * act
    for style, label in styles:
        m = score.make(sec, 3, style)[:n]
        mix = m * gain[:, None] + voice[:, None]
        mix /= max(1.0, float(np.abs(mix).max()) / 0.97)
        sf.write(D / f"music-{ch}-{label}.wav", mix, SR)
        print("music", ch, label, f"{sec:.1f}s over {vf.name}", flush=True)
