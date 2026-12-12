"""
Show the real YouTube status of the channel's latest uploads, and publish any video whose
scheduled time has passed but is still private (a safety net: YouTube sometimes doesn't flip
scheduled uploads, and Shorts that should be live stay private).

  python scripts/yt_status.py              # report only
  python scripts/yt_status.py --fix        # also publish overdue scheduled videos
"""
import argparse, datetime as dt, json, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fix", action="store_true")
    a = ap.parse_args()
    from upload_youtube import youtube
    yt = youtube()
    me = yt.channels().list(part="contentDetails,status,snippet", mine=True).execute()["items"][0]
    print(f"channel: {me['snippet']['title']} ({me['snippet'].get('customUrl', '')})")
    print("channel status:", json.dumps(me.get("status", {})))
    items = yt.playlistItems().list(part="contentDetails", playlistId=me["contentDetails"]["relatedPlaylists"]["uploads"],
                                    maxResults=30).execute().get("items", [])
    ids = [i["contentDetails"]["videoId"] for i in items]
    vids = yt.videos().list(part="snippet,status,contentDetails", id=",".join(ids)).execute().get("items", []) if ids else []
    now = dt.datetime.now(dt.timezone.utc)
    for v in vids:
        st = v["status"]
        pub = st.get("publishAt")
        up = dt.datetime.fromisoformat(v["snippet"]["publishedAt"].replace("Z", "+00:00"))
        overdue = st.get("privacyStatus") == "private" and (
            (pub and dt.datetime.fromisoformat(pub.replace("Z", "+00:00")) < now)
            # a Short left private with NO schedule (the very first run uploaded drafts): publish it too
            or (not pub and "#shorts" in v["snippet"]["title"].lower() and now - up > dt.timedelta(hours=2)))
        print(f"{v['id']}  {st.get('privacyStatus'):8} publishAt={pub}  upload={st.get('uploadStatus')} "
              f"{('rejected=' + st['rejectionReason']) if st.get('rejectionReason') else ''}"
              f"{('failed=' + st['failureReason']) if st.get('failureReason') else ''} "
              f"kids={st.get('madeForKids')} dur={v['contentDetails'].get('duration')}  {v['snippet']['title'][:60]}"
              f"{'  <- OVERDUE' if overdue else ''}")
        if overdue and a.fix:
            try:
                yt.videos().update(part="status", body={"id": v["id"], "status": {
                    "privacyStatus": "public", "selfDeclaredMadeForKids": False,
                    "containsSyntheticMedia": st.get("containsSyntheticMedia", True)}}).execute()
                print(f"   -> published {v['id']}")
            except Exception as e:  # noqa: BLE001
                print(f"   ! could not publish {v['id']}: {str(e)[:300]}")


if __name__ == "__main__":
    main()
