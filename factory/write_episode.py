"""Research + write one episode with the free LLM, fact-check it, repair it, and download its photos.

  python factory/write_episode.py <name>      (reads factory/state/today_topic.json)

Writes episode/<name>.json, episode/vshorts/<name>-s1..4.json, public/images/<name>/*.jpg + credits.json,
factory/state/<name>.meta.json (title, description, tags, thumbnail text/photo, shorts titles).
"""
import io
import json, random, re, sys, time
from common import CFG, FACTORY, ROOT, STATE, add_skipped, brain, learnings, commons_info, commons_search, http, llm_json, log, slug, wiki_images, wiki_text, card_text, cut_words
from quality_gate import repair_episode, repair_short, GateError

PALETTE = ["#d4a843", "#b83227", "#2b8a57", "#2457a6", "#a66d2e", "#7a4ea3"]

SYSTEM = f"""You write scripts for the faceless YouTube channel "{CFG['channel']}", which uses animated satellite maps and
real archival photos. What the channel is about: {CFG['niche']}
Style: clear, gripping, accurate. Short sentences, one idea each, written for a curious 14-year-old.
Every number is concrete and rounded, with "about" where sources differ. Only state facts that appear in the
RESEARCH text you are given. Never invent quotes. Output strictly valid JSON matching the schema.

RETENTION IS THE #1 PRIORITY - modern viewers decide whether to keep watching within seconds, over and over,
for the whole video. Write every scene as an open loop: end it on a question, a surprising half-fact, or a
"but then..." turn that the NEXT scene immediately answers or pays off - which itself opens a new loop. Never
let two scenes in a row feel settled or complete on their own; the viewer should always feel one more answer is
one sentence away. The cold open (first chapter) must hook with the single strangest or highest-stakes fact in
the whole story, not background or setup. Avoid throat-clearing ("Let's talk about...", "In this video...").
Cut every sentence that doesn't advance the hook chain - if it can be deleted without losing a fact or a
question, delete it.

SOUND HUMAN, NOT LIKE AN AI. Write the way a sharp storyteller talks out loud: contractions, plain words,
varied sentence length, the odd one-word sentence. Never use these tell-tale AI phrases or anything like them:
"delve", "tapestry", "testament to", "rich history", "nestled", "a pivotal moment", "it's worth noting",
"in conclusion", "fascinating", "intriguing", "embark", "journey through", "the annals of history",
"stands as", "shrouded in mystery", "little did they know", "fast forward to", "buckle up". No summing-up
moral at the end; end on the last surprising fact or a question that sends them to the next video."""

if CFG.get("language_rules"):  # a non-English channel (e.g. Hindi): how to write in its language
    SYSTEM += "\n\nLANGUAGE - follow exactly:\n" + CFG["language_rules"]
if brain():  # the channel's saved rules (factory/brain.md + its own brain): what to make and what never to
    SYSTEM += "\n\nTHE CHANNEL'S BRAIN - rules you must follow:\n" + brain()
if learnings():  # what the channel's own analytics say works (scripts/learn.py, refreshed daily)
    SYSTEM += "\n\nLESSONS FROM THIS CHANNEL'S OWN RESULTS - apply them:\n" + learnings()

_P = ROOT / "akhilesh.md"
if _P.exists():  # the creator's voice: SYSTEM gets the channel-voice part only
    _t = _P.read_text(encoding="utf-8")
    _v = _t.split("## Channel voice", 1)[-1].split("\n## ", 1)[0] if "## Channel voice" in _t else ""
    if _v.strip():
        SYSTEM += "\n\nWrite in this creator's voice:\n" + _v.strip()


def _era_hint():
    try:
        import os
        d = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "data", "era_ok.json")))
        return "; ".join(f"{y}: {', '.join(v)}" for y, v in d.items())
    except Exception:
        return ""
ERA_HINT = _era_hint()


