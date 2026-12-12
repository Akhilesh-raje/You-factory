"""
The learning loop: read how every recent video actually did, and turn that into short, concrete
lessons that the topic picker and the script writer read before making the next video.

  python scripts/learn.py           # at most once a day (skips if lessons are < 20 h old)
  python scripts/learn.py --force

Writes factory/state/learnings.json:
  {"updated": ..., "lessons": "...", "videos": [per-video numbers]}
Uses the YouTube Data API (views/likes/comments, always available) and, if the token has the
yt-analytics.readonly scope AND "YouTube Analytics API" is enabled in the Google Cloud project,
the Analytics API too (average % watched, minutes watched, subscribers gained per video) -
the numbers that actually decide whether YouTube recommends a video.
"""
import argparse, datetime as dt, json, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "factory"))
sys.path.insert(0, str(ROOT / "scripts"))
from common import CFG, STATE, llm_json, log  # noqa: E402

OUT = STATE / "learnings.json"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    old = json.loads(OUT.read_text()) if OUT.exists() else {}
    if old.get("updated") and not a.force:
        age = dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(old["updated"])
        if age < dt.timedelta(hours=20):
            log(f"learnings are {age} old - skipping"); return

    from upload_youtube import youtube, creds, has_scope
    yt = youtube()
    me = yt.channels().list(part="id,contentDetails,statistics", mine=True).execute()["items"][0]
    items = yt.playlistItems().list(part="contentDetails", playlistId=me["contentDetails"]["relatedPlaylists"]["uploads"],
                                    maxResults=50).execute().get("items", [])
    ids = [i["contentDetails"]["videoId"] for i in items]
    if not ids:
        log("no uploads yet"); return
    vids = yt.videos().list(part="snippet,statistics,contentDetails,status", id=",".join(ids)).execute().get("items", [])
    now = dt.datetime.now(dt.timezone.utc)
    rows = {}
    for v in vids:
        if v["status"].get("privacyStatus") != "public":
            continue
        pub = dt.datetime.fromisoformat(v["snippet"]["publishedAt"].replace("Z", "+00:00"))
        hours = max((now - pub).total_seconds() / 3600, 1)
        st = v["statistics"]
        views = int(st.get("viewCount", 0))
        rows[v["id"]] = {"title": v["snippet"]["title"], "short": "#shorts" in v["snippet"]["title"].lower(),
                         "age_h": round(hours), "views": views, "views_per_day": round(views / hours * 24, 1),
                         "likes": int(st.get("likeCount", 0)), "comments": int(st.get("commentCount", 0))}

    if has_scope("yt-analytics"):
        try:
            from googleapiclient.discovery import build
            ya = build("youtubeAnalytics", "v2", credentials=creds(), cache_discovery=False)
            r = ya.reports().query(ids="channel==MINE", startDate=(now - dt.timedelta(days=90)).date().isoformat(),
                                   endDate=now.date().isoformat(), dimensions="video",
                                   metrics="views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,subscribersGained",
                                   sort="-views", maxResults=50).execute()
            for vid, views, mins, avd, avp, subs in r.get("rows", []):
                if vid in rows:
                    rows[vid].update(minutes_watched=mins, avg_view_seconds=avd, avg_percent_watched=round(avp, 1),
                                     subs_gained=subs)
            log(f"analytics: {len(r.get('rows', []))} videos")
        except Exception as e:  # noqa: BLE001  API not enabled in the Cloud project yet
            log(f"analytics unavailable ({str(e)[:200]}) - using public counts only")
    else:
        log("token has no analytics scope yet (re-run get_token.py) - using public counts only")

    # what the reviewer predicted before publishing, so the lessons can say how good its judgement is
    from common import state as _published
    for p in _published():
        yid = (p.get("youtube") or {}).get("long")
        if yid in rows and (p.get("review") or {}).get("prediction"):
            rows[yid]["predicted_overall"] = p["review"]["prediction"].get("overall")
    data = sorted(rows.values(), key=lambda x: -x["views_per_day"])
    if len(data) < 3:
        log("fewer than 3 public videos - not enough to learn from yet")
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps({"updated": now.isoformat(), "lessons": "", "videos": data}, indent=1))
        return
    r = llm_json(f"""You are the growth analyst for the YouTube channel "{CFG['channel']}" (world history & geography,
animated maps). Here is how its videos performed (views_per_day normalises for age; avg_percent_watched and
subs_gained are the strongest signals when present; Shorts and long videos are judged separately):
{json.dumps(data, ensure_ascii=False)}
Previous lessons: {old.get('lessons', '(none)')}

Where "predicted_overall" (the reviewer's 1-10 guess before publishing) exists, also say in one lesson how well
those predictions matched reality and what the reviewer over- or under-rates.
Write 4-8 short, concrete lessons the next videos should follow: which topic types, title patterns and angles
over- or under-perform, and what to do more / less of. Only claim what the numbers support; with little data,
say what to test next instead of over-concluding. Keep lessons that still hold, drop ones the new data contradicts.
JSON: {{"lessons":["...", "..."]}}""", temperature=0.3)
    lessons = r.get("lessons", []) if isinstance(r, dict) else r if isinstance(r, list) else []
    text = "\n".join(f"- {x}" for x in lessons if isinstance(x, str))[:2000]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"updated": now.isoformat(), "lessons": text, "videos": data}, ensure_ascii=False, indent=1))
    log("lessons:\n" + text)


if __name__ == "__main__":
    main()
