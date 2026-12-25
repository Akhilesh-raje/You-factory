"""Shared helpers for the YTT factory: config, state, HTTP, the free LLM (Gemini -> OpenRouter fallback),
Wikipedia and Wikimedia Commons. Standard library only."""
import ast
import json, os, pathlib, re, time, urllib.parse, urllib.request, urllib.error

ROOT = pathlib.Path(__file__).resolve().parent.parent          # the video project (empires-of-africa)
FACTORY = pathlib.Path(__file__).resolve().parent
CFG = json.loads((FACTORY / "config.json").read_text(encoding="utf-8"))

# Several channels run on this one engine. CHANNEL (env) picks one: "main" is the original Polo
# channel (settings in factory/config.json, memory in factory/state/). Any other channel lives in
# channels/<name>/: its config.json overrides the base settings, its own wishlist.txt, and its
# memory goes to factory/state/<name>/ - so channels never share topics, replies or playlists.
CHANNEL = (os.environ.get("CHANNEL") or "main").strip() or "main"
if CHANNEL != "main":
    _over = json.loads((ROOT / "channels" / CHANNEL / "config.json").read_text(encoding="utf-8"))
    for _k, _v in _over.items():
        CFG[_k] = {**CFG[_k], **_v} if isinstance(_v, dict) and isinstance(CFG.get(_k), dict) else _v
STATE = FACTORY / "state" if CHANNEL == "main" else FACTORY / "state" / CHANNEL
WISHLIST = FACTORY / "wishlist.txt" if CHANNEL == "main" else ROOT / "channels" / CHANNEL / "wishlist.txt"
STATE_F = STATE / "published.json"


def log(msg):
    print(f"[factory {time.strftime('%H:%M:%S')}] {msg}", flush=True)


def state():
    return json.loads(STATE_F.read_text(encoding="utf-8")) if STATE_F.exists() else []


SKIP_F = STATE / "skipped.json"


def skipped():
    """Topics that turned out unusable (too little Wikipedia text / too few free photos)."""
    return json.loads(SKIP_F.read_text(encoding="utf-8")) if SKIP_F.exists() else []


def add_skipped(topic, reason):
    s = skipped() + [{"topic": topic, "reason": str(reason)[:200], "date": time.strftime("%Y-%m-%d")}]
    SKIP_F.parent.mkdir(parents=True, exist_ok=True)
    SKIP_F.write_text(json.dumps(s[-300:], ensure_ascii=False, indent=1), encoding="utf-8")


def brain():
    """The rules the AI must follow: the main brain (all channels) + this channel's own brain.
    factory/brain.md, plus factory/brain_main.md (main) or channels/<name>/brain.md."""
    parts = []
    for f in (FACTORY / "brain.md",
              FACTORY / "brain_main.md" if CHANNEL == "main" else ROOT / "channels" / CHANNEL / "brain.md"):
        if f.exists():
            parts.append(f.read_text(encoding="utf-8").strip())
    return "\n\n".join(parts)


def trending_now(n=80):
    """What people are curious about right now: yesterday's most-read Wikipedia articles (Wikimedia's
    official pageviews API - free, no scraping), for each language in config "trending_wiki" (default en)."""
    import datetime as _dt
    out = []
    skip = ("Main_Page", "Special:", "Wikipedia:", "Portal:", "File:", "Help:", "Talk:", "Template:",
            "मुखपृष्ठ", "विशेष:", "विकिपीडिया:")
    for lang in CFG.get("trending_wiki", ["en"]):
        for back in (1, 2):
            d = _dt.date.today() - _dt.timedelta(days=back)
            try:
                r = http(f"https://wikimedia.org/api/rest_v1/metrics/pageviews/top/{lang}.wikipedia/all-access/{d:%Y/%m/%d}", timeout=60, tries=2)
                arts = r["items"][0]["articles"]
                out += [a["article"].replace("_", " ") for a in arts if not a["article"].startswith(skip) and a["article"] != "-"][:n]
                break
            except Exception as e:  # noqa: BLE001  not published yet for yesterday / API down
                log(f"trending {lang}: {d} unavailable ({str(e)[:100]})")
    return out[: n * 2]


