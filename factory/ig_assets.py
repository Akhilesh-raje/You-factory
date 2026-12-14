"""Instagram extras for each episode:
  - carousel: 1080x1350 swipeable fact cards (photo background, big type, Polo branding), the last
    card points to the full video on YouTube
  - story:    1080x1920 "new video" image, used if the Story can't be a video clip
  python factory/ig_assets.py <name>  -> out/<name>-carousel-1..N.jpg, out/<name>-story.jpg
Records them in the manifest ("carousel": [...], "story_image": ...)."""
import json, sys, textwrap
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont
from common import CFG, FACTORY, ROOT, STATE, card_text, display_font, headline, log

YELLOW, WHITE = (255, 210, 63), (255, 255, 255)
# On-image labels; a channel can translate them with "labels" in its config.json
L = {"swipe": "SWIPE  »", "want": "WANT THE WHOLE STORY?", "watch": "WATCH THE FULL VIDEO ON YOUTUBE",
     "bio": "LINK IN BIO", "new": "NEW VIDEO", "now": "NOW ON YOUTUBE · LINK IN BIO", "full": "Full story on YouTube: ",
     **CFG.get("labels", {})}


def font(size):
    return ImageFont.truetype(str(display_font()), size)


def background(photo, w, h, dark=0.45):
    try:
        im = Image.open(photo).convert("RGB")
    except Exception:  # noqa: BLE001  missing/odd photo: plain brand colour
        return Image.new("RGB", (w, h), (11, 22, 38))
    s = max(w / im.width, h / im.height)
    im = im.resize((int(im.width * s) + 1, int(im.height * s) + 1), Image.LANCZOS)
    x, y = (im.width - w) // 2, (im.height - h) // 2
    im = im.crop((x, y, x + w, y + h))
    im = ImageEnhance.Color(im).enhance(1.2)
    return Image.blend(im, Image.new("RGB", (w, h), (0, 0, 0)), dark)


def wrap(draw, text, f, room, max_chars):
    lines = []
    for line in textwrap.wrap(text, max_chars, break_long_words=False) or [""]:
        cur = ""
        for word in line.split():
            if cur and draw.textlength(f"{cur} {word}", font=f) > room:
                lines.append(cur)
                cur = word
            else:
                cur = f"{cur} {word}".strip()
        lines.append(cur)
    return lines


def block(draw, text, w, top, size, color, max_chars, bottom=1200):
    while True:
        f = font(size)
        lines = wrap(draw, text, f, w - 100, max_chars)
        step = int(size * 1.3) + 24
        fits = top + step * len(lines) <= bottom and max(draw.textlength(x, font=f) for x in lines) <= w - 80
        if fits or size <= 40:
            break
        size -= 4
    y = top
    for line in lines:
        tw = draw.textlength(line, font=f)
        pad = 18
        box = draw.textbbox(((w - tw) / 2, y), line, font=f)
        draw.rectangle([box[0] - pad, box[1] - pad, box[2] + pad, box[3] + pad], fill=(0, 0, 0, 215))
        draw.text(((w - tw) / 2, y), line, font=f, fill=color)
        y += step
    return y


def brand(draw, w, h, i=None, n=None):
    f = font(40)
    tag = f"{CFG['channel'].upper()}  ·  {CFG.get('ig_handle') or CFG.get('handle', '')}"
    draw.text(((w - draw.textlength(tag, font=f)) / 2, h - 90), tag, font=f, fill=(255, 255, 255, 200))
    if i and n:
        fd, pg = font(34), f"{i}/{n}"
        draw.text((w - 60 - draw.textlength(pg, font=fd), 50), pg, font=fd, fill=(255, 255, 255, 220))


def main(name):
    meta = json.loads((STATE / f"{name}.meta.json").read_text(encoding="utf-8"))
    mf = ROOT / "out" / f"{name}-manifest.json"
    man = json.loads(mf.read_text(encoding="utf-8"))
    imgs = sorted((ROOT / "public" / "images" / name).glob("*.jpg"))
    thumb = ROOT / "public" / "images" / name / f"{meta.get('thumbnail_photo')}.jpg"
    photos = ([thumb] if thumb.exists() else []) + [p for p in imgs if p != thumb]
    pick = lambda k: photos[k % len(photos)] if photos else None

    cards = [card_text(c) for c in meta.get("carousel") or [] if card_text(c)] or [meta["title"]]
    cards = cards[:5] + [L["full"] + CFG["channel"]]
    W, H, out = 1080, 1350, []
    for i, text in enumerate(cards, 1):
        im = background(pick(i - 1), W, H, dark=0.5 if i > 1 else 0.38).convert("RGBA")
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        if i == 1:
            block(d, headline(text), W, 380, 104, WHITE, 16, bottom=1040)
            block(d, L["swipe"], W, 1080, 56, YELLOW, 30)
        elif i == len(cards):
            block(d, L["want"], W, 420, 92, YELLOW, 18)
            block(d, L["watch"], W, 700, 64, WHITE, 24)
            block(d, L["bio"], W, 960, 60, YELLOW, 24)
        else:
            block(d, f"#{i - 1}", W, 330, 120, YELLOW, 10)
            block(d, text, W, 540, 76, WHITE, 24)
        brand(d, W, H, i, len(cards))
        p = ROOT / "out" / f"{name}-carousel-{i}.jpg"
        Image.alpha_composite(im, layer).convert("RGB").save(p, quality=90)
        out.append(f"out/{p.name}")
    man["carousel"] = out

    # story image (fallback when a video Story isn't possible)
    W, H = 1080, 1920
    im = background(pick(0), W, H, 0.4).convert("RGBA")
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    block(d, L["new"], W, 380, 90, YELLOW, 20)
    block(d, headline(meta["title"]), W, 600, 92, WHITE, 18)
    block(d, L["now"], W, 1500, 52, YELLOW, 32)
    brand(d, W, H)
    sp = ROOT / "out" / f"{name}-story.jpg"
    Image.alpha_composite(im, layer).convert("RGB").save(sp, quality=90)
    man["story_image"] = f"out/{sp.name}"
    mf.write_text(json.dumps(man, indent=1), encoding="utf-8")
    log(f"instagram assets: {len(out)} carousel cards + story image")


if __name__ == "__main__":
    main(sys.argv[1])
