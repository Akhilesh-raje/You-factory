"""
Free text-to-image for the cinematic channels. Tries, in order, and sticks with the first one that works:
  1. Gemini image models (the same free GEMINI_API_KEY the factory already has)
  2. Pollinations (free, no key)
Standard library only.
  python scripts/img_gen.py --probe out_dir          # try every provider once, write a log (used to see what works)
  from img_gen import ImageGen; ImageGen().make(prompt, "x.jpg", seed=3)
"""
import base64, json, os, sys, time, urllib.error, urllib.parse, urllib.request

GEMINI_MODELS = ["gemini-2.5-flash-image", "gemini-3.1-flash-image", "gemini-3.1-flash-image-preview", "gemini-3.1-flash-lite-image", "gemini-3-pro-image"]


def _req(url, body=None, timeout=180, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    h = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) polo-factory", **(headers or {})}
    if body is not None:
        h["Content-Type"] = "application/json"
    return urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=timeout).read()


class ImageGen:
    def __init__(self):
        self.key = os.environ.get("GEMINI_API_KEY", "")
        self.order = (["gemini"] if self.key else []) + ["pollinations", "hf", "horde"]
        self.gem_model = None
        self.log = []; self.fails = {}

    def _gemini(self, prompt, out, seed):
        models = [self.gem_model] if self.gem_model else GEMINI_MODELS
        last = None; errs = []
        for m in models:
            body = {"contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"responseModalities": ["IMAGE", "TEXT"], "imageConfig": {"aspectRatio": "9:16"}}}
            for attempt in range(1):
                try:
                    r = json.loads(_req(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={self.key}", body))
                    for part in r["candidates"][0]["content"].get("parts", []):
                        d = part.get("inlineData") or part.get("inline_data")
                        if d and d.get("data"):
                            open(out, "wb").write(base64.b64decode(d["data"]))
                            self.gem_model = m
                            return f"gemini:{m}"
                    last = f"{m}: no image in reply ({str(r)[:160]})"; break
                except urllib.error.HTTPError as e:
                    msg = e.read().decode("utf-8", "replace")[:200]
                    last = f"{m}: HTTP {e.code} {msg}"; errs.append(last[:110])
                    break
                except Exception as e:  # noqa: BLE001
                    last = f"{m}: {e}"; break
        raise RuntimeError(" | ".join(errs) or last or "gemini failed")

    def _pollinations(self, prompt, out, seed):
        q = urllib.parse.quote(prompt[:900])
        last = None
        for attempt in range(9):
            model = "flux" if attempt % 3 != 2 else "turbo"
            url = f"https://image.pollinations.ai/prompt/{q}?width=720&height=1280&model={model}&nologo=true&seed={seed + attempt}"
            try:
                b = _req(url, timeout=240)
                if len(b) > 20000 and (b[:3] == b"\xff\xd8\xff" or b[:4] == b"\x89PNG"):
                    open(out, "wb").write(b); time.sleep(5); return f"pollinations:{model}"
                last = f"{model}: not an image ({b[:80]!r})"
            except urllib.error.HTTPError as e:
                last = f"{model}: HTTP {e.code} {e.read()[:100]!r}"
            except Exception as e:  # noqa: BLE001
                last = f"{model}: {e}"
            time.sleep(min(90, 15 + 12 * attempt))
        raise RuntimeError(last or "pollinations failed")

    def _hf(self, prompt, out, seed):
        """FLUX.1-schnell on a public Hugging Face Space (free anonymous quota; used when Pollinations is busy)."""
        base = "https://black-forest-labs-flux-1-schnell.hf.space/gradio_api"
        r = json.loads(_req(f"{base}/call/infer", {"data": [prompt[:900], int(seed), False, 768, 1344, 4]}, timeout=60))
        ev = r["event_id"]
        txt = _req(f"{base}/call/infer/{ev}", timeout=240).decode("utf-8", "replace")
        if "event: error" in txt or "event: complete" not in txt:
            raise RuntimeError("hf: " + txt[:160].replace("\n", " "))
        data = json.loads(txt.split("event: complete")[1].split("data:", 1)[1].strip().split("\n")[0])
        url = data[0]["url"] if isinstance(data[0], dict) else data[0]
        open(out, "wb").write(_req(url, timeout=120))
        return "hf:flux-schnell"

    def _horde(self, prompt, out, seed):
        """Stable Horde, anonymous: free community GPUs, slower (queue), a last resort."""
        import subprocess
        h = {"apikey": "0000000000", "Client-Agent": "polo-factory:1:none"}
        body = {"prompt": prompt[:900] + " ### cartoon, painting, text, watermark, deformed, ugly", "nsfw": False, "r2": False, "shared": False,
                "models": ["Realistic Vision V6.0 B1", "Deliberate", "stable_diffusion"],
                "params": {"sampler_name": "k_euler_a", "cfg_scale": 6, "width": 576, "height": 1024, "steps": 30, "n": 1, "seed": str(seed), "karras": True}}
        rid = json.loads(_req("https://stablehorde.net/api/v2/generate/async", body, headers=h))["id"]
        for _ in range(90):
            time.sleep(8)
            st = json.loads(_req(f"https://stablehorde.net/api/v2/generate/status/{rid}", headers=h))
            if st.get("done") and st.get("generations"):
                img = st["generations"][0]["img"]
                raw = _req(img) if img.startswith("http") else base64.b64decode(img)
                open(out + ".webp", "wb").write(raw)
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", out + ".webp", "-q:v", "2", out], check=True)
                return "horde"
            if st.get("faulted"):
                break
        raise RuntimeError("horde: no image in time")

    def make(self, prompt, out, seed=1):
        errs = []
        for p in list(self.order):
            try:
                used = getattr(self, "_" + p)(prompt, out, seed)
                self.order = [p] + [x for x in self.order if x != p]   # stick with what works
                self.log.append(f"OK   {used}  {prompt[:60]}")
                return used
            except Exception as e:  # noqa: BLE001
                errs.append(f"{p}: {e}")
                self.log.append(f"FAIL {p}: {str(e)[:400]}")
                self.fails[p] = self.fails.get(p, 0) + 1
                if self.fails[p] >= (1 if p == "gemini" else 3):
                    self.order = [x for x in self.order if x != p] + [p]   # stop trying a provider that keeps failing first
        raise RuntimeError("; ".join(errs))


def probe(outdir):
    os.makedirs(outdir, exist_ok=True)
    lines = []
    key = os.environ.get("GEMINI_API_KEY", "")
    if key:
        try:
            r = json.loads(_req(f"https://generativelanguage.googleapis.com/v1beta/models?pageSize=200&key={key}"))
            names = [m["name"] for m in r.get("models", []) if any(s in m["name"] for s in ("image", "imagen", "veo"))]
            lines.append("gemini models with image/video: " + ", ".join(names))
        except Exception as e:  # noqa: BLE001
            lines.append(f"gemini model list failed: {e}")
    else:
        lines.append("no GEMINI_API_KEY")
    g = ImageGen()
    for p in ["gemini", "pollinations"]:
        if p == "gemini" and not key:
            continue
        try:
            u = getattr(g, "_" + p)("1990s TV drama still, young woman in a camel coat walking down a snowy New York street at dusk, warm shop windows, 35mm film grain, cinematic, photorealistic", os.path.join(outdir, f"probe_{p}.jpg"), 7)
            lines.append(f"{p}: WORKS ({u})")
        except Exception as e:  # noqa: BLE001
            lines.append(f"{p}: FAILED {str(e)[:300]}")
    open(os.path.join(outdir, "probe.txt"), "w").write("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__" and len(sys.argv) > 2 and sys.argv[1] == "--probe":
    probe(sys.argv[2])
