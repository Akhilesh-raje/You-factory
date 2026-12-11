"""After render: write out/<name>-youtube.txt (title, description with chapters + photo credits,
tags) and fill the manifest's thumbnail / metadata / Short titles for the uploader.
  python factory/package.py <name>"""
import json, sys
from common import FACTORY, ROOT, log


def stamp(s):
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def main(name):
    out = ROOT / "out"
    meta = json.loads((FACTORY / "state" / f"{name}.meta.json").read_text(encoding="utf-8"))
    mf = out / f"{name}-manifest.json"
    man = json.loads(mf.read_text(encoding="utf-8"))
    cred_f = ROOT / "public" / "images" / name / "credits.json"
    credits = json.loads(cred_f.read_text(encoding="utf-8")) if cred_f.exists() else {}
    desc = [meta["description"].strip(), ""]
    ch = man.get("chapters") or []
    if len(ch) >= 3 and ch[0]["at"] != 0:  # YouTube chapters need 00:00 first
        ch = [{"at": 0, "title": "Intro"}] + ch
    if len(ch) >= 3:
        desc += ["Chapters"] + [f"{stamp(c['at'])} {c['title']}" for c in ch] + [""]
    if credits:
        desc += ["Photos (Wikimedia Commons)"]
        desc += [f"- {c.get('file', k).replace('File:', '')}: {c.get('artist', 'unknown')}, {c.get('license', '')}"
                 for k, c in credits.items()][:30]
        desc += [""]
    desc += ["Maps: NASA Blue Marble. Sources: Wikipedia and the works it cites. Narration voice is synthetic (Kokoro TTS).",
             "", " ".join("#" + h.lstrip("#") for h in meta.get("hashtags", []))]
    text = "\n".join(desc)[:4900]
    (out / f"{name}-youtube.txt").write_text(
        f"TITLE\n{meta['title']}\n\nDESCRIPTION\n{text}\n\nTAGS\n{', '.join(meta.get('tags', []))}\n", encoding="utf-8")
    ig_tags = " ".join("#" + h for h in meta.get("ig_hashtags", []) if h)
    ig_caption = f"{meta.get('ig_caption', meta['title']).strip()}\n.\n.\n.\n{ig_tags}"[:2200]
    (out / f"{name}-instagram.txt").write_text(ig_caption, encoding="utf-8")
    titles = {s["id"]: s["yt_title"] for s in meta.get("shorts", [])}
    for s in man.get("shorts", []):
        s["title"] = titles.get(s["id"]) or s.get("title") or meta["title"]
    if (out / f"{name}-thumbnail.jpg").exists():
        man["thumbnail"] = f"out/{name}-thumbnail.jpg"
    man["metadata"] = f"out/{name}-youtube.txt"
    man["ig_caption"] = f"out/{name}-instagram.txt"
    mf.write_text(json.dumps(man, indent=1), encoding="utf-8")
    log(f"packaged {name}: {meta['title']!r}, {len(man.get('shorts', []))} shorts")


if __name__ == "__main__":
    main(sys.argv[1])
