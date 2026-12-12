"""Pick today's topic: the LLM proposes candidates in the channel's niche, the official YouTube Data API
measures demand (big recent videos, small channels that broke out), already-covered topics are skipped.
A line in factory/wishlist.txt always wins (your manual override): the first unused line is taken.

  python factory/find_topic.py            -> writes factory/state/today_topic.json
"""
import datetime as dt, json, os, re, sys
from common import CFG, FACTORY, ROOT, learnings, llm_json, log, skipped, state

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


def main():
    done = [p["topic"] for p in state()] + [p["topic"] for p in skipped()]
    wl = FACTORY / "wishlist.txt"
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

    if not pick:
        ideas = llm_json(
            f"""You plan videos for the YouTube channel "{CFG['channel']}". Niche: {CFG['niche']}
Example ideas: {json.dumps(CFG['seed_ideas'])}
Already published (do NOT repeat or closely overlap): {json.dumps(done[-120:])}
Propose {CFG['topic_candidates_per_day']} NEW video topics. THE CHANNEL'S THEME: each video is ONE oddly specific question
that a curious person would type into Google at 2 a.m. - unexpected, concrete, a little strange, with a satisfying
answer. Phrase every topic AS that question ("How were camels trained for war?", "What did Alexander's men think when
they first saw elephants?", "Why does this tribe still refuse all contact?"). NEVER generic overviews ("The history of
Rome", "The Ottoman Empire explained"). Good sources of such questions: strange customs and rituals, why a people or
religion is the way it is today, odd borders and capitals, animals and tricks in ancient wars, first encounters between
cultures, things that "should" have happened but didn't. Questions about peoples, tribes and religions are welcome -
ask them with curiosity and respect (explain WHY they are the way they are; never mock, insult or stereotype a group,
which also gets videos demonetized). Each must be explainable with maps and real historical photos, and have solid
English Wikipedia coverage. The "title" should keep the question form.
At least a third of the topics should be the HISTORY BEHIND something currently in the news or trending online
right now - a border dispute, a conflict, an election that redrew influence, a natural disaster that reshaped a
region, a resource discovery, a country renaming itself or changing its flag/capital, and similar - told as "the
real story behind X", never as a live news report (no breaking-news claims, no numbers you cannot also find on
Wikipedia). Use your own knowledge of what's currently happening in the world to choose these.
{("What this channel's own results show so far (follow these):" + chr(10) + learnings()) if learnings() else ""}
Return JSON: {{"topics":[{{"topic":"plain topic","query":"what a viewer types into YouTube search (3-7 words)",
"title":"click-worthy honest title under 65 chars","angle":"one sentence: the question the video answers",
"wiki":["2-3 exact English Wikipedia page titles"]}}]}}""", temperature=0.9)
        ideas = ideas.get("topics", []) if isinstance(ideas, dict) else ideas if isinstance(ideas, list) else []
        ideas = [i for i in ideas if isinstance(i, dict) and i.get("topic")]
        for i in ideas:
            i.setdefault("query", i["topic"]); i.setdefault("wiki", [])
        ideas = [i for i in ideas if not too_close(i["topic"], done)]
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
        pick = max(scored, key=lambda x: x["score"] or 0)

    pick["date"] = dt.date.today().isoformat()
    out = FACTORY / "state" / "today_topic.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(pick, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"TOPIC: {pick['topic']}  (score {pick['score']})")
    return pick


if __name__ == "__main__":
    main()
