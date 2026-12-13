"""
Mini Polo song, "chant on the beat" version: Polo's approved voice (Chatterbox, af_sky reference, excited)
performs each lyric line, every line starting exactly on its bar of the kid-pop track.
  <chatterbox venv>/bin/python scripts/chant_song.py <song.json> <out.mp3>   (env REF_SKY = reference wav)
"""
import json, os, sys, pathlib, subprocess, tempfile
import numpy as np, soundfile as sf, torch
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import score
from chatterbox.tts import ChatterboxTTS

song = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
SR = score.SR
bpm = song["bpm"]; bar = 4 * 60 / bpm
lines = song["chant"]
last_bar = max(b for b, _ in lines)
total = (last_bar + 4) * bar
torch.set_num_threads(os.cpu_count() or 4)
m = ChatterboxTTS.from_pretrained(device="cpu")
voc = np.zeros(int(total * SR) + SR, np.float32)


def trim(x, thr=0.02):
    idx = np.where(np.abs(x) > thr)[0]
    return x[max(0, idx[0] - 200): idx[-1] + 400] if len(idx) else x


for k, (b, text) in enumerate(lines):
    nxt = lines[k + 1][0] if k + 1 < len(lines) else b + 2
    slot = (nxt - b) * bar - 0.12
    w = m.generate(text, audio_prompt_path=os.environ["REF_SKY"], exaggeration=0.9, cfg_weight=0.3).squeeze(0).numpy()
    w = trim(w.astype(np.float32))
    with tempfile.TemporaryDirectory() as d:
        sf.write(f"{d}/a.wav", w, m.sr)
        speed = max(1.0, min(1.35, (len(w) / m.sr) / slot))      # only ever squeeze to fit, never drag
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f"{d}/a.wav", "-af", f"atempo={speed:.3f}", "-ar", str(SR), "-ac", "1", f"{d}/b.wav"], check=True)
        w, _ = sf.read(f"{d}/b.wav", dtype="float32")
    i = int((b * bar + 0.03) * SR)
    voc[i:i + len(w)] += w[: len(voc) - i]
    print(f"bar {b}: {text}  ({len(w) / SR:.2f}s, slot {slot:.2f}s)", flush=True)

music = score.make(total, 2, song["music"])[: len(voc)]
n = min(len(music), len(voc)); voc = voc[:n]; music = music[:n]
env = np.convolve(np.abs(voc), np.ones(int(0.2 * SR)) / int(0.2 * SR), "same")
duck = 0.62 - 0.2 * np.clip(env / 0.05, 0, 1)
mix = music * duck[:, None] + (voc * 1.05)[:, None]
mix /= max(1.0, float(np.abs(mix).max()) / 0.97)
sf.write("/tmp/chant.wav", mix, SR)
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", "/tmp/chant.wav", "-b:a", "192k", sys.argv[2]], check=True)
print("wrote", sys.argv[2])
