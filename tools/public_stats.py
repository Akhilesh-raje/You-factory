import json, os
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
c = Credentials.from_authorized_user_info(json.loads(os.environ["YT_TOKEN_JSON"]))
if not c.valid:
    c.refresh(Request())
yt = build("youtube", "v3", credentials=c, cache_discovery=False)
ids = "6lswpml-MWA,LC4pKi8Hq74,Ek0UK9tU1Os,GtBeulUO3Dw,qKpgKfNfPQI"
v = yt.videos().list(part="snippet,statistics,status", id=ids).execute()["items"]
for x in v:
    s = x["statistics"]
    print("PUB", json.dumps([x["snippet"]["title"], x["snippet"]["publishedAt"], x["status"].get("privacyStatus"), s.get("viewCount"), s.get("likeCount")]))
if v:
    ch = yt.channels().list(part="snippet,statistics", id=v[0]["snippet"]["channelId"]).execute()["items"][0]
    print("CH", ch["snippet"]["title"], json.dumps(ch["statistics"]))
