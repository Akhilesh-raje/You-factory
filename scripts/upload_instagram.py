"""
Publish one Short as an Instagram Reel, via the official Instagram Graph API (Content Publishing).

  python scripts/upload_instagram.py <name> --dry     # show what would be posted, post nothing
  python scripts/upload_instagram.py <name>

Reads out/<name>-manifest.json for the first Short's rendered .mp4 and out/<name>-instagram.txt
for the caption (hook + hashtags, written by factory/package.py). Already-posted names are
remembered in out/<name>-ig-uploaded.json so a re-run never double-posts.

The Graph API needs the *video itself* reachable at a public https URL (it fetches it, it does
not accept a file upload) - this script hosts it as a GitHub Release asset on this same repo
(public repo = free, no size limit that matters here) purely as a temporary handoff file: Meta
downloads it once during container creation, after which the release asset can be deleted.

One-time setup (free, ~15 minutes) - see README/the chat guide for the full walkthrough:
  1. Convert your Instagram account to a Professional (Business or Creator) account, in the app.
  2. Create a Facebook Page (any name) and link it to that Instagram account (Instagram app:
     Settings -> Account Center -> Accounts -> link; or do it from the Facebook Page's settings).
  3. developers.facebook.com -> Create App -> type "Other" -> "Business" -> add the
     "Instagram Graph API" product.
  4. Graph API Explorer (developers.facebook.com/tools/explorer): pick your app, generate a
     User Access Token with instagram_basic, instagram_content_publish, pages_show_list,
     pages_read_engagement -> "Generate Access Token" -> approve.
  5. Exchange it for a long-lived token (60 days, auto-refreshable):
     GET https://graph.facebook.com/v21.0/oauth/access_token?grant_type=fb_exchange_token
         &client_id=<APP_ID>&client_secret=<APP_SECRET>&fb_exchange_token=<SHORT_TOKEN>
  6. Find your Instagram Business Account ID:
     GET https://graph.facebook.com/v21.0/me/accounts?access_token=<LONG_TOKEN>   (lists your Pages -> page id)
     GET https://graph.facebook.com/v21.0/<PAGE_ID>?fields=instagram_business_account&access_token=<LONG_TOKEN>
  7. Add two GitHub secrets: IG_ACCESS_TOKEN (the long-lived token) and IG_USER_ID (the id from step 6).
"""
import argparse, json, os, pathlib, subprocess, sys, time, urllib.parse, urllib.request, urllib.error

ROOT = pathlib.Path(__file__).resolve().parent.parent
GRAPH = "https://graph.facebook.com/v21.0"


def api(method, path, **params):
    token = os.environ["IG_ACCESS_TOKEN"]
    url = f"{GRAPH}/{path}"
    params = {k: v for k, v in params.items() if v is not None}
    if method == "GET":
        url += "?" + urllib.parse.urlencode({**params, "access_token": token})
        req = urllib.request.Request(url)
    else:
        body = urllib.parse.urlencode({**params, "access_token": token}).encode()
        req = urllib.request.Request(url, data=body, method="POST")
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:500]
            if e.code in (500, 502, 503) and attempt < 3:
                time.sleep(10 * (attempt + 1)); continue
            raise RuntimeError(f"Instagram API {e.code} on {path}: {detail}")


def host_on_github_release(name, file_path):
    """Upload the rendered mp4 as a GitHub Release asset and return its public download URL.
    Reuses a release tagged ig-<name> if this is a re-run (so retries don't pile up assets)."""
    tag = f"ig-{name}"
    exists = subprocess.run(["gh", "release", "view", tag], capture_output=True, text=True)
    if exists.returncode != 0:
        subprocess.run(["gh", "release", "create", tag, "--title", f"ig temp host: {name}",
                         "--notes", "Temporary public URL so Meta can fetch this video. Safe to delete after the Reel is published.",
                         "-R", os.environ.get("GITHUB_REPOSITORY", "")], check=True)
    subprocess.run(["gh", "release", "upload", tag, str(file_path), "--clobber",
                    "-R", os.environ.get("GITHUB_REPOSITORY", "")], check=True)
    info = json.loads(subprocess.run(["gh", "release", "view", tag, "--json", "assets",
                                       "-R", os.environ.get("GITHUB_REPOSITORY", "")],
                                      capture_output=True, text=True, check=True).stdout)
    for a in info["assets"]:
        if a["name"] == pathlib.Path(file_path).name:
            return a["url"], tag
    raise RuntimeError("uploaded release asset but could not find its download URL")


def delete_release(tag):
    subprocess.run(["gh", "release", "delete", tag, "--yes", "--cleanup-tag",
                    "-R", os.environ.get("GITHUB_REPOSITORY", "")], check=False)


def publish_reel(ig_user_id, video_url, caption):
    created = api("POST", f"{ig_user_id}/media", media_type="REELS", video_url=video_url, caption=caption, share_to_feed=True)
    creation_id = created["id"]
    for _ in range(60):  # up to ~10 min: Meta downloads + transcodes the video server-side
        status = api("GET", creation_id, fields="status_code,status")
        code = status.get("status_code")
        if code == "FINISHED":
            break
        if code == "ERROR":
            raise RuntimeError(f"Instagram container failed: {status}")
        time.sleep(10)
    else:
        raise RuntimeError("Instagram container never finished processing (timed out after 10 min)")
    pub = api("POST", f"{ig_user_id}/media_publish", creation_id=creation_id)
    return pub["id"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()

    man = json.loads((ROOT / f"out/{a.name}-manifest.json").read_text(encoding="utf-8"))
    shorts = man.get("shorts", [])
    if not shorts:
        sys.exit("no Shorts in this manifest to post")
    video_path = ROOT / shorts[0]["video"]
    caption_path = ROOT / man.get("ig_caption", f"out/{a.name}-instagram.txt")
    caption = caption_path.read_text(encoding="utf-8") if caption_path.exists() else man.get("metadata", "")

    done_f = ROOT / f"out/{a.name}-ig-uploaded.json"
    done = json.loads(done_f.read_text()) if done_f.exists() else {}
    if done.get("reel"):
        print(f"SKIP (already posted): https://instagram.com/reel/{done['reel']}")
        return
    print(f"POST  {video_path.name}\n--- caption ---\n{caption}\n---")
    if a.dry:
        return

    ig_user_id = os.environ["IG_USER_ID"]
    url, tag = host_on_github_release(a.name, video_path)
    try:
        media_id = publish_reel(ig_user_id, url, caption)
    finally:
        delete_release(tag)  # done or failed, no reason to keep a multi-hundred-MB asset around
    done["reel"] = media_id
    done_f.write_text(json.dumps(done, indent=1))
    print(f"  -> published Instagram Reel, media id {media_id}")


if __name__ == "__main__":
    main()
