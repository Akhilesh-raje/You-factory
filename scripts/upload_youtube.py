"""
Upload a finished episode (and its Shorts) to YouTube with the official Data API v3, scheduled.

  python scripts/upload_youtube.py <name> --publish "2026-12-20 10:00" --tz America/New_York
  python scripts/upload_youtube.py <name> --dry          # show what would be uploaded, upload nothing

Reads out/<name>-manifest.json (written by pipeline.mjs) and out/<name>-youtube.txt
(TITLE / DESCRIPTION / TAGS blocks). Uploads the long video, its thumbnail and captions, then
each Short, scheduled around the long video: 2 Shorts before it (-4 h, -2 h), the rest after
(+2 h, +4 h, ...), as references/upload.md recommends. Already-uploaded files are remembered
in out/<name>-uploaded.json, so running it again never uploads twice.

One-time setup (free):
  1. console.cloud.google.com -> new project -> enable "YouTube Data API v3".
  2. OAuth consent screen (External, add yourself as test user) -> Credentials -> OAuth client ID
     -> "Desktop app" -> download JSON as  secrets/client_secret.json  (never commit it).
  3. pip install google-api-python-client google-auth-oauthlib
  4. First run opens a browser to sign in; the token is saved to secrets/token.json.
     For a server/GitHub Actions, copy that token.json into a secret (see .github/workflows).

IMPORTANT: until your Google Cloud project passes YouTube's API compliance audit, every video
uploaded through the API is locked to PRIVATE. Apply with the "YouTube API Services - Audit and
Quota Extension Form". Until then, use --private-only and publish by hand in YouTube Studio.
"""
import argparse, datetime as dt, json, os, pathlib, re, sys
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parent.parent
# Google rejects youtube.upload/youtube.force-ssl requested together with drive.file in ONE
# consent screen for an unverified app ("scopes that cannot be requested together"). So this
# is two separate OAuth logins/tokens, not one: YouTube scopes -> token.json / YT_TOKEN_JSON,
# Drive scope -> token_drive.json / DRIVE_TOKEN_JSON. Same Google account, two approvals.
YT_SCOPES = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.force-ssl"]
DRIVE_SCOPES = ["https://www.googleapis.com/auth/drive.file"]  # only folders/files this app creates
SECRETS = ROOT / "secrets"


def _creds(scopes, token_name, env_var):
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from google_auth_oauthlib.flow import InstalledAppFlow
    tok = SECRETS / token_name
    creds = None
    if os.environ.get(env_var):  # CI: token passed as a secret
        creds = Credentials.from_authorized_user_info(json.loads(os.environ[env_var]), scopes)
    elif tok.exists():
        creds = Credentials.from_authorized_user_file(str(tok), scopes)
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
    if not creds or not creds.valid:
        flow = InstalledAppFlow.from_client_secrets_file(str(SECRETS / "client_secret.json"), scopes)
        creds = flow.run_local_server(port=0)
        SECRETS.mkdir(exist_ok=True)
        tok.write_text(creds.to_json())
    return creds


def creds():  # YouTube scopes - kept as the default for existing callers
    return _creds(YT_SCOPES, "token.json", "YT_TOKEN_JSON")


def drive_creds():
    return _creds(DRIVE_SCOPES, "token_drive.json", "DRIVE_TOKEN_JSON")


def youtube():
    from googleapiclient.discovery import build
    return build("youtube", "v3", credentials=creds(), cache_discovery=False)


def parse_meta(path):
    """Split <name>-youtube.txt into TITLE / DESCRIPTION / TAGS."""
    txt = pathlib.Path(path).read_text(encoding="utf-8")
    blocks = dict(re.findall(r"^(TITLE|DESCRIPTION|TAGS)\s*\n(.*?)(?=^\s*(?:TITLE|DESCRIPTION|TAGS)\s*$|\Z)", txt, re.S | re.M))
    title = blocks.get("TITLE", "").strip()
    if len(title) > 100:
        sys.exit(f"Title is {len(title)} characters; YouTube allows 100 (aim for <= 70).")
    tags = [t.strip() for t in blocks.get("TAGS", "").split(",") if t.strip()]
    while len(", ".join(tags)) > 490:  # YouTube caps tags at 500 characters
        tags.pop()
    return title, blocks.get("DESCRIPTION", "").strip()[:5000], tags


