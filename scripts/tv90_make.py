"""
Assemble the money short: depth-based camera moves (2.5D parallax), 90s film grade (fade, halation, grain), word-timed captions,
voice + score + impact hits.
  python scripts/tv90_make.py spec.json work_dir out.mp4
work_dir has: img_<k>.jpg (one per shot, in story order), voice_raw.wav, timing.json, music.<mp3|wav>
"""
import json, math, os, subprocess, sys, re, glob
import numpy as np, cv2, soundfile as sf
spec = json.load(open(sys.argv[1], encoding="utf-8")); WD = sys.argv[2]; OUTF = sys.argv[3]
T = json.load(open(f"{WD}/timing.json")); sent = T["sent"]; TOTAL = T["total"]
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LAND = spec.get("format") == "landscape"          # 16:9 long video; default is the 9:16 short
W, H, FPS = (1920, 1080, 24) if LAND else (1080, 1920, 24)
sh = lambda *a, **k: subprocess.run(*a, check=True, **k)

# ---------------------------------------------------------------- shot list with exact cut times (on the words)
shots = []   # dict(img, t0, t1)
k = 0
CRED = {c["k"]: c for c in json.load(open(f"{WD}/credits.json"))} if os.path.exists(f"{WD}/credits.json") else {}
for bi, b in enumerate(spec["beats"]):
    t0 = 0.0 if bi == 0 else sent[b["s"][0]][0] - 0.18
    t1 = TOTAL if bi == len(spec["beats"]) - 1 else sent[b["s"][-1]][1] + 0.24
    n = len(b["shots"])
    # split a beat at the middle of its sentences' words, not at an arbitrary time
    ws = [w for w in T["words"] if w["sent"] in b["s"]]
    for j in range(n):
        a = t0 if j == 0 else (ws[len(ws) * j // n]["start"] - 0.06 if ws else t0 + (t1 - t0) * j / n)
        e = t1 if j == n - 1 else (ws[len(ws) * (j + 1) // n]["start"] - 0.06 if ws else t0 + (t1 - t0) * (j + 1) / n)
        it = b["shots"][j]
        shots.append({"img": f"{WD}/img_{k}.jpg", "t0": a, "t1": e, "beat": bi, "first": j == 0,
                      "tag": it.get("tag") if isinstance(it, dict) else None, "cred": (CRED.get(k) or {}).get("line")}); k += 1

# ---------------------------------------------------------------- pictures (optionally all in one tint, like engravings on aged paper)
import torch
from PIL import Image, ImageOps
def load(p):
    im = Image.open(p).convert("RGB")
    if spec.get("tint"):
        im = ImageOps.colorize(ImageOps.autocontrast(im.convert("L"), cutoff=1), black="#2b1c10", white="#f3e7cb", mid="#a58f6c").convert("RGB")
    return im
# ---------------------------------------------------------------- depth maps
from transformers import pipeline
dp = pipeline("depth-estimation", model="depth-anything/Depth-Anything-V2-Small-hf", device=-1)
for s in shots:
    if not os.path.exists(s["img"]): raise SystemExit("missing picture " + s["img"])
    im = load(s["img"])
    d = np.array(dp(im)["depth"], np.float32)
    lo, hi = np.percentile(d, 2), np.percentile(d, 98)
    s["depth"] = np.clip((d - lo) / max(1e-6, hi - lo), 0, 1)
print("depth ok", flush=True)

# ---------------------------------------------------------------- parallax renderer
SW, SH = int(W * 1.2), int(H * 1.2)   # source is upscaled a little so the camera can move without leaving the picture
Xo, Yo = np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32))
MOVES = ["push", "pan_r", "pull", "pan_l", "push_up", "pan_r"]
ease = lambda x: x * x * (3 - 2 * x)
def prep(s):
    im = cv2.cvtColor(np.array(load(s["img"])), cv2.COLOR_RGB2BGR); im = cv2.resize(im, (SW, SH), interpolation=cv2.INTER_LANCZOS4)
    blur = cv2.GaussianBlur(im, (0, 0), 1.2); im = cv2.addWeighted(im, 1.5, blur, -0.5, 0)       # a little crispness
    d = cv2.resize(s["depth"], (W, H), interpolation=cv2.INTER_CUBIC); d = cv2.GaussianBlur(d, (0, 0), 3)
    return im, d
def frame(im, d, mv, t, seed):
    e = ease(t); u = (e - 0.5) * 2                      # u: -1 .. +1 over the shot
    z = {"push": 1.00 + 0.13 * e, "pull": 1.13 - 0.13 * e, "pan_r": 1.09, "pan_l": 1.09, "push_up": 1.02 + 0.11 * e}[mv]
    c = {"push": 0.5 * u, "pull": -0.5 * u, "pan_r": u, "pan_l": -u, "push_up": 0.3 * u}[mv]       # camera slides sideways this much
    sy = -0.6 * u if mv == "push_up" else 0.0
    amp = 0.030 * SW                                    # how far the nearest things slide against the farthest
    px = (d - 0.45) * amp * c
    py = (d - 0.45) * amp * 0.4 * sy
    shake_x = 2.2 * math.sin(t * 17 + seed) + 1.3 * math.sin(t * 41 + 2 * seed); shake_y = 1.8 * math.sin(t * 13 + 3 * seed)
    cx = SW / 2 + c * SW * 0.022 + shake_x; cy = SH / 2 + sy * SH * 0.02 + shake_y
    mx = (cx + (Xo - W / 2) * (SW / W) / z + px).astype(np.float32); my = (cy + (Yo - H / 2) * (SH / H) / z + py).astype(np.float32)
    return cv2.remap(im, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)

raw = f"{WD}/raw.rgb"
ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                       "-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-pix_fmt", "yuv420p", f"{WD}/plain.mp4"], stdin=subprocess.PIPE)
FADE = 7        # frames of dissolve at the start of each beat
prev_tail = None
for i, s in enumerate(shots):
    im, d = prep(s)
    F = max(2, round((s["t1"] - s["t0"]) * FPS)); mv = MOVES[i % len(MOVES)]
    nxt_fade = FADE if i + 1 < len(shots) and shots[i + 1]["first"] else 0
    tail = []
    for f in range(F + nxt_fade):
        fr = frame(im, d, mv, min(1.0, f / max(1, F - 1)) if f < F else 1.0 + (f - F + 1) * 0.02, i * 1.7)
        if f >= F: tail.append(fr); continue
        if prev_tail is not None and f < len(prev_tail):
            a = (f + 1) / (len(prev_tail) + 1); fr = cv2.addWeighted(prev_tail[f], 1 - a, fr, a, 0)
        ff.stdin.write(fr.tobytes())
    prev_tail = tail or None
    print("shot", i, mv, F, "frames", flush=True)
