"""Real public-domain pictures for story shots (museum art, old engravings, portraits) - accurate, and no AI look.
  python scripts/archive_fetch.py spec.json out_dir
A shot in the spec's beats may be a dict instead of an AI prompt:
  {"archive": "search words", "source": "commons" | "met", "pick": 0, "focus": 0.5, "tag": "LONDON - 1536"}
Writes out_dir/img_<k>.jpg (1080x1920, cropped on the busiest part of the picture), credits.json and sheet.jpg (a contact sheet to check them).
Only public-domain / CC0 pictures are used (Wikimedia Commons, The Met Open Access)."""
import html, json, os, re, sys, time, urllib.parse, urllib.request, io
import numpy as np
from PIL import Image, ImageDraw
UA = {"User-Agent": "StoryFactory/1.0 (https://github.com/Akhilesh-raje/You-factory; open-data reader)"}
OW, OH = 1080, 1920   # set to 1920 x 1080 below for a "landscape" spec
PD = re.compile(r"public domain|^pd\b|^pd-|cc0|pdm|no known copyright", re.I)
strip = lambda s: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", s or ""))).strip()

def http(url, tries=4):
    for i in range(tries):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90).read()
        except Exception as e:  # noqa: BLE001
            print("  retry:", str(e)[:90], flush=True); time.sleep(2 + 3 * i)
    return None
def jget(url):
    b = http(url); return json.loads(b) if b else None

