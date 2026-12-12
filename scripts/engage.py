"""
Thank and answer the people who comment, on YouTube and Instagram, and link every YouTube Short
to its full video. Runs every few hours from .github/workflows/engage.yml.

  python scripts/engage.py            # reply for real
  python scripts/engage.py --dry      # show what it would post, post nothing

What it does:
  - Reads the comments on the channel's latest uploads / Reels.
  - Skips spam, bots, links, hate, and anything it already answered (factory/state/engaged.json).
  - Writes ONE short, specific reply per real comment: thanks them for what they actually said,
    answers a question if there is one, gracefully accepts a correction. Never argues, never
    begs for subs in every reply, never posts links in replies.
  - Posts one comment on each YouTube Short: "Full story: https://youtu.be/<long video>".
Daily caps keep it human-paced and inside the YouTube API quota (a reply costs 50 units):
  MAX_REPLIES_PER_DAY (default 20 per platform), MAX_REPLIES_PER_RUN (default 6 per platform).
YouTube needs YT_TOKEN_JSON; Instagram needs IG_ACCESS_TOKEN with the comments permission
(instagram_business_manage_comments) - without it Instagram is skipped with a note, nothing breaks.
"""
import argparse, datetime as dt, json, os, pathlib, re, sys, urllib.parse, urllib.request, urllib.error

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "factory"))
sys.path.insert(0, str(ROOT / "scripts"))
from common import CFG, STATE as _STATE_DIR, llm_json, log  # noqa: E402

STATE = _STATE_DIR / "engaged.json"
PER_DAY = int(os.environ.get("MAX_REPLIES_PER_DAY") or 20)
PER_RUN = int(os.environ.get("MAX_REPLIES_PER_RUN") or 6)
TODAY = dt.date.today().isoformat()
SPAM = re.compile(r"https?://|www\.|\.com\b|telegram|whatsapp|t\.me/|dm me|check my channel|sub ?4 ?sub|crypto|forex|\+\d{6,}", re.I)


def load():
    s = json.loads(STATE.read_text()) if STATE.exists() else {}
    for k in ("yt", "ig", "linked"):
        s.setdefault(k, [])
    s.setdefault("count", {})
    if s["count"].get("day") != TODAY:
        s["count"] = {"day": TODAY, "yt": 0, "ig": 0}
    return s


def save(s):
    for k in ("yt", "ig", "linked"):
        s[k] = s[k][-3000:]
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(s, indent=1))


def write_replies(items):
    """items: [{id, video, text, author}] -> {id: reply or None}. One LLM call for the batch."""
    if not items:
        return {}
    r = llm_json(f"""You run the comment section of "{CFG['channel']}", a world history & geography channel
(animated maps, archival photos). Write a reply to each viewer comment below, as the channel.

Rules:
- Thank them for the SPECIFIC thing they said - never a generic "Thanks for watching!". Vary the wording;
  no two replies may start the same way.
- If they ask a question, answer it in one or two plain sentences, only if you are sure of the fact;
  otherwise say it's a great idea for a future video.
- If they point out a mistake, thank them warmly and accept it, without arguing.
- If they suggest a topic, thank them and say it's going on the list.
- 1-2 sentences, under 220 characters. Friendly, human, a little warm wit is fine; at most one emoji.
- Never include links, never ask them to subscribe/like, never mention AI, never argue about politics or
  religion (stay neutral and kind), reply in the commenter's language.
- Return null for comments that should get NO reply: spam, bots, self-promotion, hate, harassment,
  sexual content, gibberish, or a comment that is just an emoji / one word.

Comments: {json.dumps([{"id": i["id"], "video": i["video"], "comment": i["text"][:500]} for i in items], ensure_ascii=False)}
Return JSON: {{"replies":[{{"id":"...","reply":"... or null"}}]}}""", temperature=0.8, cheap=True)
    rows = r.get("replies", []) if isinstance(r, dict) else r if isinstance(r, list) else []
    out = {}
    for x in rows:
        if isinstance(x, dict) and x.get("id"):
            rep = x.get("reply")
            out[x["id"]] = rep.strip()[:300] if isinstance(rep, str) and rep.strip() and not SPAM.search(rep) else None
    return out