def news_now(n=60):
    """Today's headlines from the RSS feeds in config "news_feeds" (public feeds, read like any news
    reader; only headlines are used, as signals for "the story behind the news" topics)."""
    import xml.etree.ElementTree as ET
    out = []
    for url in CFG.get("news_feeds", []):
        try:
            root = ET.fromstring(http(url, raw=True, timeout=60, tries=2))
            out += [re.sub(r"\s+-\s+[^-]+$", "", (i.findtext("title") or "")).strip() for i in root.iter("item")][:n]
        except Exception as e:  # noqa: BLE001
            log(f"news feed unavailable ({str(e)[:100]})")
    return [t for t in dict.fromkeys(out) if t][: n * 2]


def _series_state(cfg):
    import random
    f = STATE / "series.json"
    s = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    regions, per = cfg["regions"], cfg.get("per_region", 10)
    s.setdefault("counts", {}); s.setdefault("cycle", 1)
    if "idx" in s and "order" not in s:  # older format: 10 in a row per region
        s["order"], s["pos"] = list(regions), s.get("idx", 0) % len(regions)
    left = [r for r in regions if s["counts"].get(r, 0) < per]
    if not left:  # every region has its N videos: start the whole series again
        s["counts"], s["cycle"], left = {}, s["cycle"] + 1, list(regions)
    if not cfg.get("shuffle"):
        s.setdefault("order", list(regions)); s.setdefault("pos", 0)
    elif not s.get("order") or s.get("pos", 0) >= len(s["order"]) or s["order"][s["pos"]] not in left:
        rest = [r for r in s.get("order", [])[s.get("pos", 0):] if r in left]
        if rest:
            s["order"], s["pos"] = rest, 0
        else:  # new shuffled round through every region that still needs videos
            s["order"], s["pos"] = random.sample(left, len(left)), 0
    return f, s


def series_now():
    """A channel can run in SERIES mode (config "series"): it works through a list of regions (e.g. every
    Indian state and UT), N videos each, then starts the cycle again. With "shuffle": true every video is
    a NEW region in a shuffled order (one round through all regions, then another, until each has N).
    Without it: N videos of one region in a row. With "news_every": k, every k-th published video is a
    news explainer instead. Returns {"region", "n", "of", "cycle"} / {"news": True, ...} / None."""
    cfg = CFG.get("series")
    if not cfg or not cfg.get("regions"):
        return None
    k = cfg.get("news_every")
    if k and len(state()) % k == k - 1:
        return {"news": True, "region": "News Explained", "n": 0, "of": 0, "cycle": 0}
    f, s = _series_state(cfg)
    if cfg.get("shuffle"):
        region = s["order"][s["pos"]]
    else:
        region = s["order"][s["pos"] % len(s["order"])]
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(s, indent=1, ensure_ascii=False), encoding="utf-8")
    return {"region": region, "n": s["counts"].get(region, 0) + 1, "of": cfg.get("per_region", 10), "cycle": s["cycle"]}


def series_advance(region=None):
    """Called once a series video was really published: count it for its region and move on (next
    region in the shuffled order; or, without shuffle, the next region after N in a row)."""
    cfg = CFG.get("series")
    if not cfg or not cfg.get("regions"):
        return
    f, s = _series_state(cfg)
    region = region or s["order"][s["pos"] % len(s["order"])]
    s["counts"][region] = s["counts"].get(region, 0) + 1
    if cfg.get("shuffle"):
        if s["order"][s["pos"]] == region:
            s["pos"] += 1
    elif s["counts"][region] >= cfg.get("per_region", 10):
        s["pos"] += 1
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(s, indent=1, ensure_ascii=False), encoding="utf-8")


def display_font():
    """Font for thumbnails, covers and Instagram cards: config "font_file" (e.g. a Devanagari font for
    a Hindi channel), else Anton."""
    f = CFG.get("font_file")
    p = ROOT / f if f else ROOT / "src" / "fonts" / "Anton-Regular.ttf"
    return p if p.exists() else ROOT / "src" / "fonts" / "Anton-Regular.ttf"


