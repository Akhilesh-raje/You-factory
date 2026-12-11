# Polo: daily world-history video factory

Runs once a day on GitHub Actions (free for public repos). No PC needed.

topic finder → Wikipedia/Commons research → script in the creator's voice (`akhilesh.md`) →
fact-check + quality gate → Kokoro voice → Remotion render (long video + 3 Shorts) → thumbnail →
YouTube upload (when `YT_TOKEN_JSON` is set) → Google Drive archive, one folder per video.

- Run now: **Actions → daily-factory → Run workflow** (optionally type a topic).
- Force upcoming topics: one per line in `factory/wishlist.txt`.
- Pause: set repo variable `PAUSED=true`.
- Settings: `factory/config.json`. Voice and persona: `akhilesh.md`.
- Secrets: `GEMINI_API_KEY` (required), `OPENROUTER_API_KEY` (backup), `YT_TOKEN_JSON` (from `python scripts/get_token.py`).