# ---------------------------------------------------------------- YouTube
def youtube_side(s, dry):
    if not os.environ.get("YT_TOKEN_JSON") and not (ROOT / "secrets" / "token.json").exists():
        log("youtube: no token, skipped"); return
    from upload_youtube import youtube
    yt = youtube()
    me = yt.channels().list(part="id,contentDetails", mine=True).execute()["items"][0]
    my_id, uploads = me["id"], me["contentDetails"]["relatedPlaylists"]["uploads"]
    items = yt.playlistItems().list(part="contentDetails", playlistId=uploads, maxResults=30).execute().get("items", [])
    ids = [i["contentDetails"]["videoId"] for i in items]
    if not ids:
        return
    vids = yt.videos().list(part="snippet,status", id=",".join(ids)).execute().get("items", [])
    public = [v for v in vids if v["status"].get("privacyStatus") == "public"]

    # 1) every public Short gets one comment linking its full video (link is in its description)
    for v in public:
        if v["id"] in s["linked"]:
            continue
        m = re.search(r"Full documentary: (https://youtu\.be/[\w-]+)", v["snippet"].get("description", ""))
        if not m:
            continue
        text = f"🎬 Full story here: {m.group(1)}"
        log(f"youtube link comment on {v['id']}: {text}")
        if not dry:
            try:
                yt.commentThreads().insert(part="snippet", body={"snippet": {"videoId": v["id"], "topLevelComment": {
                    "snippet": {"textOriginal": text}}}}).execute()
            except Exception as e:  # noqa: BLE001  comments off / quota: try again next run
                log(f"  link comment failed: {str(e)[:200]}"); continue
            s["linked"].append(v["id"])

    # 2) replies
    room = min(PER_RUN, PER_DAY - s["count"]["yt"])
    if room <= 0:
        log("youtube: daily reply cap reached"); return
    todo = []
    for v in public[:20]:
        try:
            th = yt.commentThreads().list(part="snippet,replies", videoId=v["id"], maxResults=50, order="time",
                                          textFormat="plainText").execute().get("items", [])
        except Exception as e:  # noqa: BLE001  comments disabled on this video
            log(f"  comments unavailable on {v['id']}: {str(e)[:120]}"); continue
        for t in th:
            top = t["snippet"]["topLevelComment"]["snippet"]
            if t["id"] in s["yt"] or top.get("authorChannelId", {}).get("value") == my_id:
                continue
            answered = any(r["snippet"].get("authorChannelId", {}).get("value") == my_id
                           for r in t.get("replies", {}).get("comments", []))
            text = top.get("textDisplay", "")
            if answered or SPAM.search(text) or len(text.strip()) < 3:
                s["yt"].append(t["id"]); continue
            todo.append({"id": t["id"], "video": v["snippet"]["title"], "text": text})
    todo = todo[: room * 2]  # some will come back null (spam etc.)
    replies = write_replies(todo)
    posted = 0
    for c in todo:
        if posted >= room:
            break
        rep = replies.get(c["id"])
        s["yt"].append(c["id"])
        if not rep:
            continue
        log(f"youtube reply -> {c['text'][:70]!r}\n    {rep}")
        if dry:
            posted += 1; continue
        try:
            yt.comments().insert(part="snippet", body={"snippet": {"parentId": c["id"], "textOriginal": rep}}).execute()
            posted += 1
        except Exception as e:  # noqa: BLE001
            log(f"  reply failed: {str(e)[:200]}")
    s["count"]["yt"] += posted
    log(f"youtube: {posted} replies posted")


# ---------------------------------------------------------------- Instagram
def ig(method, path, **params):
    tok = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    host = "https://graph.instagram.com" if tok.startswith("IG") else "https://graph.facebook.com"
    q = urllib.parse.urlencode({**params, "access_token": tok})
    req = (urllib.request.Request(f"{host}/{path}?{q}") if method == "GET"
           else urllib.request.Request(f"{host}/{path}", data=q.encode(), method="POST"))
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Instagram {e.code}: {e.read().decode('utf-8', 'replace')[:300]}")


def instagram_side(s, dry):
    tok = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    if not tok:
        log("instagram: no token, skipped"); return
    room = min(PER_RUN, PER_DAY - s["count"]["ig"])
    if room <= 0:
        log("instagram: daily reply cap reached"); return
    acct = "me" if tok.startswith("IG") else os.environ.get("IG_USER_ID", "")
    try:
        me = ig("GET", acct, fields="id,username")
        media = ig("GET", f"{acct}/media", fields="id,caption,timestamp", limit=15).get("data", [])
    except RuntimeError as e:
        if "API access blocked" in str(e):
            log("::warning::Instagram says 'API access blocked'. Open the Instagram app > Settings > Account status "
                "(and developers.facebook.com > your app > Alerts) to see why; posting resumes once it's lifted.")
        log(f"instagram: skipped ({e})"); return
    todo = []
    for m in media:
        try:
            cs = ig("GET", f"{m['id']}/comments", fields="id,text,username,replies{username}", limit=50).get("data", [])
        except RuntimeError as e:
            log(f"instagram: can't read comments - the token needs the 'instagram_business_manage_comments' "
                f"permission ({str(e)[:160]})"); return
        for c in cs:
            if c["id"] in s["ig"] or c.get("username") == me.get("username"):
                continue
            answered = any(r.get("username") == me.get("username") for r in c.get("replies", {}).get("data", []))
            text = c.get("text", "")
            if answered or SPAM.search(text) or len(text.strip()) < 3:
                s["ig"].append(c["id"]); continue
            todo.append({"id": c["id"], "video": (m.get("caption") or "")[:80], "text": text})
    todo = todo[: room * 2]
    replies = write_replies(todo)
    posted = 0
    for c in todo:
        if posted >= room:
            break
        rep = replies.get(c["id"])
        s["ig"].append(c["id"])
        if not rep:
            continue
        log(f"instagram reply -> {c['text'][:70]!r}\n    {rep}")
        if dry:
            posted += 1; continue
        try:
            ig("POST", f"{c['id']}/replies", message=rep)
            posted += 1
        except RuntimeError as e:
            log(f"  reply failed: {str(e)[:200]}")
    s["count"]["ig"] += posted
    log(f"instagram: {posted} replies posted")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    s = load()
    for side in (youtube_side, instagram_side):
        try:
            side(s, a.dry)
        except (Exception, SystemExit) as e:  # noqa: BLE001  one platform failing must not stop the other
            log(f"{side.__name__} failed: {str(e)[:300]}")
    if not a.dry:
        save(s)


if __name__ == "__main__":
    main()
