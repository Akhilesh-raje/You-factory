"""
Publish one Short as an Instagram Reel, via the official Instagram API (Content Publishing).

  python scripts/upload_instagram.py <name> --dry     # show what would be posted, post nothing
  python scripts/upload_instagram.py <name>

Reads out/<name>-manifest.json for the first Short's rendered .mp4 and out/<name>-instagram.txt
for the caption (hook + hashtags, written by factory/package.py). An already-posted episode is
remembered in out/<name>-ig-uploaded.json so a re-run never double-posts.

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


def host_on_github_release(name, file_path):
    """Upload the mp4 as a GitHub Release asset; returns (stable github.com URL, tag)."""
    tag = f"ig-{name}"
    if gh("release", "view", tag, check=False).returncode != 0:
        gh("release", "create", tag, "--title", f"ig temp host: {name}", "--latest=false",
           "--notes", "Temporary public URL so Meta can fetch this video. Deleted automatically after posting.")
    gh("release", "upload", tag, str(file_path), "--clobber")
    info = json.loads(gh("release", "view", tag, "--json", "assets").stdout)
    for a in info["assets"]:
        if a["name"] == pathlib.Path(file_path).name:
            return a["url"], tag
    raise RuntimeError("uploaded release asset but could not find its download URL")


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


def publish_reel(account, video_url, caption):
    created = api("POST", f"{account}/media", media_type="REELS", video_url=video_url, caption=caption)
    cid = created["id"]
    for _ in range(90):  # up to 15 min: Meta downloads + transcodes the video server-side
        st = api("GET", cid, fields="status_code,status")
        code = st.get("status_code")
        if code == "FINISHED":
            break
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram could not process the video: {st}")
        time.sleep(10)
    else:
        raise RuntimeError("Instagram container never finished processing (15 min)")
    for attempt in range(3):  # publish can briefly say 'media not ready' right after FINISHED
        try:
            return api("POST", f"{account}/media_publish", creation_id=cid)["id"]
        except RuntimeError as e:
            if attempt == 2:
                raise
            print(f"  publish retry: {str(e)[:150]}")
            time.sleep(20)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()

    man = json.loads((ROOT / f"out/{a.name}-manifest.json").read_text(encoding="utf-8"))
    shorts = [s for s in man.get("shorts", []) if (ROOT / s["video"]).exists()]
    if not shorts:
        sys.exit("no rendered Short found to post")
    video_path = ROOT / shorts[0]["video"]
    cap_f = ROOT / man.get("ig_caption", f"out/{a.name}-instagram.txt")
    caption = cap_f.read_text(encoding="utf-8") if cap_f.exists() else shorts[0].get("title", "")

    done_f = ROOT / f"out/{a.name}-ig-uploaded.json"
    done = json.loads(done_f.read_text()) if done_f.exists() else {}
    if done.get("reel"):
        print(f"SKIP (already posted): media {done['reel']}")
        return
    print(f"POST  {video_path.name} ({video_path.stat().st_size // 1_000_000} MB) via {GRAPH}\n--- caption ---\n{caption}\n---")
    if a.dry:
        return
    if not TOKEN:
        sys.exit("IG_ACCESS_TOKEN is not set")
    account = "me" if IG_LOGIN else os.environ.get("IG_USER_ID", "").strip()
    if not account:
        sys.exit("IG_USER_ID is required for a Facebook-Login (EAA...) token")

    refresh_token()
    url, tag = host_on_github_release(a.name, video_path)
    try:
        try:
            media_id = publish_reel(account, url, caption)
        except RuntimeError as e:
            print(f"  first attempt failed ({str(e)[:200]}); retrying with the direct CDN URL")
            media_id = publish_reel(account, final_url(url), caption)
    finally:
        delete_release(tag)  # done or failed: no reason to keep a public copy around
    try:
        link = api("GET", media_id, fields="permalink").get("permalink", "")
    except Exception:  # noqa: BLE001
        link = ""
    done.update(reel=media_id, permalink=link)
    done_f.write_text(json.dumps(done, indent=1))
    print(f"  -> published Instagram Reel {media_id} {link}")


if __name__ == "__main__":
    main()
