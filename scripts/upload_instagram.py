"""
Publish every rendered Short as its own Instagram Reel, via the official Instagram API
(Content Publishing).

  python scripts/upload_instagram.py <name> --dry     # show what would be posted, post nothing
  python scripts/upload_instagram.py <name>

Reads out/<name>-manifest.json for every Short's rendered .mp4. Each Reel gets its own caption
(that Short's own hook/title line) followed by the shared hashtag set from
out/<name>-instagram.txt (hook + hashtags, written by factory/package.py), so the posts don't
look like duplicates of each other. Shorts are posted one after another with a short pause
between each (Instagram processes each container server-side anyway, so this is mild spacing,
not real time-of-day spreading). Already-posted Shorts are remembered per-id in
out/<name>-ig-uploaded.json so a re-run never double-posts any of them.

Works with either kind of token:
  - Instagram Login ("Unified login", token starts with IG...)  -> graph.instagram.com, account "me"
  - Facebook Login (Page-linked, token starts with EAA...)       -> graph.facebook.com, needs IG_USER_ID
Instagram Login has no direct file upload (Meta's resumable upload is Facebook-Login-only), so
Meta has to download the video from a public https URL: it's put on a GitHub Release of this
public repo just long enough for Meta to fetch it, then deleted.

Secrets: IG_ACCESS_TOKEN (required), IG_USER_ID (only for Facebook-Login tokens).
A long-lived Instagram token lasts 60 days; every run refreshes it (Meta extends it by 60 days
from the refresh), so a channel that posts daily never lets it expire.
"""
import argparse, json, os, pathlib, subprocess, sys, time, urllib.parse, urllib.request, urllib.error

ROOT = pathlib.Path(__file__).resolve().parent.parent
TOKEN = os.environ.get("IG_ACCESS_TOKEN", "").strip()
IG_LOGIN = TOKEN.startswith("IG")
GRAPH = "https://graph.instagram.com" if IG_LOGIN else "https://graph.facebook.com"
REPO = os.environ.get("GITHUB_REPOSITORY", "")


def api(method, path, **params):
    params = {k: v for k, v in params.items() if v is not None}
    q = urllib.parse.urlencode({**params, "access_token": TOKEN})
    url = f"{GRAPH}/{path}"
    req = urllib.request.Request(url + "?" + q) if method == "GET" else urllib.request.Request(url, data=q.encode(), method="POST")
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:800]
            if e.code >= 500 and attempt < 3:
                time.sleep(15 * (attempt + 1)); continue
            raise RuntimeError(f"Instagram API {e.code} on {path}: {detail}")
        except (urllib.error.URLError, TimeoutError) as e:
            if attempt < 3:
                time.sleep(15 * (attempt + 1)); continue
            raise RuntimeError(f"network error on {path}: {e}")


def refresh_token():
    """Extend the 60-day token. Meta refuses tokens younger than 24 h - that's fine, skip quietly."""
    if not IG_LOGIN:
        return
    try:
        r = api("GET", "refresh_access_token", grant_type="ig_refresh_token")
        days = int(r.get("expires_in", 0)) // 86400
        print(f"  token refreshed, valid ~{days} more days")
        if r.get("access_token") and r["access_token"] != TOKEN:
            # never print it: this repo is public, and so are its Actions logs
            print("::add-mask::" + r["access_token"])
            print("::warning::Instagram issued a new token string on refresh. The old one keeps working until it "
                  "expires; generate a fresh long-lived token and update the IG_ACCESS_TOKEN secret within ~50 days.")
    except Exception as e:  # noqa: BLE001
        print(f"  token refresh skipped: {str(e)[:200]}")


def gh(*args, check=True):
    return subprocess.run(["gh", *args, "-R", REPO], capture_output=True, text=True, check=check)


def host_on_github_release(name, file_path, extra=None):
    """Upload the mp4 (and optionally its cover image) as GitHub Release assets; returns
    (video URL, tag, cover URL or None)."""
    tag = f"ig-{name}"
    if gh("release", "view", tag, check=False).returncode != 0:
        gh("release", "create", tag, "--title", f"ig temp host: {name}", "--latest=false",
           "--notes", "Temporary public URL so Meta can fetch this video. Deleted automatically after posting.")
    gh("release", "upload", tag, str(file_path), *([str(extra)] if extra else []), "--clobber")
    info = json.loads(gh("release", "view", tag, "--json", "assets").stdout)
    urls = {a["name"]: a["url"] for a in info["assets"]}
    video = urls.get(pathlib.Path(file_path).name)
    if not video:
        raise RuntimeError("uploaded release asset but could not find its download URL")
    return video, tag, urls.get(pathlib.Path(extra).name) if extra else None