def visual_schema(photo_keys):
    return f"""A visual is one of:
 {{"type":"photo","key":<one of the PHOTO keys>,"caption":"2-5 words","sub":"date or place"}}
 {{"type":"map","focus":["modern country names that frame the area"],"highlight":["countries to colour"],"label":"2-5 WORDS","era":1530,"realm":"Ottoman Empire"}} (era+realm OPTIONAL: only when the scene is set within ~60 years of one of these snapshot years, with that exact realm name - {ERA_HINT}; focus/highlight stay modern names as fallback)
 {{"type":"compare","title":"short","a":{{"label":"..","value":"~$1,700"}},"b":{{"label":"..","value":"~$11,000"}}}}
 {{"type":"bars","title":"short","sub":"unit, year","items":[{{"label":"..","value":12.5}}, ...2-4 items]}}
PHOTO keys you may use (each at most twice in the whole video, never twice in a row): {json.dumps(photo_keys)}"""


def research(topic):
    wiki = topic.get("wiki") or []
    if not wiki:
        r = http("https://en.wikipedia.org/w/api.php?action=opensearch&limit=3&format=json&search=" + __import__("urllib.parse").parse.quote(topic["topic"]))
        wiki = r[1]
    text = wiki_text(wiki, CFG.get("research_chars", 16000))
    if len(text) < 3000:
        raise SystemExit(f"Not enough Wikipedia material for {topic['topic']!r} ({len(text)} chars)")
    files = wiki_images(wiki)
    q = llm_json(f"""Topic: {topic['topic']}. Give 5 short Wikimedia Commons search queries for real historical
photos, paintings, artefacts, maps and places in this story (people, cities, objects). JSON: {{"queries":[...]}}""", temperature=0.4, cheap=True)
    for s in (q.get("queries", []) if isinstance(q, dict) else q if isinstance(q, list) else [])[:5]:
        files += commons_search(s, 10)
        time.sleep(1)
    info = commons_info(files)
    if len(info) < 30:  # thin topic: a second, broader round (era, places, art, maps, objects)
        q2 = llm_json(f"""Topic: {topic['topic']}. The first image searches found too little. Give 8 BROADER Wikimedia
Commons search queries: the era and region, famous places involved, museum artefacts, historical maps of the region,
paintings of related scenes, the animals/weapons/peoples involved. Short queries, 1-4 words.
JSON: {{"queries":[...]}}""", temperature=0.6, cheap=True)
        more = []
        for s in (q2.get("queries", []) if isinstance(q2, dict) else q2 if isinstance(q2, list) else [])[:8]:
            more += commons_search(s, 10)
            time.sleep(1)
        info.update(commons_info([f for f in more if f not in info]))
        log(f"research: second photo round -> {len(info)} candidates")
    photos = {}
    for t, m in info.items():
        k = slug(re.sub(r"\.[a-z]+$", "", m["file"]), 28).rstrip("_")
        if k not in photos:
            photos[k] = m
        if len(photos) >= 40:
            break
    if len(photos) < 8:
        raise SystemExit(f"Only {len(photos)} free-licence photos found; topic too thin")
    log(f"research: {len(text):,} chars from {wiki}, {len(photos)} photos")
    return wiki, text, photos


