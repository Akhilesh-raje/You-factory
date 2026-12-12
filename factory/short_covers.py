"""Cover images (thumbnails) for every Short: 1080x1920, a strong frame from the Short itself,
darkened, with its two title lines in huge type. Used as the Instagram Reel cover and set as the
YouTube Short's thumbnail.
  python factory/short_covers.py <name>   -> out/<short-id>-cover.jpg for each Short in the manifest"""
import json, re, subprocess, sys
from common import ROOT, log


def dur(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def clean(s):
    return re.sub(r"[^A-Z0-9 ?!$%,.&-]", "", (s or "").upper()).strip()


def main(name):
    mf = ROOT / "out" / f"{name}-manifest.json"
    man = json.loads(mf.read_text(encoding="utf-8"))
    font = (ROOT / "src" / "fonts" / "Anton-Regular.ttf").as_posix().replace(":", "\\:")
    made = 0
    for s in man.get("shorts", []):
        video = ROOT / s["video"]
        if not video.exists():
            continue
        src = ROOT / "episode" / "vshorts" / f"{s['id']}.json"
        lines = json.loads(src.read_text(encoding="utf-8")).get("shortTitle", []) if src.exists() else []
        lines = [clean(l) for l in lines if clean(l)] or [clean(s.get("title", ""))[:22]]
        # a frame ~35% in: past the opening title card, into the first real visual
        at = max(dur(video) * 0.35, 0.5)
        draw = []
        size0 = 150 if max(len(l) for l in lines) <= 12 else 118
        y0 = 1180
        for i, line in enumerate(lines[:2]):
            color = "white" if i == 0 else "0xffd23f"
            draw.append(f"drawtext=fontfile='{font}':expansion=none:text='{line}':fontsize={size0}:fontcolor={color}:"
                        f"x=(w-text_w)/2:y={y0 + i * (size0 + 40)}:box=1:boxcolor=black@0.85:boxborderw=26")
        vf = ("scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,eq=contrast=1.12:saturation=1.25,"
              "drawbox=x=0:y=1050:w=1080:h=870:color=black@0.35:t=fill," + ",".join(draw))
        out = ROOT / "out" / f"{s['id']}-cover.jpg"
        r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{at:.2f}", "-i", str(video), "-vf", vf,
                            "-frames:v", "1", "-q:v", "3", str(out)], capture_output=True, text=True)
        if r.returncode != 0 or not out.exists():
            log(f"  ! cover for {s['id']} failed: {r.stderr[:200]}")
            continue
        s["cover"] = f"out/{out.name}"
        made += 1
    mf.write_text(json.dumps(man, indent=1), encoding="utf-8")
    log(f"short covers: {made}/{len(man.get('shorts', []))}")


if __name__ == "__main__":
    main(sys.argv[1])