ff.stdin.close(); ff.wait()

# ---------------------------------------------------------------- captions on the real words
KEYS = {re.sub(r"[^a-z0-9]", "", k.lower()) for k in spec.get("keys", [])}
CAP = spec.get("caption", {})
UP = lambda t: t.upper() if CAP.get("upper") else t
def ts(t):
    h, r = divmod(max(0, t), 3600); m, sec = divmod(r, 60); return f"{int(h)}:{int(m):02d}:{sec:05.2f}"
ass = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 2", "", "[V4+ Styles]",
       "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding",
       f"Style: Default,{CAP.get('font','EB Garamond')},{CAP.get('size',92)},&H00E8F0F5,&H00E8F0F5,&H00101010,&H70000000,0,0,0,0,100,100,{CAP.get('spacing',0.6)},0,1,{CAP.get('outline',2.4)},{CAP.get('shadow',4)},2,{CAP.get('ml',100)},{CAP.get('mr',215)},{CAP.get('mv',640)},1", "",
       f"Style: Tag,{CAP.get('font','EB Garamond')},{CAP.get('tagsize',56)},&H00FFFFFF,&H00FFFFFF,&H00101010,&H70000000,0,0,0,0,100,100,1.5,0,1,3,3,7,70,70,{CAP.get('tagmv',330)},1", "",
       "[Events]", "Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text"]
