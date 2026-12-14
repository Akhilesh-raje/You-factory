import json, os
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
c = Credentials.from_authorized_user_info(json.loads(os.environ["YT_TOKEN_JSON"]))
if not c.valid:
    c.refresh(Request())
yt = build("youtube", "v3", credentials=c, cache_discovery=False)
TITLE = "Why Could Ancient Ships Never Cross This 30-Mile Ridge?"
me = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]
ids = [i["contentDetails"]["videoId"] for i in yt.playlistItems().list(
    part="contentDetails", playlistId=me["contentDetails"]["relatedPlaylists"]["uploads"], maxResults=25).execute()["items"]]
vids = yt.videos().list(part="snippet,status", id=",".join(ids)).execute()["items"]
hit = [v for v in vids if v["snippet"]["title"].strip() == TITLE]
assert len(hit) == 1, f"expected one video, found {len(hit)}"
s = hit[0]["status"]
print("BEFORE", hit[0]["id"], s["privacyStatus"], s.get("publishAt"))
if s["privacyStatus"] != "public":
    # only a video that was scheduled to go out: one held by the reviewer has no publish time and stays private
    assert s.get("publishAt"), "not scheduled (held for review) - left private"
    keep = {k: s[k] for k in ("embeddable", "license", "selfDeclaredMadeForKids", "publicStatsViewable") if k in s}
    yt.videos().update(part="status", body={"id": hit[0]["id"], "status": {**keep, "privacyStatus": "public"}}).execute()
now = yt.videos().list(part="status", id=hit[0]["id"]).execute()["items"][0]["status"]
print("AFTER", "https://youtu.be/" + hit[0]["id"], now["privacyStatus"])
