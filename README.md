# Polo: autonomous world-history & geography video factory

Runs on GitHub Actions (free for public repos). No PC needed. Host: **Maya** (female AI voice).
YouTube: Polo · Instagram: **@polo.geo**

**Each video:** topic finder (YouTube demand + current-news angles + lessons from past results) →
Wikipedia/Commons research → script narrated by Maya (hook first, open loops, real reactions) →
fact-check + quality gate → Kokoro voice with human pacing → Polo's own generated soundtrack,
ducked under the voice → Remotion render: long video with captions + 4 Shorts →
thumbnail + Short covers →
- **YouTube:** long video + 4 Shorts, spaced through US peak hours, never during the US night
- **Instagram:** 4 Reels (with covers), a 6-card fact carousel and a Story
- **Google Drive:** archive, one folder per video

**Around the clock:**
| Workflow | When | What |
|---|---|---|
| `daily-factory` | 11:15 + 19:15 New York | makes and posts a video; the gate job caps it at `MAX_VIDEOS_PER_DAY` (default 2) |
| `engage` | every 3 h | warm, specific replies to real commenters (YouTube + Instagram, 20/day each), a "full story" link comment on every Short, daily lessons from analytics |
| `doctor` | when a run fails | AI diagnosis: retries, opens a fix PR, or files an issue for you |

## Controls (repo Settings → Secrets and variables → Actions)
- **Secrets:** `GEMINI_API_KEY` (required), `OPENROUTER_API_KEY` (backup AI), `YT_TOKEN_JSON` +
  `DRIVE_TOKEN_JSON` (from `python scripts/get_token.py`: two sign-ins, same Google account),
  `IG_ACCESS_TOKEN` (`IG_USER_ID` only for Facebook-Login tokens).
- **Variables:** `MAX_VIDEOS_PER_DAY` (2), `CONTINUOUS` (`true` = start the next video right away,
  still capped), `PAUSED`, `ENGAGE_PAUSED`, `MAX_REPLIES_PER_DAY`, `AUTO_MERGE_FIXES` (let the doctor
  merge its own fixes), `AUDIENCE_TZ`, `PRIVATE_ONLY`.
- **Force topics:** one per line in `factory/wishlist.txt`.
- **Host, voice, channel settings:** `factory/config.json` (`host`, `ig_handle`, `niche`, ...).

## One-time setup still worth doing
- Publish the Google Cloud OAuth app (Testing tokens expire after 7 days), enable
  "YouTube Analytics API", re-run `get_token.py`, update both token secrets.
- Verify the YouTube channel's phone number (youtube.com/verify) so thumbnails and Short covers attach.
- Settings → Actions → General → allow GitHub Actions to create pull requests (for the doctor).

Finished files are also kept 7 days under each run's **Artifacts**.
