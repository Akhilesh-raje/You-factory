"""One-time login (run once on any computer with a browser):
  pip install google-api-python-client google-auth-oauthlib
  put your OAuth "Desktop app" client file at secrets/client_secret.json, then:
  python scripts/get_token.py                 # the main Polo channel
  python scripts/get_token.py --channel NAME  # another channel (channels/NAME/): YouTube sign-in only,
                                              #   pick THAT channel in the Google window; secret YT_TOKEN_JSON_NAME

Opens Google sign-in TWICE (same account both times) and writes two token files. This is two
separate logins, not one, because Google rejects requesting YouTube's upload scopes together
with Drive's drive.file scope in a single consent screen for an unverified app:
  "This request contains scopes that cannot be requested together"

  1st popup -> secrets/token.json        -> paste into GitHub secret YT_TOKEN_JSON
               (YouTube upload + comments + read-only Analytics. For Analytics also enable
               "YouTube Analytics API" in the Google Cloud project: APIs & Services -> Library)
  2nd popup -> secrets/token_drive.json  -> paste into GitHub secret DRIVE_TOKEN_JSON
"""
import os, sys
if "--channel" in sys.argv:
    ch = sys.argv[sys.argv.index("--channel") + 1]
    os.environ["CHANNEL"] = ch
    from upload_youtube import creds, SECRETS
    print(f"Sign in for YOUTUBE upload for channel '{ch}' - choose that channel in the Google window...")
    creds()
    print("Saved", SECRETS / f"token_{ch}.json", f"-> copy its contents into the GitHub secret YT_TOKEN_JSON_{ch.upper()}")
    sys.exit(0)

from upload_youtube import creds, drive_creds, SECRETS

print("Step 1/2: sign in for YOUTUBE upload (a browser tab will open)...")
creds()
print("Saved", SECRETS / "token.json", "-> copy its contents into the GitHub secret YT_TOKEN_JSON\n")

print("Step 2/2: sign in again for GOOGLE DRIVE archiving (same account, another browser tab)...")
drive_creds()
print("Saved", SECRETS / "token_drive.json", "-> copy its contents into the GitHub secret DRIVE_TOKEN_JSON")