def text_overlay(path, size, lines, box_pad=22):
    """Transparent PNG with boxed headline lines, drawn with Pillow (it shapes Hindi matras correctly,
    ffmpeg drawtext does not). lines = [(text, font_size, rgb, x or None to centre, y)]; a line too wide
    for the picture is shrunk until it fits."""
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for text, fs, color, x, y in lines:
        room = size[0] - 2 * (box_pad + 20) if x is None else size[0] - x - box_pad - 20
        f = ImageFont.truetype(str(display_font()), fs)
        while fs > 24 and d.textlength(text, font=f) > room:
            fs -= 4
            f = ImageFont.truetype(str(display_font()), fs)
        left = (size[0] - d.textlength(text, font=f)) / 2 if x is None else x
        box = d.textbbox((left, y), text, font=f)
        d.rectangle([box[0] - box_pad, box[1] - box_pad, box[2] + box_pad, box[3] + box_pad], fill=(0, 0, 0, 217))
        d.text((left, y), text, font=f, fill=color)
    im.save(path)


def cut_words(s, limit):
    """Shorten to at most `limit` characters without cutting a word in half."""
    s = " ".join(str(s).split())
    if len(s) <= limit:
        return s
    head = s[:limit + 1]
    return head.rsplit(" ", 1)[0] if " " in head else s[:limit]


def card_text(c):
    """Carousel card as plain text: the model sometimes returns {"card": "..."} instead of a string."""
    if isinstance(c, str) and c.strip().startswith("{"):
        try:
            c = ast.literal_eval(c.strip())
        except (ValueError, SyntaxError):
            pass
    if isinstance(c, dict):
        c = next((v for v in c.values() if isinstance(v, str)), "")
    return str(c).strip()


def headline(s, extra=""):
    """Text for big on-image titles: UPPERCASE Latin for English channels; Hindi (no capital letters)
    keeps its own script plus digits and basic punctuation."""
    s = s or ""
    if CFG.get("script") == "devanagari":
        return re.sub(r"[^\u0900-\u097FA-Za-z0-9 ?!%,.-" + re.escape(extra) + "]", "", s).strip()
    return re.sub(r"[^A-Z0-9 ?!$%,.&-" + re.escape(extra) + "]", "", s.upper()).strip()


def learnings():
    """Lessons from how past videos performed (written daily by scripts/learn.py), or ""."""
    f = STATE / "learnings.json"
    try:
        return json.loads(f.read_text(encoding="utf-8")).get("lessons", "") if f.exists() else ""
    except Exception:  # noqa: BLE001
        return ""


def save_state(s):
    STATE_F.parent.mkdir(parents=True, exist_ok=True)
    STATE_F.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")


# Wikimedia's User-Agent policy: name the tool and give a real way to reach its operator. The repo URL
# is that contact; a placeholder e-mail ("CHANGE-ME@...") looks fake and is left out.
_MAIL = CFG.get("contact_email", "")
_MAIL = "" if (not _MAIL or "change-me" in _MAIL.lower() or "example." in _MAIL.lower()) else f"; {_MAIL}"
UA = {"User-Agent": f"PoloHistoryFactory/1.1 (educational history videos; +https://github.com/{os.environ.get('GITHUB_REPOSITORY', 'Akhilesh-raje/You-factory')}{_MAIL}) python-urllib",
      "Referer": "https://commons.wikimedia.org/"}


def http(url, data=None, headers=None, timeout=120, raw=False, tries=6, retry_codes=(429, 500, 502, 503, 504)):
    h = {**UA, **(headers or {})}
    body = json.dumps(data).encode() if isinstance(data, (dict, list)) else data
    if body is not None:
        h.setdefault("Content-Type", "application/json")
    for i in range(tries):
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, data=body, headers=h), timeout=timeout).read()
            return r if raw else json.loads(r)
        except urllib.error.HTTPError as e:
            if e.code == 403 and i == 0:
                # Wikimedia's CDN sometimes blocks shared cloud IPs (GitHub Actions included)
                # outright for every request, not just transiently - one quick retry, then
                # give up fast so a blocked IP doesn't burn 30+ minutes retrying every photo.
                time.sleep(4)
                continue
            if e.code in retry_codes and i < tries - 1:
                time.sleep(min(90, 10 * (i + 1)))
                continue
            raise RuntimeError(f"HTTP {e.code} for {url.split('?')[0]}: {e.read()[:2000]!r}")
        except (urllib.error.URLError, TimeoutError) as e:
            if i < tries - 1:
                time.sleep(10 * (i + 1)); continue
            raise RuntimeError(f"network error for {url.split('?')[0]}: {e}")


