"""Topic lanes: variety is decided by code, not left to the LLM.

Before the LLM proposes anything, this module picks WHICH KIND of video comes next (a "lane": animal, culture,
nature, news context, ...) and WHERE in the world it should be about (a "scope": the continent or state used the
longest time ago). The LLM then only has to find a great topic inside that lane + scope. The history it checks
includes videos that are still in the backup buffer or being made (not only published ones), which is what
stopped the same topic from being made twice.

Config (channel config.json) "lanes":
  list      [{"id", "label", "weight", "brief", "scope": "world"|"india"|null, "news": bool, "trending": bool}]
  scopes    {"world": [...], "india": [...]}      each is used least-recently-first
  min_gap   a lane is not repeated within this many videos (default 2)
  avoid     [{"words": [...], "cooldown": N}]     such a word may appear in at most one video per N
"""
import random
import re

from common import CFG, STATE, news_now, state, skipped  # noqa: F401


def _key(name):
    m = re.search(r"ep(\d{8})r(\d+)", name)
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)


def history():
    """Everything this channel already published, holds in the buffer, or has in flight, oldest first.
    Each item: {name, topic, title, wiki[list], lane, scope}."""
    import json
    items = {}
    for p in state():
        items[p["name"]] = {"name": p["name"], "topic": p.get("topic", ""), "title": p.get("title", ""),
                            "wiki": [], "lane": p.get("lane"), "scope": p.get("scope")}
    for f in STATE.glob("*ep*.meta.json"):
        try:
            m = json.loads(f.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        t = m.get("topic") or {}
        name = f.name[: -len(".meta.json")]
        items[name] = {"name": name, "topic": t.get("topic") or m.get("title", ""), "title": m.get("title", ""),
                      "wiki": [w for w in (t.get("wiki") or []) if isinstance(w, str)],
                      "lane": t.get("lane") or items.get(name, {}).get("lane"),
                      "scope": t.get("scope") or items.get(name, {}).get("scope")}
    return sorted(items.values(), key=lambda h: _key(h["name"]))


def _since(values, wanted):
    """How many videos ago `wanted` was last used (0 = the latest); a big number if never."""
    for i, v in enumerate(reversed(values)):
        if v == wanted:
            return i
    return len(values) + 5


def choose(ln, hist, rng=random):
    """The lane for the next video: the one used longest ago (times its weight), never within min_gap videos."""
    recent = [h.get("lane") for h in hist]
    gap = ln.get("min_gap", 2)
    scored = []
    for lane in ln["list"]:
        since = _since(recent, lane["id"])
        if since < gap:
            continue
        scored.append((since * float(lane.get("weight", 1)) + rng.random() * 0.9, lane))
    if not scored:
        scored = [(rng.random(), lane) for lane in ln["list"]]
    return max(scored, key=lambda x: x[0])[1]


def choose_scope(ln, lane, hist, rng=random):
    kind = lane.get("scope")
    if not kind:
        return None
    opts = ln.get("scopes", {}).get(kind) or []
    if not opts:
        return None
    recent = [h.get("scope") for h in hist]
    return max(opts, key=lambda s: _since(recent, s) + rng.random() * 0.9)


def _text(h):
    return f"{h.get('topic', '')} {h.get('title', '')} {' '.join(h.get('wiki', []))}".lower()


def banned(ln, hist, text):
    """A word from an "avoid" rule that the text uses although a recent video already did (so castles, forts,
    one country, ... can't take over the channel). None if the text is fine."""
    t = text.lower()
    for rule in ln.get("avoid", []):
        recent = [_text(h) for h in hist[-int(rule.get("cooldown", 8)):]]
        for w in rule.get("words", []):
            rx = r"\b" + re.escape(w.lower()) + r"s?\b"
            if re.search(rx, t) and any(re.search(rx, r) for r in recent):
                return w
    return None


def same_subject(idea, hist):
    """True if the idea's main Wikipedia page is already the main (or a listed) page of a recent video."""
    wiki = [w.lower() for w in idea.get("wiki", []) if isinstance(w, str)]
    if not wiki:
        return False
    seen_primary = {h["wiki"][0].lower() for h in hist[-80:] if h.get("wiki")}
    seen_all = {w.lower() for h in hist[-80:] for w in h.get("wiki", [])}
    return wiki[0] in seen_all or any(w in seen_primary for w in wiki)


def hot_words(hist, n=10, minimum=2):
    """Words (5+ letters) that two or more of the last n videos already used - the LLM is told to move away."""
    stop = {"about", "their", "there", "which", "world", "ancient", "history", "historical", "great", "people", "while",
            "other", "these", "those", "where", "would", "could", "because", "really", "first", "century", "empire"}
    count = {}
    for h in hist[-n:]:
        for w in set(re.findall(r"[a-z]{5,}", f"{h.get('topic', '')} {h.get('title', '')}".lower())) - stop:
            count[w] = count.get(w, 0) + 1
    return sorted(w for w, c in count.items() if c >= minimum)


def prompt_block(ln, lane, scope, hist):
    """The instructions that replace the old "series" block in the topic prompt."""
    lines = [f'LANE FOR THIS VIDEO: "{lane["label"]}". {lane["brief"]}']
    if scope:
        kind = lane.get("scope")
        if kind == "india":
            lines.append(f"REGION HINT: prefer something from {scope} (a state or union territory) - unless the lane has a far better "
                         "story elsewhere in India. It must be something people there genuinely care about, not an obvious tourist fact.")
        else:
            lines.append(f"WHERE IN THE WORLD: {scope}. Every topic you propose should be set there (or be about an animal, people or "
                         "event that belongs there).")
    recent = [f"{h.get('topic', '')}" for h in hist[-12:]]
    lines.append("The last videos were: " + "; ".join(recent) + ". Make this one feel completely different from them in subject, "
                 "setting and mood.")
    hot = hot_words(hist)
    if hot:
        lines.append("Words and subjects to move away from right now (already used a lot): " + ", ".join(hot) + ".")
    if lane.get("news"):
        heads = news_now()
        lines.append("Pick from TODAY'S HEADLINES below - the story a thoughtful viewer wants to finally understand (why it is happening, "
                     "how it began, what the numbers say, what most people get wrong). Never live/breaking news reporting, never party "
                     "politics or elections, never unverified claims - only what Wikipedia and solid sources can back. If a headline is "
                     "about one place or animal (for example a tiger case in one state), explain the bigger picture behind it.\n"
                     f"Today's headlines: {heads[:70]}")
    return "\n".join(lines)