def write(topic, text, photos, strict=False):
    lo, hi = CFG["target_words"]
    HOST = (CFG.get("host") or {}).get("name", "the host")
    PERSONALITY = (CFG.get("host") or {}).get("personality", "warm and curious")
    keys = {k: f"{v['desc'] or v['file']} ({v['date']})"[:110] for k, v in photos.items()}
    # A weaker fallback model (the free daily quota on the main one runs out fast under real
    # traffic) tends to under-write: 3-4 thin chapters instead of 5-7, well short of {lo}. A
    # plain retry with the same prompt reproduces the same mistake, so a rejected-for-too-short
    # retry gets this extra, blunter paragraph instead.
    length_warning = f"""
CRITICAL LENGTH REQUIREMENT - your previous attempt was too short and was rejected: you must
write AT LEAST {lo} words of narration, ideally {(lo + hi) // 2}. Count as you go. If you are
tempted to wrap up before chapter 5, DON'T - write all 5-7 chapters in full, each with 2-4
scenes of 25-60 words. A short, thin answer is a failed answer here.
""" if strict else ""
    prompt = f"""TOPIC: {topic['topic']}
ANGLE: {topic.get('angle') or 'answer the obvious question a viewer has about this topic'}
WORKING TITLE: {topic.get('title', '')}
{(f"SERIES: part {topic['series']['n']} of the {topic['series']['region']} series - mention {topic['series']['region']} early and naturally, and in the last chapter tease that the series continues with more of {topic['series']['region']}'s untold stories." + chr(10)) if topic.get('series') and not topic['series'].get('news') else ""}{length_warning}
RESEARCH (the only facts you may use):
{text}

PHOTOS available (key: description):
{json.dumps(keys, ensure_ascii=False, indent=0)}

Write the video. Rules:
- {lo}-{hi} words of narration in total, 5-7 chapters. Chapter 1 opens with a hook that states the surprising payoff
  in the first 2 sentences (no "In this video"). Right AFTER that hook (2nd or 3rd sentence of the video, never the
  first), {HOST} introduces herself in ONE natural line, varied every video, e.g. "I'm {HOST}, welcome to {CFG['channel']} -
  and this one honestly blew my mind." The last chapter answers the question clearly, then {HOST} signs off in her own
  words: asks viewers one question for the comments, and something like "I'm {HOST}, this was {CFG['channel']} - subscribe
  for a new story every day, and I'll see you in the next one."
- THE HOST: the whole video is narrated by {HOST}, the channel's host - {PERSONALITY}. Write her as a real person
  performing it out loud, with real feelings: let her react ("Wait... it gets stranger.", "Honestly? I didn't believe
  this either.", "And this is the part that gets me."), lower her voice for tragedy, speed up for chases and battles,
  sound genuinely delighted at a clever twist. Use punctuation the voice actually performs: "..." for a dramatic
  pause, "—" for a sudden turn, "?" for real questions to the viewer, "!" only for true surprise (max one per scene).
  Talk TO the viewer ("you", "imagine you're standing here"). Mix very short sentences with medium ones. She never
  claims personal experiences she couldn't have had (no "when I visited..."); her feelings are reactions to the story.
- Titles open a curiosity gap instead of stating the answer. A title that already tells the viewer the fact
  ("Earthquake Capital", "The Impossible Border") lets them feel done before they click. Ask the question the video
  answers, or name the tension, instead: "Why Does This One Country Get Hit Every Single Year?" beats "Earthquake
  Capital"; "The Border That Shouldn't Exist" beats "The Impossible Border". Still honest, still concrete - never
  bait a question the video doesn't actually answer.
- Each scene = 25-60 words of narration + its first visual + 1-3 extra shots. Every shot has a "cue": ONE word that
  appears in that scene's narration AFTER the previous cue and is not said earlier in the scene.
- New visual every 4-6 seconds (about every 12-15 words). At least 12 different photos and 6 maps overall.
- Maps: use modern country names (e.g. "Dem. Rep. Congo", "Central African Rep.", "S. Sudan", "Côte d'Ivoire",
  "United Kingdom"). Do not put France, Netherlands, USA, Russia, Chile, Denmark or Norway in focus.
- Shorts are narrated by {HOST} too, same personality, but NO introduction (straight into the payoff); the last line
  invites them to the full story on {CFG['channel']}.
- Also write 4 YouTube Shorts (each {CFG['short_words'][0]}-{CFG['short_words'][1]} words, 3-5 scenes). Each Short = a DIFFERENT
  surprising fact from the research (no two Shorts on the same fact). First sentence = the payoff. Short visuals: photo, map, or
  {{"type":"stat","value":"120,000","label":"short label"}} or {{"type":"text","text":"short statement"}}.
{visual_schema(list(photos))}

Return JSON:
{{"title":"<= 65 chars, a QUESTION or a tension - not the answer, 1-2 KEY WORDS in caps, honest",
 "thumbnail_text":"2-4 words, caps, can state the subject (the thumbnail image carries the shock, the title asks it)",
 "thumbnail_photo":"photo key",
 "description":"2 short paragraphs, no chapters, no hashtags", "tags":["12-16 search phrases"], "hashtags":["3-5"],
 "ig_caption":"Instagram Reels caption, 1-3 short punchy lines, hook first (can repeat the title's question in a
   different, more casual phrasing), 1-2 line-break emoji allowed, end with a comments-bait question. NO hashtags here.",
 "carousel":["5 swipeable fact cards for an Instagram carousel post: card 1 = the hook question (<= 60 chars),
   cards 2-5 = one surprising fact each (<= 110 chars), ONLY facts already stated in your narration, plain words,
   no hashtags, no emoji"],
 "ig_hashtags":["22-28 Instagram hashtags for this video, lowercase no #, mix of: 4-5 broad history/education tags
   (e.g. historyfacts, didyouknow, mapsofhistory, geopolitics, geography), 10-12 topic-specific tags from this
   episode's countries/people/era, 8-10 mid-size niche tags (e.g. historytok, worldhistory, historylovers). No
   banned/shadowbanned tags, no single-letter or purely numeric tags."],
 "chapters":[{{"title":"chapter name, 2-5 words","date":"era tag e.g. 1324 or 11TH CENTURY",
   "scenes":[{{"narration":"...","visual":{{...}},"shots":[{{"cue":"word","visual":{{...}}}}]}}]}}],
 "shorts":[{{"title_line1":"MAX 18 CHARS, the question/tension not the answer","title_line2":"MAX 22 CHARS",
   "yt_title":"<= 55 chars, same question/tension rule","scenes":[{{"narration":"...","visual":{{...}}}}]}}]}}"""
    return llm_json(prompt, SYSTEM, max_tokens=32000)


