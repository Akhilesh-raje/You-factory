"""Automatic quality gate: replaces your manual review. It repairs what it can (bad cue words, unknown
country names, far-flung countries in a map's focus, missing or repeated photos) and rejects what it can't
(too short, too few chapters), so a broken episode is never rendered or uploaded."""
import json, re
from collections import Counter
from common import CFG, ROOT

BAD_FOCUS = {"france", "netherlands", "united states of america", "russia", "chile", "denmark", "norway", "ecuador",
             "kiribati", "fiji", "new zealand", "portugal", "spain", "united kingdom"}
ALIASES = {"usa": "United States of America", "united states": "United States of America", "uk": "United Kingdom",
           "britain": "United Kingdom", "great britain": "United Kingdom", "drc": "Dem. Rep. Congo",
           "dr congo": "Dem. Rep. Congo", "democratic republic of the congo": "Dem. Rep. Congo",
           "republic of the congo": "Congo", "central african republic": "Central African Rep.",
           "south sudan": "S. Sudan", "ivory coast": "Côte d'Ivoire", "cote d'ivoire": "Côte d'Ivoire",
           "dominican republic": "Dominican Rep.", "equatorial guinea": "Eq. Guinea", "eswatini": "eSwatini",
           "swaziland": "eSwatini", "czech republic": "Czechia", "western sahara": "W. Sahara",
           "bosnia and herzegovina": "Bosnia and Herz.", "solomon islands": "Solomon Is."}


class GateError(Exception):
    pass


def _countries():
    f = ROOT / "src" / "geo" / "countries-ind-50m.json"  # the map data the renderer uses (India's official borders)
    if not f.exists():
        f = ROOT / "node_modules" / "world-atlas" / "countries-50m.json"
    if not f.exists():
        return None
    g = json.loads(f.read_text(encoding="utf-8"))["objects"]["countries"]["geometries"]
    return {x["properties"]["name"].lower(): x["properties"]["name"] for x in g}


NAMES = _countries()


_HIST = None
def fix_era(v):
    """Keep the optional era/realm on a map only if it is a real year and a state that exists in the borders data;
    otherwise drop both so the map silently falls back to today's borders."""
    global _HIST
    era, realm = v.get("era"), str(v.get("realm") or "").strip()
    if era is None and not realm:
        return
    try:
        import json, difflib, pathlib
        if _HIST is None:
            _HIST = json.loads((pathlib.Path(__file__).resolve().parent.parent / "src/data/history.json").read_text())
        era = int(era)
        year = min((int(y) for y in _HIST), key=lambda y: abs(y - era))
        feats = _HIST[str(year)]
        names = {f"{f['n']} {f['s']}".lower(): f for f in feats}
        r = realm.lower()
        if not (-500 <= era <= 1994) or not r or abs(era - year) > 60:
            raise ValueError
        word = lambda a, b: re.search(rf"\b{re.escape(a)}\b", b)  # whole words: 'han' must not match 'Kushan'
        if not any(word(r, k) for k in names):
            close = difflib.get_close_matches(r, [f["n"].lower() for f in feats if f["n"]], n=1, cutoff=0.8)
            if not close:
                raise ValueError
            realm = next(f["n"] for f in feats if f["n"].lower() == close[0])
        ok = json.loads((pathlib.Path(__file__).resolve().parent.parent / "src/data/era_ok.json").read_text()).get(str(year), [])
        if not any(word(a.lower(), realm.lower()) or word(realm.lower(), a.lower()) for a in ok):
            raise ValueError  # only realms whose outline in the data looks right (src/data/era_ok.json)
        v["era"], v["realm"] = era, realm
    except Exception:
        v.pop("era", None); v.pop("realm", None); v.pop("date", None) if str(v.get("date", "")).endswith(("CE", "BCE")) else None


def fix_names(names):
    out = []
    for n in names or []:
        k = str(n).strip().lower()
        k = ALIASES.get(k, k).lower() if k in ALIASES else k
        if NAMES is None:
            out.append(str(n)); continue
        if k in NAMES:
            out.append(NAMES[k])
    return list(dict.fromkeys(out))


def clean(w):
    return re.sub(r"[^\w\u0900-\u097F']", "", w.lower())  # any alphabet (Hindi vowel signs included)


