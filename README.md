# Polo: twice-daily world-history video factory

Runs twice a day on GitHub Actions (free for public repos). No PC needed.

topic finder → Wikipedia/Commons research → script in the creator's voice (`akhilesh.md`) →
fact-check + quality gate → Kokoro voice → Remotion render (long video + 3 Shorts) → thumbnail →
YouTube upload (when `YT_TOKEN_JSON` is set) → Instagram Reel (when `IG_ACCESS_TOKEN`/`IG_USER_ID`
are set) → Google Drive archive, one folder per video.

- Run now: **Actions → daily-factory → Run workflow** (optionally type a topic).
- Schedule: 03:11 IST and 15:11 IST (`.github/workflows/daily-factory.yml` → `on.schedule`), ~12h apart.
- Force upcoming topics: one per line in `factory/wishlist.txt`.
- Pause: set repo variable `PAUSED=true`.
- Settings: `factory/config.json`. Voice and persona: `akhilesh.md`.
- Secrets:
  - `GEMINI_API_KEY` (required) — aistudio.google.com, free tier.
  - `OPENROUTER_API_KEY` (backup LLM, optional).
  - `YT_TOKEN_JSON`, `DRIVE_TOKEN_JSON` — both from `python scripts/get_token.py` (one-time local
    sign-in, same Google account, **two separate logins/tokens** — Google rejects YouTube's
    upload scopes combined with Drive's `drive.file` scope in a single consent screen). First
    enables YouTube upload, second enables the Drive archive.
  - `IG_ACCESS_TOKEN`, `IG_USER_ID` — see the setup walkthrough at the top of
    `scripts/upload_instagram.py`. Enables posting the first Short as an Instagram Reel each run.
- Variables: `AUDIENCE_TZ`, `PRIVATE_ONLY` (`true` until YouTube's API audit passes), `PAUSED`.

Until `YT_TOKEN_JSON` / `IG_ACCESS_TOKEN` are set, the finished video/Reel still gets made every run —
download it from the run's **Artifacts** (kept 7 days) and post it by hand in the meantime.