def _chapter_words(raw):
    return sum(len(sc.get("narration", "").split()) for ch in raw.get("chapters", []) for sc in ch.get("scenes", []))


def polish(topic, text, raw):
    """Editor pass (config "polish": true): a second, critical read of the whole narration that makes
    it deeper and tighter - causes and consequences, the telling number, what most people get wrong -
    and smoother to listen to, WITHOUT changing the structure or adding facts that aren't in the
    research. Returns raw unchanged if the edit fails or comes back the wrong shape."""
    if not CFG.get("polish"):
        return raw
    scenes = [sc for ch in raw.get("chapters", []) for sc in ch.get("scenes", [])]
    lines = [sc.get("narration", "") for sc in scenes]
    if not lines:
        return raw
    before = _chapter_words(raw)
    try:
        r = llm_json(f"""You are the senior editor of "{CFG['channel']}". Here is the narration of a finished script about
"{topic['topic']}", one line per scene, in order. Improve EVERY line for a thoughtful, intelligent viewer:
- add depth where it is thin: the cause behind an event, its consequence, the one telling number or detail, what most
  people get wrong - but ONLY using facts present in the RESEARCH below. Never invent.
- keep the hook chain: each line should still pull the viewer into the next one.
- make it sound like a real person talking: natural rhythm, varied sentence length, no filler, no repetition.
- keep the language, script and style of the original (and the host's intro/sign-off lines).
- keep the SAME number of lines, in the same order; each line stays about the same length (within +-20%).

THE CHANNEL'S RULES:
{brain()}

{("LANGUAGE:" + chr(10) + CFG["language_rules"]) if CFG.get("language_rules") else ""}

RESEARCH:
{text[:24000]}

LINES: {json.dumps(lines, ensure_ascii=False)}
JSON: {{"lines":["..."]}}""", temperature=0.4)
        new = r.get("lines") if isinstance(r, dict) else None
        if not isinstance(new, list) or len(new) != len(lines) or not all(isinstance(x, str) and x.strip() for x in new):
            log("  polish: wrong shape, kept the original"); return raw
        after = sum(len(x.split()) for x in new)
        if not (0.85 * before <= after <= 1.25 * before):
            log(f"  polish: length changed too much ({before} -> {after} words), kept the original"); return raw
        for sc, x in zip(scenes, new):
            sc["narration"] = x.strip()
        log(f"  polished by the editor: {before} -> {after} words")
    except Exception as e:  # noqa: BLE001
        log(f"  polish skipped ({str(e)[:120]})")
    return raw


