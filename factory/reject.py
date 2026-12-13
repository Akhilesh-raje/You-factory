"""
A video the reviewer rejects is never published (not even as private). Its topic is dropped for good and the
workflow makes the NEXT topic instead.
  python factory/reject.py <episode name>      prints how many topics this channel has rejected today
"""
import json, sys, time
from common import STATE, add_skipped, log

name = sys.argv[1]
topic = json.loads((STATE / "today_topic.json").read_text(encoding="utf-8"))["topic"]
try:
    rev = json.loads((__import__("pathlib").Path(__file__).resolve().parent.parent / "out" / f"{name}-review.json").read_text(encoding="utf-8"))
except Exception:  # noqa: BLE001
    rev = {}
reasons = rev.get("problems") or rev.get("issues") or rev.get("reasons") or [str(rev)[:300]]
add_skipped(topic, "rejected by the reviewer: " + "; ".join(map(str, reasons))[:160])
f = STATE / "rejections.json"
rows = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
rows.append({"episode": name, "topic": topic, "reasons": [str(x)[:200] for x in reasons][:6], "date": time.strftime("%Y-%m-%d")})
f.write_text(json.dumps(rows[-200:], ensure_ascii=False, indent=1), encoding="utf-8")
today = sum(1 for r in rows if r["date"] == time.strftime("%Y-%m-%d"))
log(f"rejected topic {topic!r}; {today} rejected today")
print(today)
