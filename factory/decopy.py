"""
Rewrite the sentences that copy the research word-for-word, before anything is voiced.
  python factory/decopy.py <episode name>
The reviewer holds a video when the narration contains long verbatim runs from the research (a real
originality/monetisation risk). Instead of leaving the video private, this rewrites ONLY those sentences
in the channel's own voice - same facts, same length - and the reviewer then checks again.
"""
import json, re, sys
from common import ROOT, CFG, llm_json, log
from review import copied_runs

name = sys.argv[1]
ep_f = ROOT / "episode" / f"{name}.json"
ep = json.loads(ep_f.read_text(encoding="utf-8"))
research = (ROOT / "out" / f"{name}-research.txt").read_text(encoding="utf-8")
SPLIT = re.compile(r"(?<=[.!?।])\s+")
targets = []
for si, s in enumerate(ep["scenes"]):
    for k, sent in enumerate(SPLIT.split(s.get("narration", ""))):
        if copied_runs(sent, research, 12) or copied_runs(sent, research, 9):
            targets.append({"scene": si, "idx": k, "text": sent})
log(f"decopy: {len(targets)} sentence(s) copy the research")
if not targets:
    sys.exit(0)
for start in range(0, len(targets), 25):
    batch = targets[start:start + 25]
    r = llm_json(
        f"These narration sentences for the {CFG.get('channel', 'channel')} video copy their source too closely. Rewrite EACH one "
        f"completely in your own words: same facts and numbers, same language ({CFG.get('language', 'en')}), similar length, "
        "spoken and natural, a different sentence structure and different word choices from the original - no run of more than 6 "
        "words may match the original. Keep any question or hook energy.\n"
        + "\n".join(f"{i}. {t['text']}" for i, t in enumerate(batch)) +
        '\nJSON: {"rewrites": ["...", "..."]} in the same order.', temperature=0.8)
    for t, new in zip(batch, (r or {}).get("rewrites", [])):
        if new and new.strip():
            t["new"] = new.strip()
for si in {t["scene"] for t in targets}:
    sents = SPLIT.split(ep["scenes"][si]["narration"])
    for t in targets:
        if t["scene"] == si and t.get("new") and t["idx"] < len(sents):
            sents[t["idx"]] = t["new"]
    ep["scenes"][si]["narration"] = " ".join(sents)
ep_f.write_text(json.dumps(ep, ensure_ascii=False, indent=1), encoding="utf-8")
narr = " ".join(s.get("narration", "") for s in ep["scenes"])
log(f"decopy: rewrote {sum(1 for t in targets if t.get('new'))}; copied 12-word runs now: {len(copied_runs(narr, research))}")
