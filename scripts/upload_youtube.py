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
def _lang():  # the channel's language ("hi" for a Hindi channel), from its config.json
    ch = os.environ.get("CHANNEL") or "main"
    try:
        if ch != "main":
            return json.loads((ROOT / "channels" / ch / "config.json").read_text(encoding="utf-8")).get("language", "en")
    except Exception:  # noqa: BLE001
        pass
    return "en"


LANG = _lang()
YT_SCOPES = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.force-ssl",
             "https://www.googleapis.com/auth/yt-analytics.readonly"]  # analytics: read-only, for the learning loop
DRIVE_SCOPES = ["https://www.googleapis.com/auth/drive.file"]  # only folders/files this app creates
SECRETS = ROOT / "secrets"


def _creds(scopes, token_name, env_var):
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from google_auth_oauthlib.flow import InstalledAppFlow
    tok = SECRETS / token_name
    creds = None
    if os.environ.get(env_var):  # CI: token passed as a secret
        # the token's OWN scopes, not `scopes`: refreshing an older token while asking for a scope it
        # was never granted (e.g. analytics, added later) makes Google refuse with invalid_scope
        creds = Credentials.from_authorized_user_info(json.loads(os.environ[env_var]))
    elif tok.exists():
        creds = Credentials.from_authorized_user_file(str(tok))
    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
        except Exception as e:  # noqa: BLE001
            raise SystemExit(f"{env_var}: Google refused to refresh this token ({e}). It was revoked or expired - "
                             "if the Google Cloud app is still in 'Testing', tokens die after 7 days: publish the app "
                             "('In production'), run scripts/get_token.py again and update the secret.")
    if (not creds or not creds.valid) and os.environ.get("CI"):
        raise SystemExit(f"{env_var} is missing or invalid; run scripts/get_token.py on your PC and paste the file into the secret.")
    if not creds or not creds.valid:
        flow = InstalledAppFlow.from_client_secrets_file(str(SECRETS / "client_secret.json"), scopes)
        creds = flow.run_local_server(port=0)
        SECRETS.mkdir(exist_ok=True)
        tok.write_text(creds.to_json())
    return creds


def creds():  # YouTube scopes - kept as the default for existing callers
    ch = os.environ.get("CHANNEL") or "main"  # each channel has its own sign-in (its own YouTube channel)
    return _creds(YT_SCOPES, "token.json" if ch == "main" else f"token_{ch}.json", "YT_TOKEN_JSON")


def drive_creds():
    return _creds(DRIVE_SCOPES, "token_drive.json", "DRIVE_TOKEN_JSON")


def has_scope(scope):
    c = creds()
    return bool(c.scopes) and any(scope in x for x in c.scopes)


def youtube():
    from googleapiclient.discovery import build
    return build("youtube", "v3", credentials=creds(), cache_discovery=False)


def clean(s):
    """YouTube rejects a title/description/tag containing < or > (400 invalidTitle/invalidDescription)."""
    return re.sub(r"[<>]", "", s or "")


def fit_bytes(s, n):
    b = s.encode("utf-8")[:n]
    return b.decode("utf-8", "ignore")


def fit_tags(tags):
    """The 500-char tag limit counts a tag with a space as if it were quoted (+2) plus the commas."""
    out = []
    for t in (clean(t).replace('"', "").strip() for t in tags):
        if not t or len(t) > 100 or t.lower() in (x.lower() for x in out):
            continue
        if sum(len(x) + (2 if " " in x else 0) for x in out + [t]) + len(out) > 480:
            break
        out.append(t)
    return out


def parse_meta(path):
    """Split <name>-youtube.txt into TITLE / DESCRIPTION / TAGS."""
    txt = pathlib.Path(path).read_text(encoding="utf-8")
    blocks = dict(re.findall(r"^(TITLE|DESCRIPTION|TAGS)\s*\n(.*?)(?=^\s*(?:TITLE|DESCRIPTION|TAGS)\s*$|\Z)", txt, re.S | re.M))
    title = clean(blocks.get("TITLE", "")).strip()[:100]
    tags = fit_tags(blocks.get("TAGS", "").split(","))
    return title, fit_bytes(clean(blocks.get("DESCRIPTION", "")).strip(), 4990), tags


