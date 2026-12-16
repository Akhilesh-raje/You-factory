"""Append today's episode to factory/state/published.json (topic memory, so nothing repeats)."""
import datetime as dt, json, sys
from common import FACTORY, ROOT, STATE, WISHLIST, save_state, series_advance, state

name = sys.argv[1]
mf = STATE / f"{name}.meta.json"
# Only once a video actually went OUT (on YouTube or Instagram): a run that died before rendering,
# or a test run of a channel with no accounts yet, must not burn its topic.
def _review(name):  # the reviewer's verdict + prediction, kept so results can be compared with it later
    try:
        r = json.loads((ROOT / "out" / f"{name}-review.json").read_text(encoding="utf-8"))
        return {"verdict": r.get("verdict"), "prediction": r.get("prediction", {})}
    except Exception:  # noqa: BLE001
        return {}


def _posted(p):
    try:
        d = json.loads(p.read_text())
        return bool(d.get("long") or d.get("reel") or d.get("reels"))
    except Exception:  # noqa: BLE001
        return False


if mf.exists() and (ROOT / "out" / f"{name}-manifest.json").exists() and (
        _posted(ROOT / "out" / f"{name}-uploaded.json") or _posted(ROOT / "out" / f"{name}-ig-uploaded.json")):
    meta = json.loads(mf.read_text(encoding="utf-8"))
    up = ROOT / "out" / f"{name}-uploaded.json"
    ig = ROOT / "out" / f"{name}-ig-uploaded.json"
    s = [p for p in state() if p.get("name") != name]
    if meta["topic"].get("series") and not meta["topic"]["series"].get("news"):
        series_advance(meta["topic"]["series"]["region"])
    s.append({"name": name, "date": dt.date.today().isoformat(), "topic": meta["topic"].get("topic", meta["title"]),
              "series": meta["topic"].get("series"), "lane": meta["topic"].get("lane"), "scope": meta["topic"].get("scope"), "review": _review(name),
              "title": meta["title"], "youtube": json.loads(up.read_text()) if up.exists() else {},
              "instagram": json.loads(ig.read_text()) if ig.exists() else {}})
    save_state(s)
    wl = WISHLIST  # drop the wishlist line we just used
    if wl.exists():
        used = meta["topic"].get("topic", "").strip().lower()
        # a line may carry its Wikipedia pages ("topic | Page; Page"): compare the topic part only
        keep = [l for l in wl.read_text(encoding="utf-8").splitlines() if l.partition("|")[0].strip().lower() != used]
        wl.write_text("\n".join(keep) + ("\n" if keep else ""), encoding="utf-8")