# ---------------------------------------------------------------- LLM
def _repair_json(text):
    """Last resort for a response that got cut off mid-object (hit the token limit, or the
    model just trailed off). Walks it char by char tracking open strings/arrays/objects and
    the last position where we sat cleanly between two values (an ok point to cut at).
    Tries closing everything right where the text ends first (keeps the most content);
    if that still isn't valid JSON, falls back to cutting at the last ok point instead
    (drops only the dangling, unparseable tail)."""
    stack, in_str, esc, last_ok = [], False, False, 0
    for i, c in enumerate(text):
        if in_str:
            if esc: esc = False
            elif c == "\\": esc = True
            elif c == '"': in_str = False; last_ok = i + 1
            continue
        if c == '"': in_str = True
        elif c in "{[": stack.append(c)
        elif c in "}]":
            if stack: stack.pop()
            last_ok = i + 1
        elif c == ",": last_ok = i  # cut before a trailing comma, not after it
        elif c not in " \t\n\r": last_ok = i + 1

    def close(base, open_stack):
        out = base
        for c in reversed(open_stack):
            out += "}" if c == "{" else "]"
        return out

    attempt = text.rstrip()
    if in_str:
        attempt += '"'
    else:
        attempt = attempt.rstrip(",")
    try:
        return json.loads(close(attempt, stack))
    except json.JSONDecodeError:
        pass
    cut = text[:last_ok].rstrip().rstrip(",")
    return json.loads(close(cut, stack))


def _patch_stray_quotes(text, max_fixes=300):
    """Fixes two things the weaker free model does, one JSONDecodeError at a time, each time
    re-parsing to find the next one:
    1. a narration string containing its own un-escaped double quote (he called it "freedom"),
       which ends the JSON string early - json reports "Expecting ',' / ':' delimiter" right at
       that quote; escaping it recovers almost all of these without guessing at content.
    2. a trailing comma before a closing bracket ({"a":1,} or [1,2,]) - json reports "Expecting
       property name enclosed in double quotes" (object) or "Expecting value" (array) right
       after the comma; dropping that one comma is always a safe, meaning-preserving fix."""
    for _ in range(max_fixes):
        try:
            return json.loads(text, strict=False)
        except json.JSONDecodeError as e:
            # json reports the position of the next real token; walk back over whitespace
            # to the thing right before it, which is the stray quote/comma that caused this
            # (the parser was happy with everything up to and including it).
            q = e.pos - 1
            while q >= 0 and text[q] in " \t\n\r":
                q -= 1
            if "delimiter" in e.msg and q >= 0 and text[q] == '"':
                text = text[:q] + '\\"' + text[q + 1:]
                continue
            # Trailing comma before a closing bracket: older json (3.12, what CI runs) reports
            # it as "Expecting property name enclosed in double quotes" / "Expecting value" with
            # e.pos AFTER the comma (so the walk-back above lands on it, at q); newer json (3.13+)
            # reports "Illegal trailing comma ..." with e.pos AT the comma itself. Check both spots.
            if "property name" in e.msg or "Expecting value" in e.msg or "trailing comma" in e.msg:
                p = e.pos if 0 <= e.pos < len(text) and text[e.pos] == "," else q
                if p >= 0 and p < len(text) and text[p] == ",":
                    text = text[:p] + text[p + 1:]
                    continue
            raise
    raise json.JSONDecodeError("too many stray quotes/commas to patch", text, 0)


def _parse_json(text):
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        return json.loads(text, strict=False)
    except json.JSONDecodeError:
        pass
    a = min([i for i in (text.find("{"), text.find("[")) if i >= 0] or [0])
    b = max(text.rfind("}"), text.rfind("]"))
    body = text[a:b + 1]
    try:
        return json.loads(body, strict=False)
    except json.JSONDecodeError:
        pass
    try:
        return _patch_stray_quotes(body)
    except json.JSONDecodeError:
        return _repair_json(text[a:])


_DEAD_MODELS = set()  # out of daily quota / not available to this key: skip for the rest of the run


_OR_MODELS = None


