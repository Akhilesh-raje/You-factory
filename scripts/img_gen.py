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
        self.order = (["gemini"] if self.key else []) + ["pollinations"]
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
        for model in ("flux", "turbo"):
            url = f"https://image.pollinations.ai/prompt/{q}?width=832&height=1472&model={model}&nologo=true&seed={seed}"
            for attempt in range(2):
                try:
                    b = _req(url, timeout=240)
                    if len(b) > 20000 and (b[:3] == b"\xff\xd8\xff" or b[:4] == b"\x89PNG"):
                        open(out, "wb").write(b); return f"pollinations:{model}"
                    last = f"{model}: not an image ({b[:80]!r})"
                except urllib.error.HTTPError as e:
                    last = f"{model}: HTTP {e.code} {e.read()[:120]!r}"
                    time.sleep(15)
                except Exception as e:  # noqa: BLE001
                    last = f"{model}: {e}"; time.sleep(8)
        raise RuntimeError(last or "pollinations failed")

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
                if self.fails[p] >= 2:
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
