"""Pick today's topic: the LLM proposes candidates in the channel's niche, the official YouTube Data API
measures demand (big recent videos, small channels that broke out), already-covered topics are skipped.
A line in factory/wishlist.txt always wins (your manual override): the first unused line is taken.

  python factory/find_topic.py            -> writes factory/state/today_topic.json
"""
import datetime as dt, json, os, re, sys
from common import CFG, FACTORY, ROOT, STATE, WISHLIST, brain, learnings, news_now, series_now, trending_now, llm_json, log, skipped, state
import lanes

sys.path.insert(0, str(ROOT / "scripts"))


def words(s):
    return {w for w in re.findall(r"[a-z]{4,}", s.lower()) if w not in {"why", "with", "from", "that", "this", "were", "what", "empire", "kingdom", "history"}}


def too_close(topic, done):
    a = words(topic)
    for d in done:
        b = words(d)
        if a and b and len(a & b) / len(a | b) >= 0.5:
            return d
    return None


def demand(yt, query):
    """Score = how many videos on this question got big views in the last 18 months, with a bonus for
    small channels (proves the topic, not the brand, pulls views)."""
    after = (dt.datetime.utcnow() - dt.timedelta(days=548)).strftime("%Y-%m-%dT%H:%M:%SZ")
    s = yt.search().list(part="id", q=query, type="video", order="viewCount", publishedAfter=after,
                         maxResults=15, relevanceLanguage="en").execute()  # 100 quota units
    ids = [i["id"]["videoId"] for i in s.get("items", [])]
    if not ids:
        return 0, []
    v = yt.videos().list(part="statistics,snippet", id=",".join(ids)).execute()  # 1 unit
    ch_ids = list({x["snippet"]["channelId"] for x in v["items"]})
    c = yt.channels().list(part="statistics", id=",".join(ch_ids)).execute()  # 1 unit
    subs = {x["id"]: int(x["statistics"].get("subscriberCount", 0) or 0) for x in c["items"]}
    score, ev = 0.0, []
    for x in v["items"]:
        views = int(x["statistics"].get("viewCount", 0))
        if views < CFG["min_views_for_demand"]:
            continue
        sub = subs.get(x["snippet"]["channelId"], 0)
        ratio = views / max(sub, 1000)
        score += 1 + min(ratio, 20) / 5
        ev.append(f"{views:,} views, {sub:,} subs: {x['snippet']['title'][:70]}")
    return round(score, 2), ev[:4]


def judge(cands):
    """The quality gate for IDEAS: check every candidate against the brain, approve or reject with a reason,
    then take the best-scoring approved one. Returns None if the judge is unavailable."""
    try:
        r = llm_json(f"""You are the strict editor of the channel "{CFG['channel']}". Approve or reject each video idea
using ONLY the channel's brain below. Reject anything that breaks a rule, is generic, is a near-duplicate, or would be
hard to make well (thin Wikipedia coverage, no likely photos). Approve only ideas that are clearly great.

THE BRAIN:
{brain()}

Ideas: {json.dumps([{"i": k, "topic": c["topic"], "title": c.get("title", ""), "angle": c.get("angle", "")} for k, c in enumerate(cands)], ensure_ascii=False)}
JSON: {{"verdicts":[{{"i":0,"approve":true,"reason":"short"}}]}}""", temperature=0.1)
        v = r.get("verdicts", []) if isinstance(r, dict) else []
        ok = {x["i"] for x in v if isinstance(x, dict) and x.get("approve") and isinstance(x.get("i"), int)}
        for x in v:
            if isinstance(x, dict) and isinstance(x.get("i"), int) and x["i"] < len(cands):
                log(f"  judge {'APPROVE' if x.get('approve') else 'reject '} {cands[x['i']]['topic'][:60]} - {str(x.get('reason', ''))[:80]}")
        good = [c for k, c in enumerate(cands) if k in ok]
        log(f"judge: {len(good)}/{len(cands)} ideas approved")
        return max(good, key=lambda x: x["score"] or 0) if good else None
    except Exception as e:  # noqa: BLE001
        log(f"judge unavailable ({str(e)[:120]}); taking the best demand score")
        return None


