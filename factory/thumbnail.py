"""Thumbnail with ffmpeg only: the chosen photo, darkened on the left, 2-4 huge words in Anton.
  python factory/thumbnail.py <name>   -> out/<name>-thumbnail.jpg (1280x720, < 2 MB)"""
import json, re, subprocess, sys
from common import FACTORY, ROOT, STATE, headline, log, text_overlay


def main(name):
    meta = json.loads((STATE / f"{name}.meta.json").read_text(encoding="utf-8"))
    photo = ROOT / "public" / "images" / name / f"{meta['thumbnail_photo']}.jpg"
    words = headline(meta["thumbnail_text"]).split()[:4] or [headline(meta["title"]).split()[0]]
    lines = [" ".join(words[:2]), " ".join(words[2:])] if len(words) > 2 else [" ".join(words)]
    size = 150 if max(len(l) for l in lines) <= 10 else 118
    png = ROOT / "out" / f"{name}-thumbnail-text.png"
    png.parent.mkdir(exist_ok=True)
    text_overlay(png, (1280, 720), [(line, size, (255, 255, 255) if i == 0 else (255, 210, 63), 60, 150 + i * (size + 60))
                                    for i, line in enumerate(l for l in lines if l)])
    vf = ("[0:v]scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,eq=contrast=1.12:saturation=1.25,"
          "drawbox=x=0:y=0:w=760:h=720:color=black@0.35:t=fill[bg];[bg][1:v]overlay=0:0")
    out = ROOT / "out" / f"{name}-thumbnail.jpg"
    out.parent.mkdir(exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(photo), "-i", str(png), "-filter_complex", vf, "-frames:v", "1", "-q:v", "3", str(out)], check=True)
    png.unlink(missing_ok=True)
    log(f"thumbnail -> {out.name} ({out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main(sys.argv[1])