def extend(topic, text, photos, raw, max_rounds=2):
    """The weak fallback model sometimes just stops early - 3-4 solid chapters instead of 5-7 -
    no matter how the prompt is worded (write()'s strict=True mode covers that). Rather than
    throw the whole thing away and reroll (expensive, and loses perfectly good chapters),
    ask for more chapters that continue the story, and append them. Much cheaper than a full
    retry, and the existing content is never discarded."""
    lo, hi = CFG["target_words"]
    keys = {k: f"{v['desc'] or v['file']} ({v['date']})"[:110] for k, v in photos.items()}
    for _ in range(max_rounds):
        words = _chapter_words(raw)
        if words >= lo:
            break
        have = raw.get("chapters", [])
        prompt = f"""You already wrote part of this video script below. CONTINUE it - do not repeat or
rewrite anything already written, only add what comes next.

TOPIC: {topic['topic']}
RESEARCH (the only facts you may use):
{text}

PHOTOS available (key: description):
{json.dumps(keys, ensure_ascii=False, indent=0)}

Chapters written so far ({words} words, titled: {', '.join(c.get('title', '') for c in have)}):
{json.dumps(have, ensure_ascii=False)}

Write {max(2, 6 - len(have))} MORE chapters continuing the story (at least {lo - words} more words of
narration). If the story isn't finished, continue it; if it already reached its natural end, instead
go deeper on a detail the earlier chapters only touched on. The LAST of these new chapters must answer
the video's core question clearly, ask viewers a question for the comments, and end with: "Subscribe
to {CFG['channel']} for a new story every day." Same format and rules as before: 25-60 words/scene,
each shot has a "cue" word, new visual every 4-6 seconds (about every 12-15 words).
{visual_schema(list(photos))}

Return ONLY the new chapters as JSON: {{"chapters":[{{"title":"chapter name, 2-5 words","date":"era tag",
 "scenes":[{{"narration":"...","visual":{{...}},"shots":[{{"cue":"word","visual":{{...}}}}]}}]}}]}}"""
        try:
            more = llm_json(prompt, SYSTEM, max_tokens=16000)
        except Exception as e:  # noqa: BLE001  extension failing is not fatal - the normal gate/retry still applies
            log(f"  extend round skipped: {str(e)[:150]}")
            break
        new_chapters = (more.get("chapters") if isinstance(more, dict) else more if isinstance(more, list) else None) or []
        if not new_chapters:
            break
        raw["chapters"] = have + new_chapters
        log(f"  extended: +{len(new_chapters)} chapters, {_chapter_words(raw)} words total")
    return raw


def fact_check(ep, text):
    # .get(...,"") not [...]: a weaker fallback model occasionally drops a key on one scene -
    # that single scene should just contribute no sentences to check, not crash the whole episode.
    sents = []
    for ch in ep["chapters"]:
        for sc in ch["scenes"]:
            sents += [s for s in re.split(r"(?<=[.!?])\s+", sc.get("narration", "")) if re.search(r"\d", s)]
    for sh in ep.get("shorts", []):
        for sc in sh["scenes"]:
            sents += [s for s in re.split(r"(?<=[.!?])\s+", sc.get("narration", "")) if re.search(r"\d", s)]
    if not sents:
        return ep, []
    r = llm_json(f"""RESEARCH:\n{text}\n\nCheck each sentence below against the RESEARCH only. For any sentence whose
number, date or claim is wrong or not supported, give a corrected sentence that IS supported (keep it the same length
and keep its key words; use "about" for uncertain numbers). JSON: {{"fixes":[{{"old":"exact sentence","new":"fixed sentence"}}]}}
Only list sentences that need a fix.\n\nSENTENCES:\n""" + "\n".join(f"- {s}" for s in sents), temperature=0.1, cheap=True)
    r = r if isinstance(r, dict) else {"fixes": r if isinstance(r, list) else []}
    fixes = [f for f in r.get("fixes", []) if isinstance(f, dict) and f.get("old") and f.get("new") and f["old"] != f["new"]]
    blob = json.dumps(ep, ensure_ascii=False)
    applied = []
    for f in fixes:
        o, n = json.dumps(f["old"], ensure_ascii=False)[1:-1], json.dumps(f["new"], ensure_ascii=False)[1:-1]
        if o in blob:
            blob = blob.replace(o, n); applied.append(f)
    log(f"fact-check: {len(sents)} numeric sentences, {len(applied)} corrected")
    return json.loads(blob), applied