def _openrouter_models():
    """Free OpenRouter models come and go every few weeks, so a fixed list goes stale. Use the
    configured ones that still exist, then the free models with the biggest context window."""
    global _OR_MODELS
    if _OR_MODELS is None:
        want = CFG["llm"].get("openrouter_models", [])
        try:
            data = http("https://openrouter.ai/api/v1/models", timeout=60, tries=2).get("data", [])
            free = [m for m in data if str(m.get("id", "")).endswith(":free") and int(m.get("context_length") or 0) >= 32000]
            ids = {m["id"] for m in free}
            big = [m["id"] for m in sorted(free, key=lambda m: -int(m.get("context_length") or 0))]
            _OR_MODELS = ([w for w in want if w in ids] + [b for b in big if b not in want])[:4]
            log(f"openrouter free models: {', '.join(_OR_MODELS) or 'none'}")
        except Exception as e:  # noqa: BLE001  list unavailable: fall back to the configured ones
            log(f"openrouter model list unavailable ({str(e)[:100]}); using config")
            _OR_MODELS = want
    return _OR_MODELS


def llm_json(prompt, system="", max_tokens=16000, temperature=0.7, cheap=False):
    """Ask the free models for JSON. Tries each Gemini model in config, then OpenRouter free models.
    Every Gemini model has its OWN free daily quota, so listing several multiplies what we can use
    per day. cheap=True (search queries, fact-check) tries the lite models first, saving the strong
    models' small daily quota for the script itself. A model that says its DAILY quota is used up,
    or that doesn't exist for this key, is skipped for the rest of the run instead of being retried
    (each retry of a dead model used to waste ~100 s)."""
    errors = []
    gkey = os.environ.get("GEMINI_API_KEY")
    models = list(CFG["llm"]["gemini_models"]) if gkey else []
    if cheap:
        models = [m for m in models if "lite" in m] + [m for m in models if "lite" not in m]
    for model in models:
        if model in _DEAD_MODELS:
            continue
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model + ('-exp' if '2.0' in model and 'exp' not in model else '')}:generateContent?key={gkey}"
            body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
                    "generationConfig": {"responseMimeType": "application/json", "temperature": temperature,
                                         "maxOutputTokens": max_tokens}}
            if system:
                body["systemInstruction"] = {"parts": [{"text": system}]}
            for minute_retry in range(3):
                try:
                    r = http(url, body, timeout=300, tries=4, retry_codes=(500, 502, 503, 504))
                    break
                except RuntimeError as e:
                    msg = str(e)
                    if "HTTP 404" in msg or ("HTTP 400" in msg and "not found" in msg.lower()):
                        _DEAD_MODELS.add(model); raise
                    if "HTTP 429" in msg:
                        if "PerDay" in msg or "per day" in msg.lower() or minute_retry == 2:
                            _DEAD_MODELS.add(model); raise
                        time.sleep(35)  # per-minute limit: wait it out, same model
                        continue
                    raise
            cand = r["candidates"][0]
            text = "".join(p.get("text", "") for p in cand["content"]["parts"])
            if cand.get("finishReason") == "MAX_TOKENS":
                log(f"  ! gemini/{model} hit the {max_tokens}-token limit; repairing truncated JSON")
            log(f"LLM ok: gemini/{model}")
            return _parse_json(text)
        except Exception as e:  # noqa: BLE001  try the next model
            errors.append(f"gemini/{model}: {str(e)[:200]}")
    okey = os.environ.get("OPENROUTER_API_KEY")
    for model in _openrouter_models() if okey else []:
        try:
            msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
            body = {"model": model, "messages": msgs, "temperature": temperature, "max_tokens": max_tokens}
            if "toolcall" not in model:
                body["response_format"] = {"type": "json_object"}
            r = http("https://openrouter.ai/api/v1/chat/completions", body,
                     headers={"Authorization": f"Bearer {okey}", "X-Title": "YTT Factory"}, timeout=300, tries=5)
            content = (r["choices"][0]["message"].get("content") or "").strip()
            if not content:
                raise ValueError("empty response")
            log(f"LLM ok: openrouter/{model}")
            return _parse_json(content)
        except Exception as e:  # noqa: BLE001
            errors.append(f"openrouter/{model}: {str(e)[:200]}")
    if not errors and _DEAD_MODELS:
        errors = [f"every Gemini model is out of its free daily quota or unavailable ({', '.join(sorted(_DEAD_MODELS))}); quota resets at midnight Pacific"]
    raise RuntimeError("All free LLMs failed:\n  " + "\n  ".join(errors or ["no GEMINI_API_KEY / OPENROUTER_API_KEY set"]))


# ---------------------------------------------------------------- Wikipedia / Commons
WP = "https://en.wikipedia.org/w/api.php?"
CM = "https://commons.wikimedia.org/w/api.php?"
OK_LICENCES = re.compile(r"^(public domain|pd|cc0|cc by(-sa)?( \d\.\d)?|no restrictions|attribution)", re.I)
BAD_EXT = (".svg", ".webm", ".ogv", ".ogg", ".pdf", ".djvu", ".gif", ".mp3", ".wav", ".stl")