def final_url(url):
    """github.com/.../releases/download/... answers with a redirect to a signed CDN URL. In case
    Meta's fetcher doesn't follow redirects, this gives the URL it redirects to."""
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    try:
        urllib.request.build_opener(NoRedirect).open(urllib.request.Request(url, method="HEAD"), timeout=30)
    except urllib.error.HTTPError as e:
        if e.code in (301, 302, 303, 307, 308) and e.headers.get("Location"):
            return e.headers["Location"]
    return url


def delete_release(tag):
    gh("release", "delete", tag, "--yes", "--cleanup-tag", check=False)


def publish_reel(account, video_url, caption, cover_url=None):
    created = api("POST", f"{account}/media", media_type="REELS", video_url=video_url, caption=caption,
                  cover_url=cover_url, share_to_feed="true")
    return wait_and_publish(account, created["id"])


def wait_ready(cid, minutes=15):
    for _ in range(minutes * 6):  # Meta downloads + processes the media server-side
        st = api("GET", cid, fields="status_code,status")
        code = st.get("status_code")
        if code == "FINISHED":
            return
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram could not process the media: {st}")
        time.sleep(10)
    raise RuntimeError(f"Instagram container {cid} never finished processing")


def publish_carousel(account, image_urls, caption):
    kids = []
    for u in image_urls:
        k = api("POST", f"{account}/media", image_url=u, is_carousel_item="true")["id"]
        wait_ready(k, 5)
        kids.append(k)
    cid = api("POST", f"{account}/media", media_type="CAROUSEL", children=",".join(kids), caption=caption)["id"]
    return wait_and_publish(account, cid)


def publish_story(account, video_url=None, image_url=None):
    cid = api("POST", f"{account}/media", media_type="STORIES", video_url=video_url, image_url=image_url)["id"]
    return wait_and_publish(account, cid)


def wait_and_publish(account, cid):
    wait_ready(cid)
    for attempt in range(3):  # publish can briefly say 'media not ready' right after FINISHED
        try:
            return api("POST", f"{account}/media_publish", creation_id=cid)["id"]
        except RuntimeError as e:
            if attempt == 2:
                raise
            print(f"  publish retry: {str(e)[:150]}")
            time.sleep(20)


def caption_for(idx, short, shared_tags, episode_hook):
    """First Short gets the episode's own written hook (matches the main video); every other
    Short gets its own title as the hook instead, so the posts don't all read identically."""
    hook = episode_hook if idx == 0 else (short.get("title") or episode_hook).strip()
    return f"{hook}\n.\n.\n.\n{shared_tags}"[:2200]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()

    man = json.loads((ROOT / f"out/{a.name}-manifest.json").read_text(encoding="utf-8"))
    shorts = [s for s in man.get("shorts", []) if (ROOT / s["video"]).exists()]
    if not shorts:
        sys.exit("no rendered Short found to post")

    cap_f = ROOT / man.get("ig_caption", f"out/{a.name}-instagram.txt")
    full_caption = cap_f.read_text(encoding="utf-8") if cap_f.exists() else shorts[0].get("title", "")
    hook, _, tags = full_caption.partition("\n.\n.\n.\n")
    if not tags:  # no separator found (short fallback caption, or a hand-edited file): no tags to split out
        hook, tags = full_caption, ""

    done_f = ROOT / f"out/{a.name}-ig-uploaded.json"
    done = json.loads(done_f.read_text()) if done_f.exists() else {}
    posted = {r["short_id"] for r in done.get("reels", [])}
    todo = [(i, s) for i, s in enumerate(shorts) if s["id"] not in posted]
    if not todo:
        print(f"SKIP (already posted all {len(shorts)} Shorts)")

    if not TOKEN and not a.dry:
        sys.exit("IG_ACCESS_TOKEN is not set")
    account = "me" if IG_LOGIN else os.environ.get("IG_USER_ID", "").strip()
    if not account and not a.dry:
        sys.exit("IG_USER_ID is required for a Facebook-Login (EAA...) token")

    refresh_token()
    failures = []
    for i, s in todo:
        video_path = ROOT / s["video"]
        caption = caption_for(i, s, tags, hook)
        print(f"POST [{i + 1}/{len(shorts)}] {video_path.name} ({video_path.stat().st_size // 1_000_000} MB) "
              f"via {GRAPH}\n--- caption ---\n{caption}\n---")
        if a.dry:
            continue
        cover = ROOT / s["cover"] if s.get("cover") and (ROOT / s["cover"]).exists() else None
        url, tag, cover_url = host_on_github_release(f"{a.name}-{s['id']}", video_path, cover)
        try:
            try:
                media_id = publish_reel(account, url, caption, cover_url)
            except RuntimeError as e:
                print(f"  first attempt failed ({str(e)[:200]}); retrying with direct CDN URLs")
                media_id = publish_reel(account, final_url(url), caption, final_url(cover_url) if cover_url else None)
        except Exception as e:  # noqa: BLE001  one Short failing must not sink the rest
            print(f"  FAILED to post {s['id']}: {str(e)[:300]}")
            failures.append(s["id"])
            delete_release(tag)
            continue
        delete_release(tag)  # done: no reason to keep a public copy around
        try:
            link = api("GET", media_id, fields="permalink").get("permalink", "")
        except Exception:  # noqa: BLE001
            link = ""
        done.setdefault("reels", []).append({"short_id": s["id"], "media_id": media_id, "permalink": link})
        done["reel"], done["permalink"] = media_id, link  # back-compat: last-posted, read by the Summary step
        done_f.write_text(json.dumps(done, indent=1))
        print(f"  -> published Instagram Reel {media_id} {link}")
        if i != todo[-1][0]:
            # 6 posts in 10 minutes looked like a bot: Instagram blocked API access on 12 Dec.
            # Space posts out like a person would (default 8 min; runner time is free).
            time.sleep(int(os.environ.get("IG_GAP_SECONDS") or 480))
    if failures:
        print(f"posted {len(todo) - len(failures)}/{len(todo)} Shorts; failed: {', '.join(failures)} (will retry next run)")
    extras(a, man, shorts, account, full_caption, done, done_f)