def upload(yt, file, title, desc, tags, when, private_only, made_for_kids=False):
    from googleapiclient.http import MediaFileUpload
    status = {"selfDeclaredMadeForKids": made_for_kids, "containsSyntheticMedia": True}  # AI narration: disclosing does not limit reach or monetization
    if private_only or when is None:
        status["privacyStatus"] = "private"
    else:
        status.update(privacyStatus="private", publishAt=when.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    body = {"snippet": {"title": title[:100], "description": desc, "tags": tags, "categoryId": "27", "defaultLanguage": "en", "defaultAudioLanguage": "en"},
            "status": status}
    req = yt.videos().insert(part="snippet,status", body=body, media_body=MediaFileUpload(str(ROOT / file), chunksize=16 * 1024 * 1024, resumable=True))
    resp = None
    while resp is None:
        st, resp = req.next_chunk()
        if st:
            print(f"  {file}: {int(st.progress() * 100)}%", flush=True)
    return resp["id"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--publish", help='long-video publish time, e.g. "2026-12-20 10:00" (in --tz)')
    ap.add_argument("--tz", default="America/New_York", help="time zone of your MAIN audience (check YouTube Analytics > Audience)")
    ap.add_argument("--private-only", action="store_true", help="upload as private drafts, publish by hand")
    ap.add_argument("--no-shorts", action="store_true")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()

    man = json.loads((ROOT / f"out/{a.name}-manifest.json").read_text(encoding="utf-8"))
    title, desc, tags = parse_meta(ROOT / man["metadata"])
    when = dt.datetime.strptime(a.publish, "%Y-%m-%d %H:%M").replace(tzinfo=ZoneInfo(a.tz)) if a.publish else None
    done_f = ROOT / f"out/{a.name}-uploaded.json"
    done = json.loads(done_f.read_text()) if done_f.exists() else {}

    plan = [("long", man["video"], title, desc, tags, when)]
    if not a.no_shorts:
        offsets = [-4, -2, 2, 4, 6, 8]
        for i, s in enumerate(man.get("shorts", [])):
            st = s["title"].replace(" / ", " ").replace("/", " ").title().strip()
            st = (st[:55] + " #shorts") if "#shorts" not in st.lower() else st[:60]
            sd = f"Full documentary on the channel. {title}\n\n#shorts"
            plan.append((s["id"], s["video"], st, sd, tags[:8], when + dt.timedelta(hours=offsets[i % len(offsets)]) if when else None))

    for key, file, t, d, tg, w in plan:
        print(f"{'SKIP (done)' if key in done else 'UPLOAD'}  {key:<12} {w.isoformat() if w else 'private draft'}  {t}")
    if a.dry:
        return
    yt = youtube()
    for key, file, t, d, tg, w in plan:
        if key in done:
            continue
        if key != "long" and done.get("long"):  # link every Short to the long video
            d = d.replace("Full documentary on the channel.", f"Full documentary: https://youtu.be/{done['long']}")
        vid = upload(yt, file, t, d, tg, w, a.private_only)
        done[key] = vid
        done_f.write_text(json.dumps(done, indent=1))
        print(f"  -> https://youtu.be/{vid}")
        if key == "long":
            from googleapiclient.http import MediaFileUpload
            if man.get("thumbnail"):
                yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(str(ROOT / man["thumbnail"]))).execute()
            if man.get("captions") and (ROOT / man["captions"]).exists():
                yt.captions().insert(part="snippet", body={"snippet": {"videoId": vid, "language": "en", "name": "English", "isDraft": False}},
                                     media_body=MediaFileUpload(str(ROOT / man["captions"]))).execute()
    print("All uploads done. Check them in YouTube Studio before the publish time.")


if __name__ == "__main__":
    main()
