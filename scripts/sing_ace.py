"""
Sung songs with ACE-Step 1.5 (MIT code + weights; generated music usable commercially), on CPU.
  python scripts/sing_ace.py <song.json> <out_dir> [seconds]
Run from inside the ACE-Step-1.5 checkout's environment. Tries the 0.6B planner LM on CPU (pytorch backend);
if that is not possible it generates without the planner (thinking=False).
"""
import json, os, sys, time, pathlib, traceback
song = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
out = pathlib.Path(sys.argv[2]).resolve(); out.mkdir(parents=True, exist_ok=True)
secs = float(sys.argv[3]) if len(sys.argv) > 3 else 60
root = os.environ.get("ACE_ROOT", os.getcwd())
from acestep.handler import AceStepHandler
from acestep.llm_inference import LLMHandler
from acestep.inference import GenerationParams, GenerationConfig, generate_music

t0 = time.time()
dit = AceStepHandler()
try:
    dit.initialize_service(project_root=root, config_path="acestep-v15-turbo", device="cpu")
except TypeError:
    dit.initialize_service(root, "acestep-v15-turbo", "cpu")
print(f"DiT ready in {time.time() - t0:.0f}s", flush=True)
llm, thinking = LLMHandler(), True
for backend in ("pt", "transformers", "torch"):
    try:
        llm.initialize(checkpoint_dir=os.path.join(root, "checkpoints"), lm_model_path="acestep-5Hz-lm-0.6B", backend=backend, device="cpu")
        print("LM ready, backend", backend, flush=True); break
    except Exception as e:  # noqa: BLE001
        print("LM backend", backend, "failed:", str(e)[:200], flush=True)
else:
    thinking = False
params = GenerationParams(caption=song["caption"], lyrics=song["lyrics"], duration=secs, bpm=song.get("bpm"),
                          keyscale=song.get("key", ""), vocal_language="en", inference_steps=8, shift=3.0, seed=int(os.environ.get("ACE_SEED", "7")), thinking=thinking)
cfg = GenerationConfig(batch_size=1, use_random_seed=False, audio_format="mp3")
t1 = time.time()
try:
    r = generate_music(dit, llm, params, cfg, save_dir=str(out))
except Exception:
    traceback.print_exc(); sys.exit(1)
print(f"generated in {time.time() - t1:.0f}s, success={r.success}, error={r.error}", flush=True)
if r.success:
    src = pathlib.Path(r.audios[0]["path"])
    dst = out / (pathlib.Path(sys.argv[1]).stem + "-ace.mp3")
    src.rename(dst); print("wrote", dst, flush=True)
