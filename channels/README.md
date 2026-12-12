# More channels on the same engine

Every channel uses the same code, so every fix and upgrade reaches all of them. Each channel has:
- `channels/<name>/config.json` - overrides the main settings (`factory/config.json`): name, handles,
  niche, example ideas, host and voice. Anything not listed is inherited.
- `channels/<name>/brain.md` - its rules: what to make, what never to make, the host (on top of the
  main brain `factory/brain.md`, which applies to every channel). The topic judge and the writer follow it.
- `channels/<name>/wishlist.txt` - its own forced topics.
- its own memory in `factory/state/<name>/` (topics, replies, playlists, lessons) - nothing is shared.
- its own accounts, as GitHub secrets with the name appended (UPPERCASE):
  `YT_TOKEN_JSON_<NAME>`, `IG_ACCESS_TOKEN_<NAME>` (+ `IG_USER_ID_<NAME>` for Facebook-Login tokens).
  A channel never falls back to the main channel's accounts.

## Add a channel
1. Copy `channels/_template` to `channels/<name>` (lowercase letters/digits, e.g. `mythos`) and edit it.
2. Create its YouTube channel (a Brand channel under the same Google account is fine) and run
   `python scripts/get_token.py --channel <name>` - pick the NEW channel in the Google window - then add
   the file's contents as secret `YT_TOKEN_JSON_<NAME>`.
3. Optional: its Instagram account token as `IG_ACCESS_TOKEN_<NAME>`.
4. Set `"enabled": true`. The heartbeat picks it up within 10 minutes: 2 videos/day in the same US
   slots, replies every 3 hours.

Shared limits: all channels share the free Gemini quota (add OPENROUTER_API_KEY as backup) and the
Google Cloud project's YouTube API quota; each YouTube channel has its own daily upload limit.
