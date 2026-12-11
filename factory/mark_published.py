"""Append today's episode to factory/state/published.json (topic memory, so nothing repeats)."""
import datetime as dt, json, sys
from common import FACTORY, ROOT, save_state, state

name = sys.argv[1]
mf = FACTORY / "state" / f"{name}.meta.json"
if mf.exists():
    meta = json.loads(mf.read_text(encoding="utf-8"))
    up = ROOT / "out" / f"{name}-uploaded.json"
    s = [p for p in state() if p.get("name") != name]
    s.append({"name": name, "date": dt.date.today().isoformat(), "topic": meta["topic"].get("topic", meta["title"]),
              "title": meta["title"], "youtube": json.loads(up.read_text()) if up.exists() else {}})
    save_state(s)
    wl = FACTORY / "wishlist.txt"  # drop the wishlist line we just used
    if wl.exists():
        used = meta["topic"].get("topic", "").strip().lower()
        keep = [l for l in wl.read_text(encoding="utf-8").splitlines() if l.strip().lower() != used]
        wl.write_text("\n".join(keep) + ("\n" if keep else ""), encoding="utf-8")
