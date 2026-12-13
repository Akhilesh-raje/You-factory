"""Sing-along lyric captions (ASS subtitles) from song_timing.json: big rounded letters, thick colourful outline."""
import json, sys
T = json.load(open(sys.argv[1])); out = sys.argv[2]
cols = ["&H003C3CE8&", "&H0012A0F3&", "&H0060AE27&", "&H00DE862E&", "&H00AD448E&"]  # BGR
def ts(x):
    h, r = divmod(max(0, x), 3600); m, s = divmod(r, 60); return f"{int(h)}:{int(m):02d}:{s:05.2f}"
lines = ["[Script Info]", "ScriptType: v4.00+", "PlayResX: 1280", "PlayResY: 720", "",
         "[V4+ Styles]",
         "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
         "Style: Kid,Comic Relief,58,&H00FFFFFF,&H00FFFFFF,&H003C3CE8,&H64000000,1,0,0,0,100,100,1,0,1,6,3,2,60,60,40,1", "",
         "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
for i, l in enumerate(T["lines"]):
    c = cols[i % len(cols)]
    lines.append(f"Dialogue: 0,{ts(l['start'] - 0.15)},{ts(l['end'])},Kid,,0,0,0,,{{\\3c{c}\\fad(120,120)\\t(0,180,\\fscx112\\fscy112)\\t(180,320,\\fscx100\\fscy100)}}{l['text']}")
open(out, "w", encoding="utf-8").write("\n".join(lines) + "\n")
print(len(T["lines"]), "lyric lines")
