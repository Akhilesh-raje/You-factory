"""
Photoreal stills on the free GitHub runner (CPU): RealVisXL V5 Lightning (SDXL, 5 steps). No key, no quota.
  python scripts/img_sdxl.py <prompts.json> <out_dir> [index ...]      prompts.json = {"style": "...", "negative": "...", "prompts": ["...", ...]}
Writes out_dir/img_<index>.jpg (768x1344) and prints the time each picture took.
"""
import json, os, sys, time
import torch
from diffusers import StableDiffusionXLPipeline, DPMSolverMultistepScheduler
spec = json.load(open(sys.argv[1], encoding="utf-8")); out = sys.argv[2]; os.makedirs(out, exist_ok=True)
idx = [int(a) for a in sys.argv[3:]] or list(range(len(spec["prompts"])))
torch.set_num_threads(os.cpu_count() or 4)
MODEL = os.environ.get("SDXL_MODEL", "SG161222/RealVisXL_V5.0_Lightning")
t0 = time.time()
try:
    pipe = StableDiffusionXLPipeline.from_pretrained(MODEL, torch_dtype=torch.float32, variant="fp16", use_safetensors=True)
except Exception as e:  # noqa: BLE001
    print("fp16 variant not found:", str(e)[:120], flush=True)
    pipe = StableDiffusionXLPipeline.from_pretrained(MODEL, torch_dtype=torch.float32, use_safetensors=True)
pipe.scheduler = DPMSolverMultistepScheduler.from_config(pipe.scheduler.config, use_karras_sigmas=True, algorithm_type="sde-dpmsolver++")
pipe.vae.enable_tiling(); pipe.set_progress_bar_config(disable=True)
print(f"model ready in {time.time() - t0:.0f}s", flush=True)
W, H = int(os.environ.get("IMG_W", "768")), int(os.environ.get("IMG_H", "1344"))
for i in idx:
    if not spec["prompts"][i].strip(): continue          # an archive picture, made by archive_fetch.py
    t = time.time()
    p = f'{spec["prompts"][i]}. {spec.get("style", "")}'
    im = pipe(prompt=p, negative_prompt=spec.get("negative", ""), num_inference_steps=int(os.environ.get("IMG_STEPS", "5")), guidance_scale=1.5,
              width=W, height=H, generator=torch.Generator().manual_seed(1000 + i)).images[0]
    im.save(f"{out}/img_{i}.jpg", quality=95)
    print(f"image {i} in {time.time() - t:.0f}s", flush=True)