def commons(q):
    u = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrlimit": 25, "gsrsearch": q + " filetype:bitmap",
        "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 4500})
    for attempt in range(4):                 # the search sometimes answers empty or "rate limited": wait and ask again
        d = jget(u) or {}
        pages = sorted((d.get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
        if pages: break
        print("   empty answer, retrying:", str(d)[:140], flush=True); time.sleep(5 + 6 * attempt)
    for p in pages:
        ii = (p.get("imageinfo") or [{}])[0]; md = ii.get("extmetadata") or {}
        lic = strip((md.get("LicenseShortName") or {}).get("value"))
        if not PD.search(lic) or ii.get("mime") not in ("image/jpeg", "image/png"):
            print("   not usable (licence/type):", p["title"][:60], "|", lic[:25]); continue
        hay = " ".join(strip((md.get(x) or {}).get("value")) for x in ("ImageDescription", "ObjectName", "Categories", "Artist")) + " " + p["title"]
        yield {"hay": hay.lower(), "url": ii.get("thumburl") or ii.get("url"), "title": re.sub(r"^File:|\.\w+$", "", p["title"]),
               "artist": strip((md.get("Artist") or {}).get("value"))[:60], "lic": lic, "page": ii.get("descriptionurl", "")}

def met(q):
    d = jget("https://collectionapi.metmuseum.org/public/collection/v1/search?" + urllib.parse.urlencode({"hasImages": "true", "isPublicDomain": "true", "q": q})) or {}
    for oid in (d.get("objectIDs") or [])[:14]:
        o = jget(f"https://collectionapi.metmuseum.org/public/collection/v1/objects/{oid}") or {}
        if o.get("isPublicDomain") and o.get("primaryImage"):
            yield {"hay": " ".join(str(o.get(x) or "") for x in ("title", "artistDisplayName", "objectName", "culture", "period", "tags")).lower(), "url": o["primaryImage"], "title": (o.get("title") or "")[:70], "artist": o.get("artistDisplayName") or o.get("culture") or "",
                   "lic": "CC0 (The Met Open Access)", "page": o.get("objectURL", "")}

def compose(im):
    from PIL import ImageFilter, ImageEnhance
    w, h = im.size; k = max(OW / w, OH / h)
    bg = im.resize((int(w * k) + 1, int(h * k) + 1)); x0 = (bg.width - OW) // 2; y0 = int((bg.height - OH) * 0.15)
    bg = ImageEnhance.Brightness(bg.crop((x0, y0, x0 + OW, y0 + OH)).filter(ImageFilter.GaussianBlur(38))).enhance(0.45)
    fh = int(OH * 0.94); fw = int(w * fh / h); fg = im.resize((fw, fh), Image.LANCZOS)
    bg.paste(fg, ((OW - fw) // 2, (OH - fh) // 2)); return bg

def crop(im, focus=None):
    w, h = im.size; tgt = OW / OH
    if OW > OH and w / h < 1.2 and h >= 0.5 * OH: return compose(im)   # a portrait in a landscape frame
    cw, ch = (int(round(h * tgt)), h) if w / h > tgt else (w, int(round(w / tgt)))
    if ch < 0.36 * OH or cw < 0.37 * OW: return None          # too small to fill the frame sharply
    g = np.asarray(im.convert("L").resize((max(1, w // 4), max(1, h // 4))), np.float32)
    gy, gx = np.gradient(g); e = np.hypot(gx, gy)
    horiz = cw < w
    prof = e.sum(0) if horiz else e.sum(1)
    win = max(1, (cw if horiz else ch) // 4)
    c = np.convolve(prof, np.ones(win), "valid"); mid = (len(c) - 1) / 2
    score = c * (1 - 0.25 * np.abs(np.arange(len(c)) - mid) / max(1, mid))   # the busiest part, a little biased to the middle
    i = int(np.argmax(score)) if focus is None else int(round(float(focus) * (len(c) - 1)))
    x0, y0 = (min(i * 4, w - cw), 0) if horiz else (0, min(i * 4, h - ch))
    return im.crop((x0, y0, x0 + cw, y0 + ch)).resize((OW, OH), Image.LANCZOS)

spec = json.load(open(sys.argv[1], encoding="utf-8")); out = sys.argv[2]; os.makedirs(out, exist_ok=True)
if spec.get("format") == "landscape": OW, OH = 1920, 1080
flat = [s for b in spec["beats"] for s in b["shots"]]
credits, missing = [], []
for k, s in enumerate(flat):
    if not isinstance(s, dict) or not s.get("archive"): continue
    src = {"commons": commons, "met": met}[s.get("source", "commons")]; want = int(s.get("pick", 0)); got = 0
    qs = s["archive"] if isinstance(s["archive"], list) else [s["archive"]]
    print(f"shot {k}: {qs!r} via {s.get('source', 'commons')}", flush=True)
    def cands():
        for q in qs:
            toks = re.findall(r"[a-z]{4,}", q.lower()); must = [m.lower() for m in s.get("must", [])]
            for c in src(q):          # the picture's own text must really be about the subject (a search hit alone is not enough)
                ok = all(m in c["hay"] for m in must) if must else sum(t in c["hay"] for t in toks) >= max(1, (len(toks) + 1) // 2)
                if ok and not any(a.lower() in c["hay"] for a in s.get("avoid", [])): yield c
                else: print("   off-topic:", c["title"][:60])
    for cand in cands():
        b = http(cand["url"])
        if not b: continue
        try: im = Image.open(io.BytesIO(b)).convert("RGB")
        except Exception: continue
        if s.get("box"):                                   # [x0, y0, x1, y1] as fractions: leave out margins / captions printed on the picture
            bw, bh = im.size; x0, y0, x1, y1 = s["box"]; im = im.crop((int(x0 * bw), int(y0 * bh), int(x1 * bw), int(y1 * bh)))
        res = crop(im, s.get("focus"))
        if res is None: print("  skip (too small):", cand["title"][:60]); continue
        if got < want: got += 1; print("  skipped (pick):", cand["title"][:60]); continue
        if np.asarray(res.convert("HSV"))[..., 1].mean() < 30:   # black-and-white engraving: tint it like aged paper so it sits with the colour shots
            from PIL import ImageOps
            res = ImageOps.colorize(ImageOps.autocontrast(res.convert("L"), cutoff=1), black="#2b1c10", white="#f3e7cb", mid="#a58f6c").convert("RGB")
        res.save(f"{out}/img_{k}.jpg", quality=95)
        line = cand["title"].replace("_", " ") if s.get("source", "commons") == "commons" else ((cand["artist"] + " - " if cand["artist"] else "") + cand["title"])   # commons "artist" is often an uploader name
        credits.append({"k": k, "line": line[:80], "lic": cand["lic"], "page": cand["page"], "tag": s.get("tag", "")})
        print("  USED:", line[:80], "|", cand["lic"], f"| source {im.size}", flush=True); break
    else:
        missing.append(k); print("  NOTHING usable for shot", k, flush=True)
json.dump(credits, open(f"{out}/credits.json", "w"), indent=1, ensure_ascii=False)
if credits:                                                        # contact sheet to check the picks by eye
    tw, th = 216, 384; cols = min(6, len(credits)); rows = (len(credits) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw, rows * (th + 16)), "black"); d = ImageDraw.Draw(sheet)
    for n, c in enumerate(credits):
        t = Image.open(f"{out}/img_{c['k']}.jpg").resize((tw, th)); x, y = (n % cols) * tw, (n // cols) * (th + 16)
        sheet.paste(t, (x, y + 16)); d.text((x + 3, y + 2), f"{c['k']}: {c['line'][:34]}", fill="white")
    sheet.save(f"{out}/sheet.jpg", quality=85)
print("archive shots found:", len(credits), "missing:", missing)
json.dump(missing, open(f"{out}/missing.json", "w"))
nofb = [k for k in missing if not (isinstance(flat[k], dict) and flat[k].get("fallback"))]
print("shots that will be made by AI instead (fallback):", [k for k in missing if k not in nofb])
sys.exit(1 if nofb else 0)