def to_visual(v, name, photos, i, long_form=True):
    t = v.get("type")
    photo_key = v.get("key") or v.get("photo") or v.get("image") or v.get("label")
    if (t == "photo" or not t) and photos:
        pk = str(photo_key) if photo_key and str(photo_key) in photos else sorted(photos.keys())[i % len(photos)]
        m = photos[pk]
        d = {"type": "image" if long_form else "photo", "src": f"images/{name}/{pk}.jpg",
             "caption": v.get("caption", "")[:40], "sub": v.get("sub", "")[:40], "move": ["in", "left", "out", "right"][i % 4]}
        if m["h"] > m["w"] * 0.9:
            d["fit"] = "contain"
        if re.search(r"1[0-8]\d\d|engraving|painting|drawing|manuscript", (m["desc"] + m["date"]).lower()):
            d["old"] = True
        return d
    if t == "map":
        d = {"type": "map", "focus": v.get("focus") or v.get("highlight") or [], "highlight": v.get("highlight") or [],
             "color": PALETTE[i % len(PALETTE)], "guide": False, "margin": 0.25}
        if v.get("label"):
            d["label" if long_form else "caption"] = v["label"][:40].upper()
        if v.get("era") is not None and v.get("realm"):
            d["era"], d["realm"] = v["era"], v["realm"]
            d.setdefault("date", f"{abs(int(v['era']))} {'BCE' if int(v['era']) < 0 else 'CE'}")
        return d
    if t == "compare" and long_form:
        a, b = v.get("a", {}), v.get("b", {})
        return {"type": "info", "kind": "compare", "title": v.get("title", "")[:40],
                "items": [{"label": a.get("label", ""), "value": str(a.get("value", "")), "sub": "approx.", "color": PALETTE[1]},
                          {"label": b.get("label", ""), "value": str(b.get("value", "")), "sub": "approx.", "color": PALETTE[2]}]}
    if t == "bars" and long_form:
        items = [{"label": x.get("label", ""), "value": float(re.sub(r"[^\d.]", "", str(x.get("value", 0))) or 0),
                  "color": PALETTE[k % len(PALETTE)]} for k, x in enumerate(v.get("items", [])[:4])]
        return {"type": "info", "kind": "bars", "title": v.get("title", "")[:40], "sub": v.get("sub", "")[:40], "items": items}
    if t == "stat" and not long_form:
        return {"type": "stat", "value": str(v.get("value", ""))[:12], "label": v.get("label", "")[:30]}
    if t == "text" and not long_form:
        return {"type": "text", "text": v.get("text", "")[:90]}
    return None  # unknown -> the gate swaps in a photo


def convert(ep, name, photos):
    # Pick one voice for this whole episode (long video + its Shorts share it, so a Short cut
    # from the long video never jumps voice mid-clip) - a mix of male and female, US and UK
    # Kokoro voices, so the channel doesn't sound like one person every single day.
    voice = (CFG.get("host") or {}).get("voice") or CFG["voice"]  # one host, one voice: the channel's identity
    scenes, n = [], 0
    for ch in ep["chapters"]:
        scenes.append({"type": "title", "text": ch["title"].upper()[:40], "narration": "", "hold": 2})
        for sc in ch["scenes"]:
            first = to_visual(sc.get("visual", {}), name, photos, n) or {"type": "image"}
            n += 1
            shots = []
            for sh in sc.get("shots", []):
                vis = to_visual(sh.get("visual", {}), name, photos, n) or {"type": "image"}
                n += 1
                shots.append({"cue": str(sh.get("cue", "")).lower(), **vis})
            nar = str(sc.get("narration", "")).strip()
            if not nar:  # a weaker fallback model occasionally drops this key on one scene -
                continue  # drop just that scene rather than crash or render a mute gap
            scenes.append({**first, "date": ch.get("date", "")[:20].upper(), "narration": nar, "shots": shots})
    vx = {"localVoiceFallback": CFG.get("voice_fallback", "af_heart"), "languageCode": CFG.get("language_code", "en-IN"),
          "sarvamBudgetChars": CFG.get("sarvam_budget_chars", 0)}
    # "paid_voice_for": "shorts" = the paid voice only on Shorts (short, first impression, cheap);
    # the long video uses the free fallback voice.
    long_voice = CFG.get("voice_fallback", voice) if CFG.get("paid_voice_for") == "shorts" else voice
    meta = {"title": ep["title"], "localVoice": long_voice, "localSpeed": CFG["voice_speed"], "captions": True, "guide": False, **vx}
    shorts = []
    raw_shorts = ep.get("shorts") or []
    if not raw_shorts:
        all_scenes = [sc for ch in ep.get("chapters", []) for sc in ch.get("scenes", [])]
        raw_shorts = [{"title_line1": f"FACT {i+1}", "title_line2": "FROM THE VIDEO",
                       "yt_title": f"Fact {i+1} from the video",
                       "scenes": [{"narration": sc.get("narration", ""), "visual": sc.get("visual", {})}
                                  for sc in all_scenes[i::4][:5]]} for i in range(4) if all_scenes[i::4][:5]]
    for k, sh in enumerate(raw_shorts[:4], 1):
        ss = []
        for j, sc in enumerate(sh.get("scenes", [])):
            nar = str(sc.get("narration", "")).strip()
            if not nar:
                continue
            vis = to_visual(sc.get("visual", {}), name, photos, j, long_form=False) or {"type": "photo"}
            ss.append({**vis, "narration": nar, "shots": []})
        l1, l2 = cut_words(sh.get("title_line1", ""), 18).upper(), cut_words(sh.get("title_line2", ""), 22).upper()
        yt_t = str(sh.get("yt_title") or f"{l1} {l2}").replace('"', '').split('"')[0].strip()[:55]
        if "#shorts" not in yt_t.lower():
            yt_t = (yt_t[:45] + " #shorts")
        shorts.append({"id": f"{name}-s{k}", "title": f"{l1} / {l2}", "shortTitle": [l1, l2], "localVoice": voice, **vx,
                       "localSpeed": CFG["voice_speed"], "captions": True, "guide": False, "scenes": ss,
                       "yt_title": yt_t})
    return {**meta, "scenes": scenes}, shorts


