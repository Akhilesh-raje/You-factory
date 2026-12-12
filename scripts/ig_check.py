"""Diagnose an Instagram connection without printing secrets: token type, which account the token
can see on each Meta host, and whether IG_USER_ID points at that account.
  python scripts/ig_check.py        (uses IG_ACCESS_TOKEN / IG_USER_ID from the environment)"""
import json, os, urllib.parse, urllib.request, urllib.error

tok = os.environ.get("IG_ACCESS_TOKEN", "").strip()
uid = os.environ.get("IG_USER_ID", "").strip()
print(f"token: {'missing' if not tok else tok[:3] + '... (' + str(len(tok)) + ' chars)'}; IG_USER_ID: {'set (' + str(len(uid)) + ' digits)' if uid else 'not set'}")


def get(host, path, **p):
    q = urllib.parse.urlencode({**p, "access_token": tok})
    try:
        with urllib.request.urlopen(f"{host}/{path}?{q}", timeout=30) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        return {"error": json.loads(e.read() or b"{}").get("error", {}).get("message", str(e))[:160]}


if tok:
    for host in ("https://graph.instagram.com", "https://graph.facebook.com"):
        r = get(host, "me", fields="id,username,name")
        print(f"{host.split('//')[1]:22} me -> username={r.get('username')} name={r.get('name')} id_matches_IG_USER_ID={r.get('id') == uid if uid else 'n/a'} {('ERROR: ' + r['error']) if 'error' in r else ''}")
    if uid:
        for host in ("https://graph.instagram.com", "https://graph.facebook.com"):
            r = get(host, uid, fields="id,username")
            print(f"{host.split('//')[1]:22} IG_USER_ID -> username={r.get('username')} {('ERROR: ' + r['error']) if 'error' in r else ''}")
    r = get("https://graph.facebook.com", "me/accounts", fields="name,instagram_business_account{username}")
    for pg in r.get("data", []):
        iba = pg.get("instagram_business_account") or {}
        print(f"facebook page '{pg.get('name')}' -> instagram {iba.get('username')} (id {'= IG_USER_ID' if iba.get('id') == uid else 'differs'})")