for s in shots:      # documentary lower-third: place and year, plus who made the picture
    if s.get("tag") or s.get("cred"):
        txt = (UP(s["tag"]) if s.get("tag") else "") + (r"\N{\fs30\i1\c&HDDDDDD&}" + s["cred"].replace("{", "(").replace("}", ")") if s.get("cred") else "")
        ass.append(f"Dialogue: 1,{ts(s['t0'] + 0.2)},{ts(min(s['t1'] - 0.1, s['t0'] + 3.6))},Tag,,0,0,0,,{{\fad(250,250)}}{txt}")
words = T["words"]; chunks, cur = [], []
for w in words:
    cur.append(w)
    if len(cur) >= 3 or sum(len(x["w"]) for x in cur) > 14 or re.search(r"[.?!,:]$", w["w"]):
        chunks.append(cur); cur = []
if cur: chunks.append(cur)
for ci, c in enumerate(chunks):
    a = c[0]["start"] - 0.04; b = (chunks[ci + 1][0]["start"] - 0.02) if ci + 1 < len(chunks) and chunks[ci + 1][0]["start"] - c[-1]["end"] < 0.5 else c[-1]["end"] + 0.25
    parts = []
    for w in c:
        core = re.sub(r"[^a-z0-9]", "", w["w"].lower()); txt = w["w"].replace("{", "(").replace("}", ")")
        parts.append((CAP.get("key", "{\\i1\\fs100\\c&H5AB3D8&}") + UP(txt) + "{\\r}") if core in KEYS else UP(txt))
    ass.append(f"Dialogue: 0,{ts(a)},{ts(b)},Default,,0,0,0,,{{\\fad(160,120)}}" + " ".join(parts))
open(f"{WD}/cap.ass", "w", encoding="utf-8").write("\n".join(ass))

# ---------------------------------------------------------------- sound: voice + score + impact hits
SR = 48000
def impact(n, t0, amp=0.9):
    t = np.arange(int(2.2 * SR)) / SR
    boom = np.sin(2 * np.pi * (52 + 40 * np.exp(-t * 7)) * t) * np.exp(-t * 2.2)
    rng = np.random.default_rng(3); nz = rng.standard_normal(len(t)) * np.exp(-t * 9); nz = np.convolve(nz, np.ones(24) / 24, "same")
    s = (boom + 0.35 * nz) * amp; i0 = int(t0 * SR); n[i0:i0 + len(s)] += s[:max(0, len(n) - i0)]
fx = np.zeros(int((TOTAL + 2) * SR), np.float32)
IMP = spec.get("impacts", True)
if IMP: impact(fx, 0.02)
last = [i for i, st in enumerate(sent)][-3]
if IMP: impact(fx, sent[len(sent) - 2][0] - 0.06, 0.8)
def lp(x, a):   # one-pole low-pass (a = 0..1, bigger = brighter)
    y = np.empty_like(x); acc = 0.0
    for i in range(len(x)): acc += a * (x[i] - acc); y[i] = acc
    return y
if spec.get("whoosh"):    # a soft swell into every cut (bigger into a new scene) - noise that brightens as it arrives
    rng = np.random.default_rng(11); n0 = rng.standard_normal(int(0.9 * SR)).astype(np.float32); tt = np.arange(len(n0)) / len(n0)
    lo, hi = lp(n0, 0.05), n0 - lp(n0, 0.45); p = tt ** 1.5
    wh = (lo * (1 - p) * 2.2 + hi * p * 0.9) * np.sin(np.pi * np.clip(tt * 1.05, 0, 1)) ** 2.2
    wh = (wh / np.abs(wh).max()).astype(np.float32)
    for s in shots[1:]:
        i0 = int((s["t0"] - 0.62) * SR); g = 0.5 if s["first"] else 0.28
        if i0 > 0: fx[i0:i0 + len(wh)] += wh[:max(0, len(fx) - i0)] * g
