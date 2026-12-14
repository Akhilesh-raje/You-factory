"""Read-only channel statistics. Prints them encrypted (public-repo logs are readable by anyone)."""
import base64, datetime as dt, gzip, json, os, subprocess, urllib.parse, urllib.request, urllib.error

out = {}


def youtube():
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    info = json.loads(os.environ["YT_TOKEN_JSON"])
    c = Credentials.from_authorized_user_info(info)
    if not c.valid and c.refresh_token:
        c.refresh(Request())
    yt = build("youtube", "v3", credentials=c, cache_discovery=False)
    me = yt.channels().list(part="snippet,statistics,contentDetails", mine=True).execute()["items"][0]
    r = {"title": me["snippet"]["title"], "stats": me["statistics"], "created": me["snippet"]["publishedAt"]}
    ids, page = [], None
    while True:
        p = yt.playlistItems().list(part="contentDetails", playlistId=me["contentDetails"]["relatedPlaylists"]["uploads"],
                                    maxResults=50, pageToken=page).execute()
        ids += [i["contentDetails"]["videoId"] for i in p.get("items", [])]
        page = p.get("nextPageToken")
        if not page:
            break
    vids = []
    for i in range(0, len(ids), 50):
        for v in yt.videos().list(part="snippet,statistics,status,contentDetails", id=",".join(ids[i:i + 50])).execute()["items"]:
            s = v.get("statistics", {})
            vids.append({"id": v["id"], "t": v["snippet"]["title"], "pub": v["snippet"]["publishedAt"],
                         "priv": v["status"]["privacyStatus"], "at": v["status"].get("publishAt"),
                         "dur": v["contentDetails"]["duration"], "v": int(s.get("viewCount", 0)),
                         "l": int(s.get("likeCount", 0)), "c": int(s.get("commentCount", 0))})
    r["videos"] = vids
    try:
        ya = build("youtubeAnalytics", "v2", credentials=c, cache_discovery=False)
        q = lambda **k: ya.reports().query(ids="channel==MINE", startDate="2026-12-01",
                                           endDate=dt.date.today().isoformat(), **k).execute()
        m = "views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,subscribersGained"
        r["totals"] = q(metrics=m).get("rows")
        r["daily"] = q(metrics="views,estimatedMinutesWatched,subscribersGained", dimensions="day").get("rows")
        r["per_video"] = q(metrics=m, dimensions="video", sort="-views", maxResults=100).get("rows")
        r["traffic"] = q(metrics="views", dimensions="insightTrafficSourceType").get("rows")
        r["countries"] = q(metrics="views", dimensions="country", sort="-views", maxResults=6).get("rows")
    except Exception as e:  # noqa: BLE001
        r["analytics_error"] = str(e)[:200]
    return r


def instagram():
    token = os.environ["IG_ACCESS_TOKEN"].strip()
    base = "https://graph.instagram.com/v21.0" if token.startswith("IG") else "https://graph.facebook.com/v21.0"
    me = "me" if token.startswith("IG") else os.environ["IG_USER_ID"].strip()

    def get(path, **p):
        url = f"{base}/{path}?" + urllib.parse.urlencode({**p, "access_token": token})
        try:
            return json.loads(urllib.request.urlopen(url, timeout=60).read())
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"{e.code} {e.read()[:200]!r}".replace(token, "***"))

    r = {"profile": get(me, fields="username,followers_count,media_count")}
    media = get(f"{me}/media", fields="id,caption,media_type,media_product_type,timestamp,like_count,comments_count",
                limit=100).get("data", [])
    for m in media:
        m["caption"] = (m.get("caption") or "")[:70]
        try:
            for x in get(f"{m['id']}/insights", metric="views,reach")["data"]:
                m[x["name"]] = x["values"][0]["value"]
        except Exception as e:  # noqa: BLE001
            r.setdefault("insights_error", str(e)[:200])
    r["media"] = media
    return r


for name, fn, key in (("youtube", youtube, "YT_TOKEN_JSON"), ("instagram", instagram, "IG_ACCESS_TOKEN")):
    try:
        out[name] = fn() if os.environ.get(key) else {"error": "not connected"}
    except Exception as e:  # noqa: BLE001
        out[name] = {"error": type(e).__name__ + ": " + str(e)[:200]}

open("/tmp/s.gz", "wb").write(gzip.compress(json.dumps(out).encode()))
subprocess.run(["openssl", "smime", "-encrypt", "-binary", "-aes-256-cbc", "-in", "/tmp/s.gz", "-outform", "DER",
                "-out", "/tmp/s.enc", "stats-cert.pem"], check=True)
b = base64.b64encode(open("/tmp/s.enc", "rb").read()).decode()
for i in range(0, len(b), 1000):
    print("STATS " + b[i:i + 1000])
