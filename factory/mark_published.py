"""Append today's episode to factory/state/published.json (topic memory, so nothing repeats)."""
import datetime as dt, json, sys
from common import FACTORY, ROOT, save_state, state

name = sys.argv[1]
mf = FACTORY / "state" / f"{name}.meta.json"
# Only once a video was actually rendered (manifest exists): a run that died at render must not
# burn its topic - the next run should be free to make it.
if mf.exists() and (ROOT / "out" / f"{name}-manifest.json").exists():
    meta = json.loads(mf.read_text(encoding="utf-8"))
    up = ROOT / "out" / f"{name}-uploaded.json"
    ig = ROOT / "out" / f"{name}-ig-uploaded.json"
    s = [p for p in state() if p.get("name") != name]
    s.append({"name": name, "date": dt.date.today().isoformat(), "topic": meta["topic"].get("topic", meta["title"]),
              "title": meta["title"], "youtube": json.loads(up.read_text()) if up.exists() else {},
              "instagram": json.loads(ig.read_text()) if ig.exists() else {}})
    save_state(s)
    wl = FACTORY / "wishlist.txt"  # drop the wishlist line we just used
    if wl.exists():
        used = meta["topic"].get("topic", "").strip().lower()
        keep = [l for l in wl.read_text(encoding="utf-8").splitlines() if l.strip().lower() != used]
        wl.write_text("\n".join(keep) + ("\n" if keep else ""), encoding="utf-8")