if spec.get("ambience"):  # a quiet bed of air/wind so the picture is never in a vacuum
    rng = np.random.default_rng(5); br = np.cumsum(rng.standard_normal(len(fx))).astype(np.float64); cs = np.cumsum(br); nn = 4800
    br = br[nn:] - (cs[nn:] - cs[:-nn]) / nn; br = np.concatenate([np.zeros(nn), br]); br /= np.abs(br).max() + 1e-9
    gust = 0.55 + 0.45 * np.sin(np.arange(len(fx)) / SR * 2 * np.pi / 7.3 + 1.0) ** 2
    fx += (br * gust * 0.2).astype(np.float32)
sf.write(f"{WD}/fx.wav", fx * 0.55, SR)
music = glob.glob(f"{WD}/music.*")[0]
dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", music], capture_output=True, text=True).stdout)
if dur < TOTAL:    # a long video: loop the score with soft crossfades
    XF = 4.0; reps = int(math.ceil((TOTAL - XF) / (dur - XF))) + 1
    chain = "".join(f"[{'x' + str(i - 1) if i > 1 else '0'}][{i}]acrossfade=d={XF}:c1=tri:c2=tri[x{i}];" for i in range(1, reps)).rstrip(";")
    sh(["ffmpeg", "-v", "error", "-y"] + sum([["-i", music] for _ in range(reps)], []) + ["-filter_complex", chain, "-map", f"[x{reps - 1}]", f"{WD}/music_long.wav"])
    music = f"{WD}/music_long.wav"
sh(["ffmpeg", "-v", "error", "-y", "-i", f"{WD}/voice_raw.wav", "-af", "highpass=f=75,equalizer=f=140:t=q:w=1:g=2.5,equalizer=f=3200:t=q:w=1.2:g=1.5,acompressor=threshold=-19dB:ratio=3:attack=6:release=140,aresample=48000", f"{WD}/voice.wav"])
fc = (f"[0:v]split[a][b];[b]lutyuv=y='clip((val-185)*4,0,255)':u=128:v=128,gblur=sigma=26,format=gbrp,colorchannelmixer=rr=1:gg=0.5:bb=0.25[hl];"
      f"[a]format=gbrp[a2];[a2][hl]blend=all_mode=screen:all_opacity=0.5,"
      f"eq=contrast=1.05:saturation=1.08:gamma_r=1.03:gamma_b=0.95,colorbalance=rs=.05:bs=-.06:rm=.04:bm=-.05:rh=.04:bh=-.03,"
      f"curves=all='0/0.045 0.25/0.24 0.75/0.76 1/0.955',noise=alls=16:allf=t+u,vignette=PI/5.2,"
      f"subtitles={WD}/cap.ass:fontsdir={ROOT}/src/fonts,format=yuv420p[v];"
      f"[1:a]asplit[v1][v2];[2:a]aresample=48000,volume=0.62,afade=t=in:st=0:d=1.2[m];[m][v1]sidechaincompress=threshold=0.02:ratio=10:attack=12:release=500[md];"
      f"[3:a]volume=1[fx];[md][v2][fx]amix=inputs=3:duration=first:normalize=0,afade=t=out:st={TOTAL - 1.8:.2f}:d=1.8,loudnorm=I=-14:TP=-1.5:LRA=9[a]")
if spec.get("grade") == "vlog":   # bright natural look for the history vlog channel
    fc = "[0:v]eq=contrast=1.06:saturation=1.1,noise=alls=6:allf=t,vignette=PI/8," + fc[fc.index("subtitles="):]
sh(["ffmpeg", "-v", "error", "-y", "-i", f"{WD}/plain.mp4", "-i", f"{WD}/voice.wav", "-i", music, "-i", f"{WD}/fx.wav", "-filter_complex", fc,
    "-map", "[v]", "-map", "[a]", "-t", f"{TOTAL:.2f}", "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-maxrate", "10M", "-bufsize", "20M",
    "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", OUTF])
for n, sec in enumerate(np.linspace(1.5, max(2.0, TOTAL - 2), 8)):
    if sec < TOTAL - 0.5:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{sec:.2f}", "-i", OUTF, "-frames:v", "1", "-q:v", "3", os.path.join(os.path.dirname(OUTF) or ".", f"prev_{n}.jpg")])
print("done", TOTAL)
