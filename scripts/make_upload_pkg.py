"""
Generates YouTube upload package (out/ep001-youtube.txt) and multi-platform social package (out/platforms-copy.md)
from episode/ep001.timeline.json, episode/vshorts/*.timeline.json, and public/images/ep001/credits.json.
"""
import json, pathlib, glob, os

ROOT = pathlib.Path(__file__).resolve().parent.parent
tl = json.loads((ROOT / "episode/ep001.timeline.json").read_text(encoding="utf-8"))
credits = json.loads((ROOT / "public/images/ep001/credits.json").read_text(encoding="utf-8"))


def fmt_ts(sec: float) -> str:
    s = int(round(sec))
    m, s = divmod(s, 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


chapters = ["0:00 The Continent History Forgot"]
t = 0.0
for sc in tl["scenes"]:
    if sc.get("type") == "title" and "CHAPTER" in sc.get("text", ""):
        label = sc["text"].replace("·", "–")
        chapters.append(f"{fmt_ts(t)} {label}")
    t += sc["duration"]

total_min = t / 60.0

credit_lines = [
    f"- {v['file']}: {v['artist']}, {v['license']}"
    for v in credits.values()
]

yt_txt = f"""TITLE
Africa Before Colonization: The Lost Kingdoms & Forgotten Empires | Documentary

DESCRIPTION
Before European colonial rule transformed the political map of Africa, powerful kingdoms and empires shaped its history across centuries.

From the ancient Kingdom of Kush and the Red Sea empire of Aksum to the wealth of Ghana (Wagadu) and Mali, the scholarship of Timbuktu, the Songhai Empire, the diplomacy of Kongo, the artistry of Benin, Great Zimbabwe, and the Asante Kingdom — explore the civilizations of precolonial Africa with maps, archival records, and historical analysis.

Chapters
{chr(10).join(chapters)}

Historical Notes & Accuracy:
- The Ghana Empire (Wagadu) was located in southeastern Mauritania and western Mali, not the modern Republic of Ghana.
- The Kingdom of Benin was located in present-day Nigeria, not the modern Republic of Benin.
- Mansa Musa's pilgrimage took place in 1324–1325; historical accounts are presented cautiously.
- Great Zimbabwe (c. 1100–1450) was built by ancestors of the Shona people.
- The Berlin Conference (1884–1885) established rules for European claims; conquest and borders developed over years.

Research & Bibliography:
- UNESCO General History of Africa (Volumes II–VII)
- The Metropolitan Museum of Art (Ancient Nubia, Benin, Asante, Central & Western Sudan)
- UNESCO World Heritage Centre (Aksum, Timbuktu, Great Zimbabwe)
- Oxford Research Encyclopedia of African History (The Empire of Mali)
- Pitt Rivers Museum (Kingdom of Benin)

Historical reconstructions and maps are illustrative.
Empires of Africa — History is written across centuries. We are here to uncover it.
Subscribe: @EmpiresOfAfrica

#AfricanHistory #AfricanEmpires #MaliEmpire #MansaMusa #AncientAfrica #HistoryDocumentary #EmpiresOfAfrica

Photo & Archival Credits (Wikimedia Commons)
{chr(10).join(credit_lines)}
Satellite imagery: NASA Blue Marble & NASA/NOAA Suomi NPP (public domain).

TAGS
africa before colonization, empires of africa, african history documentary, lost kingdoms of africa, kingdom of kush, aksumite empire, ghana empire wagadu, mali empire mansa musa, timbuktu manuscripts, songhai empire, kingdom of kongo, kingdom of benin bronzes, great zimbabwe, asante kingdom, precolonial africa history, ancient african civilizations
"""

(ROOT / "out/ep001-youtube.txt").write_text(yt_txt.strip() + "\n", encoding="utf-8")

# Multi-platform package including all 4 vertical Shorts
vs_info = []
for f in sorted(glob.glob(str(ROOT / "episode/vshorts/*.timeline.json"))):
    sid = os.path.basename(f).replace(".timeline.json", "")
    vtl = json.loads(pathlib.Path(f).read_text(encoding="utf-8"))
    dur = sum(s["duration"] for s in vtl["scenes"]) + 2.6
    vs_info.append((sid, vtl.get("title", sid), dur))

shorts_md = "\n".join(
    f"- **{sid}** (`out/vshort-{sid}-final.mp4`, ~{dur:.0f}s, 1080×1920): {title}"
    for sid, title, dur in vs_info
)

platforms_md = f"""# Empires of Africa — Episode 001 Multi-Platform Publishing Package

Master Runtime: **{t:.1f}s ({total_min:.1f} min)** | 1920×1080 @ 24 fps | Audio: −14 LUFS

## Files in `out/`
- **Main Video (1080p Master — YouTube / Facebook / LinkedIn / X Long / Rumble)**: `out/ep001-final.mp4`
- **4K NVENC Master (3840×2160 @ 24 fps — YouTube 4K VP9/AV1 quality tier)**: `out/ep001-4k-final.mp4`
- **Subtitles (SRT for all platforms)**: `out/ep001-captions.srt`
- **Thumbnail (YouTube / Facebook / X)**: `out/ep001-thumbnail.jpg` (< 2 MB) & `out/ep001-thumbnail.png`
- **YouTube Metadata**: `out/ep001-youtube.txt`
- **4 Vertical Shorts / Reels / TikToks (1080×1920)**:
{shorts_md}

---

## 1. YouTube (Long-form)
- Use `out/ep001-youtube.txt` for Title, Description, Chapters, Credits, and Tags.
- Upload `out/ep001-thumbnail.jpg` and `out/ep001-captions.srt`.
- **Publishing schedule tip**: Publish 2 Shorts before the main video (2h apart) and 2 Shorts after it (linking the main video in the Short's description/pinned comment).

## 2. YouTube Shorts (`#shorts`)
- **ep001-s1**: `Mansa Musa's 1324 Pilgrimage of Gold #shorts`
- **ep001-s2**: `The Stone City Built Without Mortar (Great Zimbabwe) #shorts`
- **ep001-s3**: `The Nubian Pharaohs Who Ruled Egypt (Kush) #shorts`
- **ep001-s4**: `The Stolen Benin Bronzes of 1897 #shorts`
- Caption: `Full 18-minute documentary on Empires of Africa (@EmpiresOfAfrica). #AfricanHistory #EmpiresOfAfrica #shorts`

## 3. Instagram Reels & Facebook Reels
- Upload `out/vshort-ep001-s1-final.mp4` .. `s4-final.mp4` (already 9:16 1080×1920 with burned-in word-by-word captions and −14 LUFS audio).
- **IG Caption**:
  `Before European colonial rule, Africa was home to empires of gold, stone, law, and scholarship. Full Episode 001 ("Africa Before Colonization") is live on YouTube @EmpiresOfAfrica.`
  `#AfricanHistory #AncientAfrica #EmpiresOfAfrica #MansaMusa #GreatZimbabwe #KingdomOfKush #BeninBronzes #HistoryReels`

## 4. TikTok
- Upload `out/vshort-ep001-s1-final.mp4` .. `s4-final.mp4` (all under 60s, hook in first 3s, burned-in yellow-highlight captions).
- Keep bottom 15% clean (already formatted inside `VShort` safe area).
- Hashtags: `#AfricanHistory #HistoryTok #AncientAfrica #EmpiresOfAfrica #MansaMusa #LearnOnTikTok`

## 5. X (Twitter) & LinkedIn
- **X (Long or Clip)**: Upload `out/ep001-s1-final.mp4` (or `out/ep001-final.mp4` if X Premium) + `out/ep001-thumbnail.jpg`.
  Post copy:
  `Africa was never without history, power, or civilization.`
  `From the Kushite Pharaohs of Nubia and Aksum's Red Sea fleet to Timbuktu's manuscripts, Great Zimbabwe, and the Benin Bronzes — here is Africa before colonization.`
  `Full documentary: [YouTube link]`
- **LinkedIn**: Upload `out/ep001-final.mp4` + `out/ep001-captions.srt` (native captions boost watch time) with a 3-bullet summary highlighting UNESCO/Met Museum historical sourcing.
"""

(ROOT / "out/platforms-copy.md").write_text(platforms_md, encoding="utf-8")
print(f"Generated out/ep001-youtube.txt and out/platforms-copy.md ({total_min:.1f} min, {len(chapters)} chapters)")
