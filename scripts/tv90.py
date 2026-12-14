"""
"90s TV series" short for the money & business channel: AI stills with a cinematic push/pan, warm film grade, grain,
a deep voice-over (Kokoro, free), generated music, and big captions with gold highlights.
  .venv-tts/bin/python scripts/tv90.py samples/money_amazon.json out_dir
Writes out_dir/short.mp4 (1080x1920) + a few preview jpgs. Needs ffmpeg, kokoro, numpy, soundfile.
"""
import json, math, os, re, subprocess, sys, shutil, tempfile
import numpy as np
import soundfile as sf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from img_gen import ImageGen

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = json.load(open(sys.argv[1], encoding="utf-8")); OUT = sys.argv[2]
os.makedirs(OUT, exist_ok=True)
W, H, FPS = 1080, 1920, 24
FADE = 0.30
sh = lambda *a, **k: subprocess.run(*a, check=True, **k)

# ---------------------------------------------------------------- voice
_dp = None
try:
    import espeakng_loader
    _dp = espeakng_loader.get_data_path()
    if len(_dp) > 120:
        _short = os.path.join(tempfile.gettempdir(), "espeak-ng-data-mhv")
        if not os.path.isdir(_short):
            shutil.copytree(_dp, _short)
        espeakng_loader.get_data_path = lambda: _short
except Exception:  # noqa: BLE001
    pass
from kokoro import KPipeline
voice, speed = spec.get("voice", "bm_george"), spec.get("speed", 0.95)
pipe = KPipeline(lang_code="b" if voice.startswith("b") else "a")
SR = 24000
GAP, LEAD = 0.38, 0.5
voice_parts, sent_t = [np.zeros(int(LEAD * SR), np.float32)], []
t_cur = LEAD
for s in spec["sentences"]:
    chunks = [np.asarray(a.numpy() if hasattr(a, "numpy") else a, np.float32) for _, _, a in pipe(s, voice=voice, speed=speed)]
    a = np.concatenate(chunks)
    sent_t.append((t_cur, t_cur + len(a) / SR))
    voice_parts += [a, np.zeros(int(GAP * SR), np.float32)]
    t_cur += len(a) / SR + GAP
TOTAL = t_cur + 1.6          # a breath of music after the last word
sf.write(f"{OUT}/voice_raw.wav", np.concatenate(voice_parts), SR)
print("voice", [f"{a:.1f}-{b:.1f}" for a, b in sent_t], "total", round(TOTAL, 1), flush=True)

# ---------------------------------------------------------------- music (generated, no copyright)
sh([sys.executable, f"{ROOT}/scripts/music.py", f"{OUT}/music.wav", str(int(TOTAL + 2)), str(spec.get("seed", 11))])

# ---------------------------------------------------------------- pictures
gen = ImageGen()
style = spec.get("style", "")
shots = []   # (beat, path, length)
for bi, b in enumerate(spec["beats"]):
    t0 = 0.0 if bi == 0 else sent_t[b["s"][0]][0] - GAP / 2
    t1 = TOTAL if bi == len(spec["beats"]) - 1 else sent_t[b["s"][-1]][1] + GAP / 2
    n = len(b["shots"]); L = (t1 - t0) / n
    for j, p in enumerate(b["shots"]):
        path = f"{OUT}/img_{bi}_{j}.jpg"
        if os.path.exists(path) and os.path.getsize(path) > 20000:
            used = "cached"
        else:
            try:
                used = gen.make(f"{p}. {style}", path, seed=100 + bi * 7 + j)
            except Exception as e:  # noqa: BLE001
                prev = shots[-1][0] if shots else None
                if not prev:
                    raise
                shutil.copy(prev, path); used = "REUSED previous picture (all generators busy)"
                gen.log.append(f"REUSED for beat {bi} shot {j}: {str(e)[:160]}")
        print("image", bi, j, used, flush=True)
        shots.append((path, L))
open(f"{OUT}/imggen.log", "w").write("\n".join(gen.log))

# ---------------------------------------------------------------- motion clips (push / pull / pan)
MOVES = ["push", "pan_r", "pull", "pan_l"]
clips = []
for i, (path, L) in enumerate(shots):
    dur = L + (FADE if i < len(shots) - 1 else 0)
    F = max(2, round(dur * FPS)); mv = MOVES[i % 4]
    if mv == "push":   z, x, y = f"1.0+0.16*on/{F}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    elif mv == "pull": z, x, y = f"1.16-0.16*on/{F}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    elif mv == "pan_r": z, x, y = "1.14", f"(iw-iw/zoom)*(on/{F})", "ih/2-(ih/zoom/2)"
    else:              z, x, y = "1.14", f"(iw-iw/zoom)*(1-on/{F})", "ih/2-(ih/zoom/2)"
    c = f"{OUT}/clip_{i:02d}.mp4"
    sh(["ffmpeg", "-v", "error", "-y", "-i", path, "-vf",
        f"scale=-2:2880:flags=lanczos,crop=1620:2880,zoompan=z='{z}':x='{x}':y='{y}':d={F}:s={W}x{H}:fps={FPS},format=yuv420p",
        "-frames:v", str(F), "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", c])
    clips.append((c, L))

