"""
A ready-to-paste "share kit" for every new video, delivered as a GitHub issue (GitHub e-mails it
to you). You post these by hand: automated self-promotion breaks Reddit/Quora rules and gets
accounts banned. Everything is written to be genuinely useful on its own, with the video as the
source, which is what those communities accept.

  python scripts/share_kit.py <name>     # one episode
  python scripts/share_kit.py            # every published episode that has no kit yet (engage.yml)
"""
import json, pathlib, subprocess, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "factory"))
from common import CFG, CHANNEL, FACTORY, STATE, llm_json, log  # noqa: E402


def main(name):
    up_f = ROOT / "out" / f"{name}-uploaded.json"
    if not up_f.exists():
        log("share kit: video not on YouTube yet, skipped"); return
    up = json.loads(up_f.read_text())
    if not up.get("long"):
        return
    meta = json.loads((STATE / f"{name}.meta.json").read_text(encoding="utf-8"))
    yt_txt = ROOT / "out" / f"{name}-youtube.txt"
    desc = yt_txt.read_text(encoding="utf-8")[:2500] if yt_txt.exists() else ""
    url = f"https://youtu.be/{up['long']}"
    shorts = [f"https://youtu.be/{v}" for k, v in up.items() if k not in ("long", "publish_at")]
    r = llm_json(f"""A history channel just published a video. Write a share kit its owner will post BY HAND.
Video: "{meta['title']}"  {url}
Facts in the video (use ONLY these, never invent): {json.dumps(meta.get('carousel', []), ensure_ascii=False)}
Description: {desc}

Rules: be genuinely useful and interesting on its own; no clickbait, no "check out my channel", no hype words;
lead with the most surprising fact; the video is offered once, at the end, as the source.
Return JSON:
{{"reddit":[{{"subreddit":"r/... (real, active, on-topic, allows relevant content)","title":"...","comment":"2-4 sentence
 context comment to post under it, ending with the video link"}}, ... 3 of these, different subreddits],
 "quora":[{{"question":"a real question people ask on Quora that this video answers","answer":"120-180 word helpful answer,
 ending with: I made a short video about this: {url}"}}, ... 2 of these],
 "x_post":"one post under 270 characters with the link",
 "facebook_group":"3-5 sentence post for a history Facebook group, ending with the link"}}""", temperature=0.6)
    r = r if isinstance(r, dict) else {}
    lines = [f"New video: **{meta['title']}**", url, "", "Shorts: " + " · ".join(shorts) if shorts else "", "",
             "Post these **by hand**, at most one or two places a day, and read each community's self-promotion",
             "rules first. Edit freely - your own words always do better.", "", "## Reddit"]
    for x in r.get("reddit", []):
        if isinstance(x, dict):
            lines += [f"**{x.get('subreddit', '')}** - title:", f"> {x.get('title', '')}", "", "Comment to add:", f"> {x.get('comment', '')}", ""]
    lines.append("## Quora")
    for x in r.get("quora", []):
        if isinstance(x, dict):
            lines += [f"**Question:** {x.get('question', '')}", "", x.get("answer", ""), ""]
    lines += ["## X / Twitter", r.get("x_post", ""), "", "## Facebook history group", r.get("facebook_group", ""), "",
              "## Also, once (YouTube Studio)", "Studio > Content > each Short > Edit > **Related video** > pick the full video above."]
    body = "\n".join(lines)
    res = subprocess.run(["gh", "issue", "create", "--title", f"Share kit{'' if CHANNEL == 'main' else ' [' + CFG['channel'] + ']'}: {meta['title']}", "--body", body],
                         capture_output=True, text=True)
    log(f"share kit: {res.stdout.strip() or res.stderr.strip()[:200]}")
    return res.returncode == 0


def pending():
    sf = STATE / "share_kits.json"
    sent = json.loads(sf.read_text()) if sf.exists() else []
    for up in sorted((ROOT / "out").glob("*-uploaded.json"))[-6:]:
        name = up.name.replace("-uploaded.json", "")
        if name in sent or not (STATE / f"{name}.meta.json").exists():
            continue
        try:
            if main(name):
                sent.append(name)
        except Exception as e:  # noqa: BLE001
            log(f"share kit for {name} failed: {str(e)[:200]}")
    sf.write_text(json.dumps(sent[-200:], indent=1))


if __name__ == "__main__":
    main(sys.argv[1]) if len(sys.argv) > 1 else pending()