def extras(a, man, shorts, account, caption, done, done_f):
    """A swipeable fact carousel in the feed and a Story announcing the video. Either failing is logged
    and retried on the next run; it never affects the Reels."""
    if not a.dry:
        time.sleep(int(os.environ.get("IG_GAP_SECONDS") or 480))
    cards = [ROOT / c for c in man.get("carousel", []) if (ROOT / c).exists()]
    if len(cards) >= 2 and not done.get("carousel"):
        print(f"POST carousel ({len(cards)} cards)")
        if not a.dry:
            tag = None
            try:
                urls, tag = host_files(f"{a.name}-carousel", cards)
                mid = publish_carousel(account, [urls[c.name] for c in cards[:10]], caption)
                done["carousel"] = mid
                done_f.write_text(json.dumps(done, indent=1))
                print(f"  -> published carousel {mid}")
                time.sleep(int(os.environ.get("IG_GAP_SECONDS") or 480))
            except Exception as e:  # noqa: BLE001
                print(f"  ! carousel failed: {str(e)[:300]}")
            finally:
                if tag:
                    delete_release(tag)
    if not done.get("story"):
        clip = ROOT / shorts[0]["video"] if shorts else None
        img = ROOT / man["story_image"] if man.get("story_image") and (ROOT / man["story_image"]).exists() else None
        print(f"POST story ({'video clip' if clip else 'image'})")
        if a.dry:
            return
        tag = None
        try:
            files = [f for f in (clip, img) if f]
            urls, tag = host_files(f"{a.name}-story", files)
            try:  # a Story video can be at most 60 s; if Meta refuses the clip, the image goes up instead
                if not clip:
                    raise RuntimeError("no clip")
                mid = publish_story(account, video_url=urls[clip.name])
            except Exception as e:  # noqa: BLE001
                if not img:
                    raise
                print(f"  story clip refused ({str(e)[:150]}); posting the story image")
                mid = publish_story(account, image_url=urls[img.name])
            done["story"] = mid
            done_f.write_text(json.dumps(done, indent=1))
            print(f"  -> published story {mid}")
        except Exception as e:  # noqa: BLE001
            print(f"  ! story failed: {str(e)[:300]}")
        finally:
            if tag:
                delete_release(tag)


def host_files(name, files):
    """Several files on one temporary GitHub Release; returns ({file name: URL}, tag)."""
    tag = f"ig-{name}"
    if gh("release", "view", tag, check=False).returncode != 0:
        gh("release", "create", tag, "--title", f"ig temp host: {name}", "--latest=false",
           "--notes", "Temporary public URLs so Meta can fetch these files. Deleted automatically after posting.")
    gh("release", "upload", tag, *[str(f) for f in files], "--clobber")
    info = json.loads(gh("release", "view", tag, "--json", "assets").stdout)
    return {x["name"]: x["url"] for x in info["assets"]}, tag


if __name__ == "__main__":
    main()
