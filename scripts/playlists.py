"""
Series playlists, kept up to date automatically. Every public long video is put into one series
("Animals of Ancient War", "Empires of India", ...). An AI picks the series, reusing an existing
one whenever it fits, so the channel ends up with a handful of strong playlists, not dozens of
one-video ones. Playlists keep viewers watching video after video and also show up in search.

  python scripts/playlists.py          (run from .github/workflows/engage.yml)
  python scripts/playlists.py --dry

State: factory/state/playlists.json  {"series": {name: playlist_id}, "done": [video ids]}
"""
import argparse, json, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "factory"))
sys.path.insert(0, str(ROOT / "scripts"))
from common import CFG, STATE as _STATE_DIR, llm_json, log, state  # noqa: E402

STATE = _STATE_DIR / "playlists.json"
MAX_SERIES = 8


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    s = json.loads(STATE.read_text()) if STATE.exists() else {}
    s.setdefault("series", {}); s.setdefault("done", [])

    from upload_youtube import youtube
    yt = youtube()
    me = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]
    items = yt.playlistItems().list(part="contentDetails", playlistId=me["contentDetails"]["relatedPlaylists"]["uploads"],
                                    maxResults=50).execute().get("items", [])
    ids = [i["contentDetails"]["videoId"] for i in items]
    vids = yt.videos().list(part="snippet,status", id=",".join(ids)).execute().get("items", []) if ids else []
    todo = [v for v in vids if v["status"].get("privacyStatus") == "public"
            and "#shorts" not in v["snippet"]["title"].lower() and v["id"] not in s["done"]]
    if not todo:
        log("playlists: nothing new"); return

    # Series channels (e.g. one series per Indian state): the playlist is the region's series - no AI needed.
    ser_of = {p["youtube"]["long"]: p["series"] for p in state()
              if isinstance(p.get("series"), dict) and isinstance(p.get("youtube"), dict) and p["youtube"].get("long")}
    scfg = CFG.get("series") or {}
    fmt = scfg.get("playlist_name", "{region} Series")
    name_of = lambda sr: scfg.get("news_playlist", "News Explained") if sr.get("news") else fmt.format(region=sr["region"])
    region_of = ser_of
    assign = [{"id": v["id"], "series": name_of(ser_of[v["id"]])} for v in todo if v["id"] in ser_of]
    todo = [v for v in todo if v["id"] not in region_of]

    r = {"assign": [], "new_series": []} if not todo else llm_json(f"""You organise the YouTube channel "{CFG['channel']}" (world history & geography) into SERIES playlists.
Existing series: {json.dumps(list(s['series']))}
Put each video below into exactly one series. Reuse an existing series whenever it reasonably fits. Only create a
new series if none fits, and keep the channel to at most {MAX_SERIES} series in total. A series name is 2-5 words,
broad enough for many future videos, searchable, Title Case (e.g. "Animals of Ancient War", "Why Countries Are Rich",
"Empires of India", "Geography Explained"). For a NEW series also write a 2-sentence playlist description
with natural search keywords.
Videos: {json.dumps([{"id": v["id"], "title": v["snippet"]["title"]} for v in todo], ensure_ascii=False)}
JSON: {{"assign":[{{"id":"...","series":"..."}}], "new_series":[{{"name":"...","description":"..."}}]}}""", temperature=0.3, cheap=True)
    r = r if isinstance(r, dict) else {}
    desc = {n.get("name"): n.get("description", "") for n in r.get("new_series", []) if isinstance(n, dict)}
    ok_ids = {v["id"] for v in todo} | {a["id"] for a in assign}
    for x in assign + list(r.get("assign", [])):
        if not isinstance(x, dict) or x.get("id") not in ok_ids or not x.get("series"):
            continue
        name = str(x["series"]).strip()[:150]
        if name not in s["series"] and len(s["series"]) >= MAX_SERIES and x not in assign:
            log(f"  series cap reached; skipping new series {name!r}"); continue
        log(f"playlist {name!r} <- {x['id']}")
        if a.dry:
            continue
        try:
            if name not in s["series"]:
                pl = yt.playlists().insert(part="snippet,status", body={
                    "snippet": {"title": name, "description": (desc.get(name) or f"{name} - a {CFG['channel']} series.")[:4900]},
                    "status": {"privacyStatus": "public"}}).execute()
                s["series"][name] = pl["id"]
                log(f"  created playlist {pl['id']}")
            yt.playlistItems().insert(part="snippet", body={"snippet": {
                "playlistId": s["series"][name], "resourceId": {"kind": "youtube#video", "videoId": x["id"]}}}).execute()
            s["done"].append(x["id"])
        except Exception as e:  # noqa: BLE001  quota etc.: try again next run
            if "409" in str(e) or "already exists" in str(e):  # it's in the playlist already: done
                s["done"].append(x["id"]); continue
            log(f"  ! playlist step failed: {str(e)[:200]}")
    if not a.dry:
        STATE.parent.mkdir(parents=True, exist_ok=True)
        STATE.write_text(json.dumps(s, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
