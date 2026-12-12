"""Build a kids lesson's audio + timeline for the KidsLesson composition.
  .venv-tts/bin/python scripts/kids_build.py kids/sample_a.json
-> voices each scene (Kokoro, our narration engine), writes src/kids_timeline.json with each scene's
   duration = max(voice length + a beat, the scene's minimum drawing time)."""
import json, pathlib, subprocess, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
lesson = json.loads((ROOT / sys.argv[1]).read_text(encoding="utf-8"))
name = lesson["name"]
ep = {"title": name, "localVoice": lesson.get("voice", "af_heart"), "localSpeed": lesson.get("speed", 0.92),
      "languageCode": "en-US", "scenes": [{"narration": s["narration"]} for s in lesson["scenes"]]}
(ROOT / "episode").mkdir(exist_ok=True)
(ROOT / "episode" / f"{name}.json").write_text(json.dumps(ep, ensure_ascii=False), encoding="utf-8")
subprocess.run([sys.executable, "scripts/tts_local.py", f"episode/{name}.json"], cwd=ROOT, check=True)
tl = json.loads((ROOT / "src" / "timeline.json").read_text(encoding="utf-8"))
pitch = float(lesson.get("pitch", 1.0))  # e.g. 1.19 = ~3 semitones up: a younger, softer, cartoon-girl timbre
if pitch != 1.0:
    for t in tl["scenes"]:
        a = ROOT / "public" / t["audio"] if t.get("audio") else None
        if a and a.exists():
            tmp = a.with_suffix(".p.mp3")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(a), "-af",
                            f"aresample=44100,asetrate={44100 * pitch:.0f},aresample=44100,atempo={1 / pitch:.4f},"
                            "equalizer=f=3500:t=q:w=1:g=2,equalizer=f=250:t=q:w=1:g=-3", "-b:a", "160k", str(tmp)], check=True)
            tmp.replace(a)
out = []
for s, t in zip(lesson["scenes"], tl["scenes"]):
    out.append({**{k: v for k, v in s.items() if k not in ("narration", "min")},
                "audio": t.get("audio"), "duration": round(max(t.get("duration", 3) + 0.6, s.get("min", 3)), 2)})
(ROOT / "src" / "kids_timeline.json").write_text(json.dumps({"scenes": out}, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"kids timeline: {len(out)} scenes, {sum(s['duration'] for s in out):.1f}s")
