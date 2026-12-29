"""Exit 1 when a channel has accounts configured and NONE of them can publish right now (Google
sign-in revoked AND Instagram refused), so the factory doesn't spend AI quota on videos it can't post.
Network trouble and anything unclear count as "can publish".
  python scripts/can_publish.py     (uses YT_TOKEN_JSON / IG_ACCESS_TOKEN / IG_USER_ID)"""
import json, os, sys, urllib.parse, urllib.request, urllib.error


def youtube_ok(raw):
    try:
        t = json.loads(raw)
        body = urllib.parse.urlencode({"grant_type": "refresh_token", "refresh_token": t["refresh_token"],
                                       "client_id": t["client_id"], "client_secret": t["client_secret"]}).encode()
        urllib.request.urlopen(t.get("token_uri") or "https://oauth2.googleapis.com/token", body, timeout=30)
    except urllib.error.HTTPError as e:
        return b"invalid_grant" not in e.read()
    except Exception:  # noqa: BLE001
        pass
    return True


def instagram_ok(token, uid):
    login = token.startswith("IG")
    host = "https://graph.instagram.com" if login else "https://graph.facebook.com"
    q = urllib.parse.urlencode({"fields": "id", "access_token": token})
    try:
        urllib.request.urlopen(f"{host}/{'me' if login or not uid else uid}?{q}", timeout=30)
    except urllib.error.HTTPError as e:
        body = e.read()
        return not (b"API access blocked" in body or b"OAuthException" in body and b'"code":190' in body)
    except Exception:  # noqa: BLE001
        pass
    return True


def main():
    yt = os.environ.get("YT_TOKEN_JSON", "").strip()
    ig = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    results = {}
    if yt:
        results["YouTube"] = youtube_ok(yt)
    if ig:
        results["Instagram"] = instagram_ok(ig, os.environ.get("IG_USER_ID", "").strip())
    for name, ok in results.items():
        print(f"{name}: {'ok' if ok else 'BLOCKED - the owner has to renew this sign-in'}")
    sys.exit(1 if results and not any(results.values()) else 0)


if __name__ == "__main__":
    main()