def main():
    LN = CFG.get("lanes")   # variety lanes (see lanes.py); channels without them keep the old behaviour
    hist = lanes.history() if LN else []
    # published + dropped + still in the buffer or in flight: a fill that runs before an earlier one is published must not repeat it
    done = [p["topic"] for p in state()] + [p["topic"] for p in skipped()] + [h["topic"] for h in hist] + [h["title"] for h in hist if h.get("title")]
    wl = WISHLIST
    if wl.exists():
        for line in wl.read_text(encoding="utf-8").splitlines():
            # "topic | Wikipedia Page; Another Page" - the pages are optional but make research reliable
            t, _, pages = line.strip().partition("|")
            t = t.strip()
            wiki = [w.strip() for w in pages.split(";") if w.strip()]
            if t and not t.startswith("#") and not too_close(t, done):
                pick = {"topic": t, "query": t, "wiki": wiki, "angle": "", "score": None, "evidence": ["from wishlist.txt"]}
                break
        else:
            pick = None
    else:
        pick = None

    ser = None if (pick or LN) else series_now()
    series_block = ""
    lane = scope = None
    if ser and ser.get("news"):
        heads = news_now()
        log(f"series: news explainer ({len(heads)} headlines as signals)")
        series_block = f"""
NEWS EXPLAINER - this video explains the history and context behind something important happening in India right
now. Choose from today's headlines below: what a thoughtful viewer wants to finally understand (why it is happening,
how it started, what the numbers say, what most people get wrong). Never live/breaking news, never party politics or
elections, never unverified claims - only what Wikipedia and solid sources can back.
Today's headlines: {json.dumps(heads[:60], ensure_ascii=False)}"""
    elif ser:
        log(f"series: {ser['region']} - video {ser['n']}/{ser['of']} (cycle {ser['cycle']})")
        series_block = f"""
SERIES MODE - this video is {ser['n']} of {ser['of']} in the "{ser['region']}" series (cycle {ser['cycle']}).
EVERY topic you propose must be about {ser['region']}: something locally famous there that hardly anyone has made
good content about - not the obvious tourist facts everyone already knows. Spread the series across different
kinds of topics (history, a custom or festival and why it exists, a legend and the evidence behind it, geography,
a forgotten ruler or battle, a place, a craft or food and its origin, the history behind something in the news).
Already done in this series and overall are in the published list - don't repeat them."""
    if LN and not pick:
        lane = lanes.choose(LN, hist)
        scope = lanes.choose_scope(LN, lane, hist)
        series_block = lanes.prompt_block(LN, lane, scope, hist)
        log(f"lane: {lane['id']}" + (f" / {scope}" if scope else ""))
    if not pick:
        use_trends = (lane.get("trending") if lane else (not ser or ser.get("news")))
        trends = trending_now() if use_trends else []
        log(f"scout: {len(trends)} trending Wikipedia articles as signals")
        trend_line = ("At least a third of the topics should be inspired by what people are reading about RIGHT NOW (yesterday's most-read\n"
                      "Wikipedia articles below): find the curious, timeless question hiding behind a trending subject - the history behind\n"
                      "it, never a news report.\nTrending right now: " + json.dumps(trends[:80], ensure_ascii=False) + "\n") if trends else ""
        ideas = llm_json(
            f"""You plan videos for the YouTube channel "{CFG['channel']}". Niche: {CFG['niche']}
Example ideas: {json.dumps(CFG['seed_ideas'])}
Already published (do NOT repeat or closely overlap): {json.dumps(done[-120:])}
Propose {CFG['topic_candidates_per_day']} NEW video topics that follow THE CHANNEL'S BRAIN below exactly.

THE BRAIN (rules for this channel - follow them, never guess):
{brain()}

Each topic must be explainable with maps and real historical photos and have solid English Wikipedia coverage.
{trend_line}{series_block}
{("What this channel's own results show so far (follow these):" + chr(10) + learnings()) if learnings() else ""}
Return JSON: {{"topics":[{{"topic":"plain topic","query":"what a viewer types into YouTube search (3-7 words)",
"title":"click-worthy honest title under 65 chars","angle":"one sentence: the question the video answers",
"wiki":["2-3 exact English Wikipedia page titles"]}}]}}""", temperature=0.9)
        ideas = ideas.get("topics", []) if isinstance(ideas, dict) else ideas if isinstance(ideas, list) else []
        ideas = [i for i in ideas if isinstance(i, dict) and i.get("topic")]
        for i in ideas:
            i.setdefault("query", i["topic"]); i.setdefault("wiki", [])
        ideas = [i for i in ideas if not too_close(i["topic"], done)]
        if LN:
            kept = []
            for i in ideas:
                w = lanes.banned(LN, hist, i["topic"] + " " + i.get("title", "") + " " + " ".join(i.get("wiki", [])))
                if w or lanes.same_subject(i, hist):
                    log(f"  dropped {i['topic'][:60]!r}: " + (f"too much '{w}' lately" if w else "same subject as a recent video"))
                else:
                    kept.append(i)
            ideas = kept
        if not ideas:
            raise SystemExit("LLM gave no new topics")
        scored = []
        try:
            from upload_youtube import youtube
            yt = youtube()
            for i in ideas[: CFG["topics_to_score_per_day"]]:
                sc, ev = demand(yt, i["query"])
                log(f"demand {sc:>5}  {i['query']}")
                scored.append({**i, "score": sc, "evidence": ev})
        except (Exception, SystemExit) as e:  # noqa: BLE001  no/expired YouTube token: fall back to the LLM's order
            log(f"demand check skipped ({str(e)[:150]}); using LLM order")
            scored = [{**i, "score": None, "evidence": []} for i in ideas]
        pick = judge(scored) or max(scored, key=lambda x: x["score"] or 0)

    if ser and pick.get("evidence") != ["from wishlist.txt"]:
        pick["series"] = {"region": ser["region"], "n": ser["n"], "of": ser["of"], **({"news": True} if ser.get("news") else {})}
    if lane and pick.get("evidence") != ["from wishlist.txt"]:
        pick["lane"] = lane["id"]
        if scope:
            pick["scope"] = scope
    pick["date"] = dt.date.today().isoformat()
    out = STATE / "today_topic.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(pick, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"TOPIC: {pick['topic']}  (score {pick['score']})")
    return pick


if __name__ == "__main__":
    main()