# ---------------------------------------------------------------- captions (ASS)
KEYS = {re.sub(r"[^a-z0-9]", "", k.lower()) for k in spec.get("keys", [])}
def esc(w): return w.replace("{", "(").replace("}", ")")
def ts(t):
    h, r = divmod(max(0, t), 3600); m, s = divmod(r, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"
ass = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 2", "",
       "[V4+ Styles]", "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding",
       "Style: Default,Anton,104,&H00FFFFFF,&H00FFFFFF,&H00000000,&H90000000,0,0,0,0,100,100,1.5,0,1,4,5,2,90,210,600,1", "",
       "[Events]", "Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text"]
over = spec.get("caption_override", {})
for si, s in enumerate(spec["sentences"]):
    a, b = sent_t[si]
    text = over.get(str(si), s)
    words = text.split()
    # chunks of up to 3 words (or ~16 letters), cut at punctuation
    chunks, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) >= 3 or sum(len(x) for x in cur) > 15 or re.search(r"[.?!,:]$", w):
            chunks.append(cur); cur = []
    if cur:
        chunks.append(cur)
    wts = [sum(len(w) + 2 for w in c) for c in chunks]; tot = sum(wts); tt = a
    for c, wt in zip(chunks, wts):
        d = (b - a) * wt / tot
        parts = []
        for w in c:
            core = re.sub(r"[^a-z0-9]", "", w.lower())
            if core in KEYS:
                parts.append("{\\fnLiberation Serif\\b1\\i1\\fs112\\c&H37AFD4&}" + esc(w) + "{\\r}")
            else:
                parts.append(esc(w.upper()))
        ass.append(f"Dialogue: 0,{ts(tt)},{ts(tt + d)},Default,,0,0,0,,{{\\fscx88\\fscy88\\t(0,130,\\fscx100\\fscy100)\\fad(50,40)}}" + " ".join(parts))
        tt += d
open(f"{OUT}/cap.ass", "w", encoding="utf-8").write("\n".join(ass))

# ---------------------------------------------------------------- stitch with crossfades, grade, grain, captions
inputs, fc, acc, cum = [], [], "[0:v]", 0.0
for c, L in clips:
    inputs += ["-i", c]
for i in range(1, len(clips)):
    cum += clips[i - 1][1]
    fc.append(f"{acc}[{i}:v]xfade=transition=fade:duration={FADE}:offset={cum:.3f}[x{i}]")
    acc = f"[x{i}]"
grade = ("eq=contrast=1.07:saturation=1.12:gamma_r=1.03:gamma_b=0.96,"
         "colorbalance=rs=.05:gs=.0:bs=-.06:rm=.04:gm=.0:bm=-.05:rh=.03:bh=-.03,"
         "curves=m='0/0.02 0.5/0.5 1/0.97',"
         "noise=alls=13:allf=t+u,vignette=PI/5.5")
glow = f"{acc}split[a][b];[b]gblur=sigma=22,eq=brightness=-0.03[bl];[a][bl]blend=all_mode=screen:all_opacity=0.16[g]"
fc.append(glow)
fc.append(f"[g]{grade},subtitles={OUT}/cap.ass:fontsdir={ROOT}/src/fonts,format=yuv420p[v]")
# audio: voice (warm + compressed) over music ducked by the voice
sh(["ffmpeg", "-v", "error", "-y", "-i", f"{OUT}/voice_raw.wav", "-af",
    "highpass=f=70,equalizer=f=150:t=q:w=1:g=2.5,acompressor=threshold=-20dB:ratio=3:attack=8:release=140,aresample=48000", f"{OUT}/voice.wav"])
sh(["ffmpeg", "-v", "error", "-y"] + inputs + ["-i", f"{OUT}/voice.wav", "-i", f"{OUT}/music.wav",
    "-filter_complex", ";".join(fc) + f";[{len(clips)}:a]asplit[v1][v2];[{len(clips) + 1}:a]volume=0.55[m];[m][v1]sidechaincompress=threshold=0.02:ratio=9:attack=15:release=450[md];[md][v2]amix=inputs=2:duration=first:normalize=0,afade=t=out:st={TOTAL - 1.6:.2f}:d=1.6,loudnorm=I=-14:TP=-1.5:LRA=11[a]",
    "-map", "[v]", "-map", "[a]", "-t", f"{TOTAL:.2f}", "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-maxrate", "9M", "-bufsize", "18M",
    "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", f"{OUT}/short.mp4"])
for k, sec in enumerate([1.5, 6, 11, 17, 24, 31, 37]):
    if sec < TOTAL - 0.5:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(sec), "-i", f"{OUT}/short.mp4", "-frames:v", "1", "-q:v", "3", f"{OUT}/prev_{k}.jpg"])
print("done", TOTAL)
