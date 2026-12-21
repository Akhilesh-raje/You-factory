"""
Chatterbox Multilingual (MIT, free, CPU) voice batch for tts_local.py.
  <chatterbox venv>/bin/python scripts/tts_chatterbox.py <jobs.json> <out_dir> <reference.wav>
jobs.json: [{"key": "...", "text": "spoken text", "lang": "hi"}]  ->  <out_dir>/<key>.wav (24 kHz mono)
Each phrase group is voiced sentence by sentence (the setting the owner approved) and emotion follows
the line: hooks, questions, exclamations and "..." get the expressive setting (0.8), explanation the
calm one (0.55). Already-made files are skipped, so a retried run resumes where it stopped.
The voice imitates our own synthetic reference (a Kokoro voice) - never a real person's voice.
"""
import json, os, re, sys, time, pathlib, zlib
import numpy as np, soundfile as sf, torch
from chatterbox.mtl_tts import ChatterboxMultilingualTTS

jobs = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
out = pathlib.Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
ref = sys.argv[3]
torch.set_num_threads(os.cpu_count() or 4)
CALM = (float(os.environ.get("CB_CALM_EX", 0.55)), float(os.environ.get("CB_CALM_CFG", 0.5)))
LIVE = (float(os.environ.get("CB_LIVE_EX", 0.8)), float(os.environ.get("CB_LIVE_CFG", 0.35)))

todo = [j for j in jobs if not (out / f"{j['key']}.wav").exists()]
print(f"chatterbox: {len(todo)}/{len(jobs)} phrase groups to voice", flush=True)
if not todo:
    sys.exit(0)
t_load = time.time()
m = ChatterboxMultilingualTTS.from_pretrained(device="cpu")
print(f"chatterbox: model loaded in {time.time() - t_load:.0f}s", flush=True)
t_all, secs = time.time(), 0.0
for n, j in enumerate(todo, 1):
    sents = [x.strip() for x in re.split(r"(?<=[।.!?])\s+", j["text"]) if x.strip()]
    parts = []
    for s in sents:
        ex, cfg = LIVE if (s.endswith(("?", "!")) or "..." in s or "…" in s) else CALM
        torch.manual_seed(zlib.crc32(s.encode()))
        try:
            w = m.generate(s, language_id=j.get("lang", "hi"), audio_prompt_path=ref, exaggeration=ex, cfg_weight=cfg)
        except IndexError:
            w = torch.zeros((1, int(m.sr * 0.5)), dtype=torch.float32)
        parts += [w.squeeze(0).numpy().astype("float32"), np.zeros(int(m.sr * 0.12), "float32")]
    wav = np.concatenate(parts[:-1]) if parts else np.zeros(1, "float32")
    sf.write(out / f"{j['key']}.wav", wav, m.sr)
    secs += len(wav) / m.sr
    if n % 5 == 0 or n == len(todo):
        el = time.time() - t_all
        print(f"chatterbox: {n}/{len(todo)} groups, {secs:.0f}s audio in {el:.0f}s (x{el / max(secs, 1):.1f} real time)", flush=True)