def wiki_text(titles, max_chars=16000):
    """Plain-text extracts of Wikipedia pages (redirects followed)."""
    out = []
    for t in titles:
        r = http(WP + urllib.parse.urlencode({"action": "query", "prop": "extracts", "explaintext": 1, "redirects": 1,
                                              "titles": t, "format": "json", "formatversion": 2}))
        for p in r["query"]["pages"]:
            if p.get("extract"):
                out.append(f"### {p['title']}\n{p['extract']}")
    text = "\n\n".join(out)
    text = re.sub(r"\n==+ (See also|References|Further reading|External links|Notes|Bibliography) ==+[\s\S]*?(?=\n### |\Z)", "", text)
    return text[:max_chars]


def wiki_images(titles):
    files = []
    for t in titles:
        r = http(WP + urllib.parse.urlencode({"action": "query", "prop": "images", "imlimit": 60, "redirects": 1,
                                              "titles": t, "format": "json", "formatversion": 2}))
        for p in r["query"]["pages"]:
            files += [i["title"] for i in p.get("images", [])]
    return files


def commons_search(q, n=12):
    r = http(CM + urllib.parse.urlencode({"action": "query", "list": "search", "srsearch": q, "srnamespace": 6,
                                          "srlimit": n, "format": "json", "formatversion": 2}))
    if "query" not in r:
        log(f"  commons search {q!r} returned no results block: {str(r.get('error') or r)[:200]}")
    return [s["title"] for s in (r.get("query") or {}).get("search", [])]


THUMB_STEPS = (1920, 1280, 960)  # Wikimedia's standard sizes; anything else (or the original) gets 403/429


def std_thumb(url, width):
    """Resized copy at the biggest STANDARD width the image has. Wikimedia blocks automated downloads
    of original files and of non-standard sizes from cloud servers ("Please honor our robot policy")."""
    m = re.match(r"(https://upload\.wikimedia\.org/wikipedia/commons)/([0-9a-f]/[0-9a-f]{2})/([^/]+)$", url)
    step = next((s for s in THUMB_STEPS if width > s), None)
    if not m or not step:
        return url
    base, h, name = m.groups()
    suffix = ".png" if name.lower().endswith((".svg", ".tif", ".tiff")) else ""
    return f"{base}/thumb/{h}/{name}/{step}px-{name}{suffix}"


def commons_info(file_titles):
    """Licence, author, description, size and a 1920px URL for up to 50 'File:...' titles per call."""
    res = {}
    titles = [t for t in dict.fromkeys(file_titles) if not t.lower().endswith(BAD_EXT)]
    for i in range(0, len(titles), 45):
        r = http(CM + urllib.parse.urlencode({"action": "query", "titles": "|".join(titles[i:i + 45]), "prop": "imageinfo",
                                              "iiprop": "url|size|extmetadata", "iiurlwidth": 1920, "format": "json",
                                              "formatversion": 2}))
        for p in r["query"].get("pages", []):
            ii = (p.get("imageinfo") or [None])[0]
            if not ii:
                continue
            m = ii.get("extmetadata", {})
            lic = m.get("LicenseShortName", {}).get("value", "")
            if not OK_LICENCES.match(lic.strip()) or "nc" in lic.lower() or "nd" in lic.lower().split():
                continue
            strip = lambda s: re.sub(r"\s+", " ", re.sub("<[^>]+>", "", s or "")).strip()
            if ii.get("width", 0) < 960:  # smallest standard thumbnail size that still looks good in HD
                continue
            res[p["title"]] = {
                "file": p["title"].removeprefix("File:"), "license": lic,
                "artist": (strip(m.get("Artist", {}).get("value")) or "unknown")[:70],
                "desc": strip(m.get("ImageDescription", {}).get("value") or m.get("ObjectName", {}).get("value"))[:140],
                "date": strip(m.get("DateTimeOriginal", {}).get("value"))[:20],
                "url": std_thumb(ii["url"], ii.get("width", 0)), "w": ii.get("width", 0), "h": ii.get("height", 0),
            }
        time.sleep(1)
    return res


def slug(s, n=40):
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:n] or "x"