def fix_cues(narration, shots, notes):
    ws = [clean(w) for w in narration.split()]
    first = {}
    for i, w in enumerate(ws):
        for j in range(1, len(w) + 1):
            first.setdefault(w[:j], i)
    prev, kept = 1, []  # never cue on the first two words
    for k, sh in enumerate(shots):
        c = clean(sh.get("cue", ""))
        idx = first.get(c, -1) if c else -1
        if idx <= prev or len(c) < 2:
            remaining = len(shots) - k
            target = prev + max(3, (len(ws) - prev) // (remaining + 1))
            new = None
            for i in range(min(target, len(ws) - 1), len(ws)):
                w = ws[i]
                if len(w) >= 4 and first.get(w) == i and not w.isdigit():
                    new, idx = w, i
                    break
            if not new:
                notes.append(f"dropped shot with cue {c!r}")
                continue
            notes.append(f"cue {c!r} -> {new!r}")
            sh["cue"] = new
        if kept and idx - prev < 4:
            notes.append(f"dropped crowded shot {sh['cue']!r}")
            continue
        prev = idx
        kept.append(sh)
    return kept


def repair_episode(ep, name, photos):
    notes, uses = [], Counter()
    order = list(photos)

    def photo(avoid=None):
        # Each photo is used at most twice; a topic with few free photos (ancient camel warfare had 15)
        # may reuse one a 3rd/4th time rather than kill the whole video - with a different camera
        # move each time so it never looks like the same shot.
        for cap in (2, 3, 4):
            for k in sorted(order, key=lambda k: uses[k]):
                if k != avoid and uses[k] < cap:
                    move = ("in", "out", "left", "right")[uses[k] % 4]
                    uses[k] += 1
                    m = photos[k]
                    d = {"type": "image", "src": f"images/{name}/{k}.jpg", "caption": "", "move": move}
                    if m["h"] > m["w"] * 0.9:
                        d["fit"] = "contain"
                    if cap > 2:
                        notes.append(f"few photos: {k} used {uses[k]}x")
                    return d
        raise GateError("ran out of photos")

    def key_of(v):
        m = re.match(rf"images/{re.escape(name)}/(.+)\.jpg$", v.get("src", ""))
        return m.group(1) if m else None

    def fix_visual(v, prev_key):
        if v.get("type") == "map":
            hl = fix_names(v.get("highlight"))
            focus = [n for n in fix_names(v.get("focus")) if n.lower() not in BAD_FOCUS] or \
                    [n for n in hl if n.lower() not in BAD_FOCUS]
            if not focus:
                notes.append("map with no usable countries -> photo")
                return photo(prev_key)
            v["focus"], v["highlight"] = focus, hl or focus[:1]
            fix_era(v)
            return v
        if v.get("type") == "image":
            k = key_of(v)
            if not k or k not in photos or k == prev_key or uses[k] >= 2:
                notes.append(f"photo {k!r} missing/repeated -> replaced")
                cap = {x: v[x] for x in ("caption", "sub") if v.get(x)}
                return {**photo(k or prev_key), **cap}
            uses[k] += 1
            return v
        if v.get("type") in ("info", "title", "quote"):
            return v
        return photo(prev_key)

    prev_key, titles, out = None, 0, []
    for sc in ep["scenes"]:
        if sc.get("type") == "title":
            titles += 1
            out.append(sc)
            continue
        shots = sc.pop("shots", [])
        narr, date = sc.pop("narration"), sc.pop("date", "")
        first = fix_visual(sc, prev_key)
        prev_key = key_of(first) or prev_key if first.get("type") == "image" else None
        fixed = []
        for sh in fix_cues(narr, shots, notes):
            cue = sh.pop("cue")
            v = fix_visual(sh, prev_key)
            prev_key = key_of(v) if v.get("type") == "image" else None
            fixed.append({"cue": cue, **v})
        out.append({**first, "date": date, "narration": narr, "shots": fixed})
    ep["scenes"] = out

    words = sum(len(s.get("narration", "").split()) for s in out)
    lo, hi = CFG["target_words"]
    if words < lo * 0.75 or words > hi * 1.45:
        raise GateError(f"{words} words is outside {int(lo * .75)}-{int(hi * 1.45)}")
    if titles < 3:
        raise GateError(f"only {titles} chapters; YouTube needs 3+")
    if len(ep.get("title", "")) > 95:
        ep["title"] = ep["title"][:95]
    if out and out[0].get("type") == "title":  # start on the hook, not a card: chapter 1 card is dropped
        out.pop(0)
    used = {k for k, n in uses.items() if n}
    return ep, used, notes


def repair_short(s, name, photos, used):
    keys = sorted(used, key=lambda k: -photos[k]["w"]) or list(photos)
    bgs = iter(keys * 3)
    prev = None
    for sc in s["scenes"]:
        t = sc.get("type")
        if t == "photo":
            m = re.match(rf"images/{re.escape(name)}/(.+)\.jpg$", sc.get("src", ""))
            if not m or m.group(1) not in photos or m.group(1) == prev:
                k = next(bgs)
                sc.update({"src": f"images/{name}/{k}.jpg"})
            prev = re.match(rf"images/{re.escape(name)}/(.+)\.jpg$", sc["src"]).group(1)
        elif t == "map":
            sc["focus"] = [n for n in fix_names(sc.get("focus")) if n.lower() not in BAD_FOCUS] or fix_names(sc.get("highlight"))
            sc["highlight"] = fix_names(sc.get("highlight")) or sc["focus"][:1]
            fix_era(sc)
            if not sc["focus"]:
                sc.clear(); sc.update({"type": "photo", "src": f"images/{name}/{next(bgs)}.jpg"})
            else:
                sc["bg"] = f"images/{name}/{next(bgs)}.jpg"
        elif t in ("stat", "text"):
            sc["bg"] = f"images/{name}/{next(bgs)}.jpg"
        else:
            sc.update({"type": "photo", "src": f"images/{name}/{next(bgs)}.jpg"})
    if s["scenes"] and s["scenes"][0]["type"] != "photo":  # hook frame should be a real photo
        s["scenes"][0] = {**{k: v for k, v in s["scenes"][0].items() if k == "narration"}, "type": "photo",
                          "src": f"images/{name}/{keys[0]}.jpg", "shots": []}
    return s