def plan_times(n_shorts, tz):
    """Publish the long video ~20 min from now, the Shorts after it, spaced 2 h apart.
    The workflow runs at the audience's peak hours, so 'now' IS the right time; a fixed
    clock time (the old way) made the two daily runs collide on the same slot, and
    'publish time minus 4 h' for a Short could land in the past (API rejects that)."""
    # Continuous mode makes a video every ~45 min, around the clock. Publishing each one the
    # moment it's done would dump several at 3 a.m. New York and split views between videos
    # released minutes apart, so long videos go into a queue: at least GAP_H apart, and never
    # inside the audience's night (moved to QUIET_END the next morning).
    GAP_H, QUIET_START, QUIET_END = 2, 23, 7
    zone = ZoneInfo(tz)
    now = dt.datetime.now(zone)
    long_at = now + dt.timedelta(minutes=20)
    ch = os.environ.get("CHANNEL") or "main"
    last_f = ROOT / "factory" / "state" / ("" if ch == "main" else ch) / "last_publish.json"
    try:
        last = dt.datetime.fromisoformat(json.loads(last_f.read_text())["long"]).astimezone(zone)
        long_at = max(long_at, last + dt.timedelta(hours=GAP_H))
    except Exception:  # noqa: BLE001  first run / unreadable file: no queue yet
        pass
    if long_at.hour >= QUIET_START or long_at.hour < QUIET_END:
        day = long_at.date() + dt.timedelta(days=1 if long_at.hour >= QUIET_START else 0)
        long_at = dt.datetime.combine(day, dt.time(QUIET_END, 0), zone)
    shorts = []
    for i in range(n_shorts):
        t = long_at + dt.timedelta(hours=1 + 2 * i)
        if t.hour >= QUIET_START or t.hour < QUIET_END:  # same night rule for Shorts
            t = dt.datetime.combine(t.date() + dt.timedelta(days=1 if t.hour >= QUIET_START else 0),
                                    dt.time(QUIET_END, 0), zone) + dt.timedelta(minutes=40 * (i + 1))
        shorts.append(t)
    return long_at, shorts


def remember_publish(when):
    """Move the publish queue on only after a video really uploaded: failed attempts used to push it
    2 h later each time, until new videos were scheduled days ahead."""
    ch = os.environ.get("CHANNEL") or "main"
    f = ROOT / "factory" / "state" / ("" if ch == "main" else ch) / "last_publish.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"long": when.isoformat()}))