def save_jpeg(data, p):
    """Always write a real, renderable JPEG. The fallback URL returns the original file (often a huge
    TIFF) and Chrome can't show that, which killed renders. Raises on anything that isn't an image,
    so download() skips the photo and swaps in another."""
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = 300_000_000  # archive scans are big; we shrink them right away
    with Image.open(io.BytesIO(data)) as im:
        im = im.convert("RGB")
        im.thumbnail((2560, 2560))
        tmp = p.with_suffix(".part")
        im.save(tmp, "JPEG", quality=92)
    tmp.replace(p)


def download(name, photos, used):
    """One photo failing to download (Wikimedia's CDN occasionally blocks even after our
    retries) must not sink the whole episode: skip it and keep going. quality_gate's repair
    functions already tolerate a photo being missing by falling back to another visual."""
    out = ROOT / "public" / "images" / name
    out.mkdir(parents=True, exist_ok=True)
    credits, failed = {}, set()
    for k in sorted(used):
        m = photos[k]
        p = out / f"{k}.jpg"
        try:
            if not p.exists():
                # m["url"] is a STANDARD-size thumbnail no wider than the photo (common.std_thumb).
                # "Special:FilePath?width=1920" asks for an upscale on any photo narrower than 1920px,
                # which Wikimedia answers with HTTP 400 - that lost 37/38 photos on 12 Dec.
                try:
                    data = http(m["url"], raw=True, timeout=180, tries=4)
                except Exception:  # noqa: BLE001  one fallback: the plain file path (original size)
                    data = http(f"https://commons.wikimedia.org/wiki/Special:FilePath/{__import__('urllib.parse').parse.quote(m['file'])}", raw=True, timeout=180, tries=2)
                save_jpeg(data, p)
                time.sleep(2)
            credits[k] = {"file": m["file"], "artist": m["artist"], "license": m["license"]}
        except Exception as e:  # noqa: BLE001
            failed.add(k)
            log(f"  ! photo {k} failed, skipping: {str(e)[:200]}")
    (out / "credits.json").write_text(json.dumps(credits, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"downloaded {len(credits)}/{len(used)} photos" + (f" ({len(failed)} skipped)" if failed else ""))
    if len(credits) < 2:
        raise RuntimeError(f"only {len(credits)} photo(s) downloaded, too few for a video")
    return failed


def main(name):
    # A topic can turn out unusable only once we look (too little Wikipedia text, too few freely
    # licensed photos). Don't fail the whole day for that: remember it as skipped so it's never
    # proposed again, pick a fresh topic, try again (up to 3 topics).
    for t_try in range(3):
        topic = json.loads((STATE / "today_topic.json").read_text(encoding="utf-8"))
        try:
            wiki, text, photos = research(topic)
            break
        except SystemExit as e:  # research() exits this way only for a topic that's too thin
            log(f"topic {topic['topic']!r} unusable: {e}")
            add_skipped(topic["topic"], e)
            if t_try == 2:
                raise SystemExit(f"3 topics in a row were unusable, last: {e}")
            import find_topic
            find_topic.main()
    too_short = False  # once we've seen a too-short rejection, every retry gets the blunter prompt
    for attempt in (1, 2, 3, 4):  # the weaker fallback model (used once daily quota is hit) needs more tries
        try:
            raw = write(topic, text, photos, strict=too_short)
            raw = extend(topic, text, photos, raw)
            raw = polish(topic, text, raw)
            raw, fixes = fact_check(raw, text)
            episode, shorts = convert(raw, name, photos)
            if len(shorts) < 4:   # every topic ships as a set: 1 long video + 4 Shorts (+ 4 Reels, 1 carousel post, 1 story)
                raise RuntimeError(f"only {len(shorts)} Shorts written - every topic needs 4")
            episode, used, notes = repair_episode(episode, name, photos)
            shorts = [repair_short(s, name, photos, used) for s in shorts]
            break
        except Exception as e:  # noqa: BLE001  GateError, a bad/missing key, unparseable JSON, every model failing once...
            log(f"attempt {attempt} rejected: {type(e).__name__}: {str(e)[:300]}")
            if "words is outside" in str(e) and re.match(r"^\d+ words", str(e)):
                too_short = int(str(e).split()[0]) < CFG["target_words"][0]
            if attempt == 4:
                raise
    for s in shorts:
        used |= {re.search(r"images/[^/]+/([^.]+)\.jpg", json.dumps(sc)).group(1)
                 for sc in s["scenes"] if re.search(r"images/[^/]+/([^.]+)\.jpg", json.dumps(sc))}
    failed = download(name, photos, used)
    if failed:
        # Swap any reference to a photo that didn't download for one that did, so the
        # schema the renderer expects (type "image"/"photo" + "src") never changes shape.
        used -= failed
        survivors = iter(sorted(used) * 3)  # cycle: there are always fewer bad photos than good

        def _fix(obj):
            if isinstance(obj, dict):
                src = obj.get("src", "")
                if any(src.endswith(f"/{k}.jpg") for k in failed):
                    obj["src"] = f"images/{name}/{next(survivors)}.jpg"
                for v in obj.values():
                    _fix(v)
            elif isinstance(obj, list):
                for v in obj:
                    _fix(v)
        _fix(episode); _fix(shorts)
    (ROOT / "episode" / "vshorts").mkdir(parents=True, exist_ok=True)
    (ROOT / "episode" / f"{name}.json").write_text(json.dumps(episode, ensure_ascii=False, indent=1), encoding="utf-8")
    (ROOT / "out").mkdir(exist_ok=True)
    (ROOT / "out" / f"{name}-research.txt").write_text(text, encoding="utf-8")  # for the reviewer's copy check
    for s in shorts:
        yt_title = s.pop("yt_title")
        (ROOT / "episode" / "vshorts" / f"{s.pop('id')}.json").write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
        s["yt_title"] = yt_title
    thumb = raw.get("thumbnail_photo") if raw.get("thumbnail_photo") in used else sorted(used)[0]
    meta = {"topic": topic, "wiki": wiki, "title": raw["title"][:95], "description": raw.get("description", ""),
            "tags": raw.get("tags", [])[:16], "hashtags": raw.get("hashtags", [])[:5],
            "ig_caption": raw.get("ig_caption", raw["title"])[:2000],
            "ig_hashtags": [re.sub(r"[^a-z0-9]", "", h.lower()) for h in raw.get("ig_hashtags", [])][:28],
            "carousel": [card_text(x)[:140] for x in raw.get("carousel", []) if card_text(x)][:6],
            "thumbnail_text": raw.get("thumbnail_text", raw["title"])[:30], "thumbnail_photo": thumb,
            "shorts": [{"id": f"{name}-s{k}", "yt_title": s["yt_title"]} for k, s in enumerate(shorts, 1)],
            "fact_fixes": fixes, "gate_notes": notes}
    (STATE / f"{name}.meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    words = sum(len(s.get("narration", "").split()) for s in episode["scenes"])
    log(f"WROTE {name}: {meta['title']!r}, {len(episode['scenes'])} scenes, {words} words, {len(shorts)} shorts")


if __name__ == "__main__":
    main(sys.argv[1])
