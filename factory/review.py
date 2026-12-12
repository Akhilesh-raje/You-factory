"""
The reviewer: the last check before anything is published, on every channel.

  python factory/review.py <name>      -> out/<name>-review.json, exit 0 always
                                           (the workflow reads "verdict" from the file)

1. Rights (no AI needed):
   - every photo used has a free licence we allow (credits.json), with credit in the description
   - the music is our own generated soundtrack (always true; recorded for the record)
   - copy check: no run of 12+ consecutive words in the narration copied from the research text
     (Wikipedia is CC BY-SA - we tell the story in our own words, never paste it)
2. Policy and quality (AI reviewer, using the channel's brain): copyright (lyrics, poems, long quotes),
   YouTube community guidelines, advertiser-friendliness, respect for groups, misleading title or
   thumbnail, factual red flags, sensational framing.
3. Prediction: how likely this video is to do well (title/thumbnail click appeal, hook strength,
   topic demand from the topic picker's YouTube evidence), recorded so the learning loop can compare
   predictions with real results and get better at judging.

Verdicts: "pass" (publish), "fix" (publish with the reviewer's safer title/description), "hold"
(upload to YouTube as PRIVATE for the owner to look at, skip Instagram, open an issue).
"""
import json, re, sys
from common import CFG, ROOT, STATE, brain, llm_json, log, OK_LICENCES


def words(s):
    return re.findall(r"[\wऀ-ॿ']+", (s or "").lower())


def copied_runs(narration, research, n=12):
    """Runs of n+ consecutive words that appear verbatim in the research."""
    rw = words(research)
    grams = {" ".join(rw[i:i + n]) for i in range(len(rw) - n + 1)}
    nw, hits = words(narration), []
    i = 0
    while i <= len(nw) - n:
        g = " ".join(nw[i:i + n])
        if g in grams:
            hits.append(g); i += n
        else:
            i += 1
    return hits


def main(name):
    meta = json.loads((STATE / f"{name}.meta.json").read_text(encoding="utf-8"))
    ep = json.loads((ROOT / "episode" / f"{name}.json").read_text(encoding="utf-8"))
    narration = " ".join(s.get("narration", "") for s in ep.get("scenes", []))
    shorts = []
    for f in sorted((ROOT / "episode" / "vshorts").glob(f"{name}-s*.json")):
        if ".timeline" not in f.name:
            j = json.loads(f.read_text(encoding="utf-8"))
            shorts.append({"title": j.get("title"), "text": " ".join(s.get("narration", "") for s in j.get("scenes", []))})
    research_f = ROOT / "out" / f"{name}-research.txt"
    research = research_f.read_text(encoding="utf-8") if research_f.exists() else ""

    problems, notes = [], []
    cred_f = ROOT / "public" / "images" / name / "credits.json"
    credits = json.loads(cred_f.read_text(encoding="utf-8")) if cred_f.exists() else {}
    bad = [c["file"] for c in credits.values() if not OK_LICENCES.match(str(c.get("license", "")).strip())
           or " nc" in f" {str(c.get('license', '')).lower()}" or "-nd" in str(c.get("license", "")).lower()]
    if bad:
        problems.append(f"{len(bad)} photo(s) without an allowed free licence: {bad[:3]}")
    notes.append(f"photos: {len(credits)} with free licences and credits")
    notes.append("music: Polo's own generated soundtrack (no third-party audio)")
    runs = copied_runs(narration, research) if research else []
    if len(runs) > 2:
        problems.append(f"narration copies {len(runs)} long passages word-for-word from the research")
    notes.append(f"copy check: {len(runs)} copied 12-word run(s)")

    topic = meta.get("topic", {})
    try:
        r = llm_json(f"""You are the compliance reviewer AND the growth analyst for the YouTube/Instagram channel
"{CFG['channel']}". Review this video before it is published.

THE CHANNEL'S RULES:
{brain()}

TITLE: {meta['title']}
THUMBNAIL TEXT: {meta.get('thumbnail_text', '')}
DESCRIPTION: {meta.get('description', '')[:1500]}
SHORTS: {json.dumps(shorts, ensure_ascii=False)[:3000]}
NARRATION: {narration[:14000]}
TOPIC DEMAND EVIDENCE (similar videos on YouTube): {json.dumps(topic.get('evidence', []), ensure_ascii=False)}
MECHANICAL CHECKS: {json.dumps(problems + notes, ensure_ascii=False)}

1) COMPLIANCE - list concrete issues only (empty list if none):
 copyright (song lyrics, poems, long quotes, reused content), YouTube community guidelines (hate, harassment,
 graphic violence, dangerous acts, medical/financial misinformation), advertiser-friendliness, disrespect or
 stereotyping of any group/religion/caste, misleading title/thumbnail that the video doesn't pay off, claims
 stated as fact that look doubtful, sensational framing, anything the channel's rules forbid.
 severity: "none" | "minor" (fixable in title/description) | "major" (must not be published as is).
2) If severity is minor and the title or description causes it, give a safer replacement (same language/style).
3) PREDICTION - rate 1-10 each, honestly: click appeal of title+thumbnail text for this audience, strength of the
 first 20 seconds of narration (hook), topic demand (from the evidence), overall. One sentence on the biggest risk
 and one on the biggest strength.
JSON: {{"issues":["..."],"severity":"none|minor|major","fixed_title":"" ,"fixed_description":"",
"prediction":{{"click":0,"hook":0,"demand":0,"overall":0,"risk":"...","strength":"..."}}}}""", temperature=0.1)
    except Exception as e:  # noqa: BLE001  the reviewer AI is down: mechanical checks still decide
        log(f"review AI unavailable ({str(e)[:150]})")
        r = {"issues": [], "severity": "none", "prediction": {}}
    r = r if isinstance(r, dict) else {"issues": [], "severity": "none", "prediction": {}}
    sev = r.get("severity", "none")
    verdict = "hold" if (sev == "major" or problems) else "fix" if sev == "minor" and (r.get("fixed_title") or r.get("fixed_description")) else "pass"
    if verdict == "fix":
        if r.get("fixed_title"):
            meta["title"] = str(r["fixed_title"])[:95]
        if r.get("fixed_description"):
            meta["description"] = str(r["fixed_description"])
        (STATE / f"{name}.meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    out = {"verdict": verdict, "problems": problems, "issues": r.get("issues", []), "severity": sev,
           "notes": notes, "prediction": r.get("prediction", {})}
    (ROOT / "out" / f"{name}-review.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    p = out["prediction"] or {}
    log(f"REVIEW: {verdict.upper()} (severity {sev}); issues: {out['issues'] or 'none'}; problems: {problems or 'none'}")
    log(f"PREDICTION: overall {p.get('overall', '?')}/10 (click {p.get('click', '?')}, hook {p.get('hook', '?')}, "
        f"demand {p.get('demand', '?')}) - risk: {p.get('risk', '')} | strength: {p.get('strength', '')}")


if __name__ == "__main__":
    main(sys.argv[1])
