"""Narration audition: the same opening lines through several free voices.   python scripts/narr_test.py <engine> <spec.json> <group> <out_dir>
engine: edge | kokoro | chatterbox      group: money | juno      Writes <out_dir>/<group>__<engine>__<voice>.wav (24 kHz mono)."""
import asyncio, json, os, subprocess, sys, time
import numpy as np, soundfile as sf
engine, specf, group, out = sys.argv[1:5]; os.makedirs(out, exist_ok=True)
sents = json.load(open(specf, encoding="utf-8"))["sentences"][:4]; text = " ".join(sents)
VOICES = {
  "money": {"edge": [("en-GB-RyanNeural", "-8%", "-3Hz"), ("en-US-AndrewNeural", "-6%", "+0Hz"), ("en-US-ChristopherNeural", "-6%", "+0Hz")],
            "kokoro": ["bm_george", "bm_lewis", "am_michael", "am_fenrir"], "chatterbox": [None]},
  "juno":  {"edge": [("en-US-AriaNeural", "+4%", "+0Hz"), ("en-US-JennyNeural", "+4%", "+0Hz"), ("en-GB-SoniaNeural", "+2%", "+0Hz")],
            "kokoro": ["af_heart", "af_bella", "af_nicole", "bf_emma"], "chatterbox": [None]}}[group][engine]
def save(name, a, sr):
    p = f"{out}/{group}__{engine}__{name}"; sf.write(p + ".raw.wav", a, sr)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", p + ".raw.wav", "-ar", "24000", "-ac", "1", p + ".wav"], check=True); os.remove(p + ".raw.wav")
t0 = time.time()
if engine == "edge":
    import edge_tts
    for v, r, pch in VOICES:
        async def go():
            await edge_tts.Communicate(text, v, rate=r, pitch=pch).save(f"{out}/tmp.mp3")
        asyncio.run(go()); subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f"{out}/tmp.mp3", "-ar", "24000", "-ac", "1", f"{out}/{group}__edge__{v}.wav"], check=True)
elif engine == "kokoro":
    from kokoro import KPipeline
    for v in VOICES:
        pipe = KPipeline(lang_code=v[0], repo_id="hexgrad/Kokoro-82M")
        a = np.concatenate([np.asarray(x, np.float32) for _, _, x in pipe(text, voice=v, speed=0.95)]); save(v, a, 24000); print(v, "ok", flush=True)
elif engine == "chatterbox":
    import torch
    from chatterbox.tts import ChatterboxTTS
    m = ChatterboxTTS.from_pretrained(device="cpu"); parts = []
    for s in sents:
        w = m.generate(s, exaggeration=0.45, cfg_weight=0.4); parts += [w.squeeze().numpy(), np.zeros(int(0.35 * m.sr), np.float32)]; print("sentence done", flush=True)
    save("default", np.concatenate(parts), m.sr)
print(engine, "done in", round(time.time() - t0), "s")
