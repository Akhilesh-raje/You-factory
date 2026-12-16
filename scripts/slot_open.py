"""Exit 0 if it's posting time for a channel right now, else 1. Used by the heartbeat.
A channel sets its audience time zone and posting windows in channels/<name>/config.json:
  "audience_tz": "Asia/Kolkata", "slots": [[12, 15], [19, 22]]     (local hours, start inclusive)
Default (and the main channel): America/New_York, 11-14 and 19-22.
  python scripts/slot_open.py <channel>        python scripts/slot_open.py <channel> --tz   (print the tz)"""
import datetime as dt, json, pathlib, sys
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parent.parent
ch = sys.argv[1] if len(sys.argv) > 1 else "main"
cfg = {}
try:   # the main channel's own times live in channels/_main.json (the heartbeat only checks out channels/ and scripts/)
    cfg = json.loads(((ROOT / "channels" / "_main.json") if ch == "main" else (ROOT / "channels" / ch / "config.json")).read_text(encoding="utf-8"))
except Exception:  # noqa: BLE001
    pass
tz = cfg.get("audience_tz", "America/New_York")
if "--tz" in sys.argv:
    print(tz); sys.exit(0)
h = dt.datetime.now(ZoneInfo(tz)).hour
sys.exit(0 if any(a <= h < b for a, b in cfg.get("slots", [[11, 14], [19, 22]])) else 1)