def upload(yt, file, title, desc, tags, when, private_only, made_for_kids=False):
    from googleapiclient.http import MediaFileUpload
    status = {"selfDeclaredMadeForKids": made_for_kids, "containsSyntheticMedia": True}  # AI narration: disclosing does not limit reach or monetization
    if private_only or when is None:
        status["privacyStatus"] = "private"
    else:
        status.update(privacyStatus="private", publishAt=when.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    body = {"snippet": {"title": clean(title)[:100], "description": desc, "tags": tags, "categoryId": "27",
                        "defaultLanguage": LANG, "defaultAudioLanguage": LANG},
            "status": status}
    req = yt.videos().insert(part="snippet,status", body=body, notifySubscribers=True,
                             media_body=MediaFileUpload(str(ROOT / file), chunksize=16 * 1024 * 1024, resumable=True))
    resp = None
    while resp is None:
        st, resp = req.next_chunk(num_retries=5)  # transient 5xx/network blips mid-upload: retried, not fatal
        if st:
            print(f"  {file}: {int(st.progress() * 100)}%", flush=True)
    return resp["id"]


def extras(yt, vid, man):
    """Thumbnail + captions. Neither may sink the run: custom thumbnails need a phone-verified
    channel (403 until then), and captions are a nice-to-have."""
    from googleapiclient.http import MediaFileUpload
    if man.get("thumbnail") and (ROOT / man["thumbnail"]).exists():
        try:
            yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(str(ROOT / man["thumbnail"]))).execute()
            print("  thumbnail set")
        except Exception as e:  # noqa: BLE001
            print(f"  ! thumbnail not set ({str(e)[:200]}). If it says permissions: verify the channel's phone number "
                  "at youtube.com/verify, then custom thumbnails work.")
    if man.get("captions") and (ROOT / man["captions"]).exists():
        try:
            yt.captions().insert(part="snippet", body={"snippet": {"videoId": vid, "language": "en", "name": "English", "isDraft": False}},
                                 media_body=MediaFileUpload(str(ROOT / man["captions"]))).execute()
            print("  captions added")
        except Exception as e:  # noqa: BLE001
            print(f"  ! captions not added: {str(e)[:200]}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--publish", default="now", help='"now" (default: long video in ~20 min, Shorts every 2 h after) or "YYYY-MM-DD HH:MM" in --tz')
    ap.add_argument("--tz", default="America/New_York", help="time zone of your MAIN audience (check YouTube Analytics > Audience)")
    ap.add_argument("--private-only", action="store_true", help="upload as private drafts, publish by hand")
    ap.add_argument("--no-shorts", action="store_true")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()

    man = json.loads((ROOT / f"out/{a.name}-manifest.json").read_text(encoding="utf-8"))
    title, desc, tags = parse_meta(ROOT / man["metadata"])
    shorts = [] if a.no_shorts else man.get("shorts", [])
    # YouTube caps how many videos a (new) channel may upload per 24 h - it refused the 3rd Short of
    # the 2nd video on 12 Dec ("uploadLimitExceeded" at ~10/day). 2 videos x (1 + 3 Shorts) = 8 fits;
    # every Short still goes to Instagram. Raise YT_SHORTS_PER_VIDEO once the channel's limit grows.
    shorts = shorts[: int(os.environ.get("YT_SHORTS_PER_VIDEO") or 3)]
    if a.publish == "now":
        when, short_times = plan_times(len(shorts), a.tz)
    else:
        when = dt.datetime.strptime(a.publish, "%Y-%m-%d %H:%M").replace(tzinfo=ZoneInfo(a.tz))
        short_times = [when + dt.timedelta(hours=1 + 2 * i) for i in range(len(shorts))]
    done_f = ROOT / f"out/{a.name}-uploaded.json"
    done = json.loads(done_f.read_text()) if done_f.exists() else {}

    covers = {s["id"]: s.get("cover") for s in shorts}
    plan = [("long", man["video"], title, desc, tags, when)]
    for s, w in zip(shorts, short_times):
        st = re.sub(r"\s+", " ", s["title"].replace(" / ", " ").replace("/", " ")).strip()  # NOT .title(): it turned "Didn't" into "Didn'T"
        st = (st[:90] + " #shorts") if "#shorts" not in st.lower() else st[:100]
        sd = f"Full documentary on the channel. {title}\n\n#shorts #history #geography"
        plan.append((s["id"], s["video"], st, sd, tags[:8], w))

    for key, file, t, d, tg, w in plan:
        print(f"{'SKIP (done)' if key in done else 'UPLOAD'}  {key:<12} {'private draft' if a.private_only else w.isoformat()}  {t}")
    if a.dry:
        return
    yt = youtube()
    failures = []
    for key, file, t, d, tg, w in plan:
        if key in done:
            continue
        if not (ROOT / file).exists():
            failures.append(f"{key}: {file} missing"); continue
        if key != "long" and done.get("long"):  # link every Short to the long video
            d = d.replace("Full documentary on the channel.", f"Full documentary: https://youtu.be/{done['long']}")
        try:
            vid = upload(yt, file, t, d, tg, w, a.private_only)
        except Exception as e:  # noqa: BLE001  one failed Short must not stop the others
            failures.append(f"{key}: {str(e)[:300]}"); print(f"  ! {key} failed: {str(e)[:300]}"); continue
        done[key] = vid
        if key == "long" and not a.private_only:
            done["publish_at"] = w.isoformat()
            remember_publish(w)
        done_f.write_text(json.dumps(done, indent=1))
        print(f"  -> https://youtu.be/{vid}")
        if key == "long":
            extras(yt, vid, man)
        elif covers.get(key) and (ROOT / covers[key]).exists():
            from googleapiclient.http import MediaFileUpload
            try:  # same phone-verification rule as the long video's thumbnail
                yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(str(ROOT / covers[key]))).execute()
                print("  short thumbnail set")
            except Exception as e:  # noqa: BLE001
                print(f"  ! short thumbnail not set ({str(e)[:120]})")
    print("Uploads done." if not failures else "Some uploads failed:\n  " + "\n  ".join(failures))
    if "long" not in done:
        print("The main video did not upload.", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
