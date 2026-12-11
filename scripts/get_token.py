"""One-time login (run once on any computer with a browser):
  pip install google-api-python-client google-auth-oauthlib
  put your OAuth "Desktop app" client file at secrets/client_secret.json, then:
  python scripts/get_token.py
Opens Google sign-in (pick the channel's account) and writes secrets/token.json.
Paste that file's whole contents into the GitHub secret YT_TOKEN_JSON. Covers YouTube + Drive."""
from upload_youtube import creds, SECRETS
creds()
print("Saved", SECRETS / "token.json", "-> copy its contents into the GitHub secret YT_TOKEN_JSON")
