"""Thumbnail with ffmpeg only: the chosen photo, darkened on the left, 2-4 huge words in Anton.
  python factory/thumbnail.py <name>   -> out/<name>-thumbnail.jpg (1280x720, < 2 MB)"""
import json, re, subprocess, sys
from common import FACTORY, ROOT, log


def main(name):
    meta = json.loads((FACTORY / "state" / f"{name}.meta.json").read_text(encoding="utf-8"))
    photo = ROOT / "public" / "images" / name / f"{meta['thumbnail_photo']}.jpg"
    words = re.sub(r"[^A-Z0-9 ?!$%-]", "", meta["thumbnail_text"].upper()).split()[:4] or ["HISTORY"]
    lines = [" ".join(words[:2]), " ".join(words[2:])] if len(words) > 2 else [" ".join(words)]
    font = (ROOT / "src" / "fonts" / "Anton-Regular.ttf").as_posix().replace(":", "\\:")
    size = 150 if max(len(l) for l in lines) <= 10 else 118
    draw = []
    for i, line in enumerate(l for l in lines if l):
        y = 150 + i * (size + 30)
        color = "white" if i == 0 else "0xffd23f"
        draw.append(f"drawtext=fontfile='{font}':expansion=none:text='{line}':fontsize={size}:fontcolor={color}:x=60:y={y}:"
                    f"box=1:boxcolor=black@0.85:boxborderw=22")
    vf = ("scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,eq=contrast=1.12:saturation=1.25,"
          "drawbox=x=0:y=0:w=760:h=720:color=black@0.35:t=fill," + ",".join(draw))
    out = ROOT / "out" / f"{name}-thumbnail.jpg"
    out.parent.mkdir(exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(photo), "-vf", vf, "-frames:v", "1", "-q:v", "3", str(out)], check=True)
    log(f"thumbnail -> {out.name} ({out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main(sys.argv[1])
