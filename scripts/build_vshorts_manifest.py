import json, glob, os
out = {}
for f in sorted(glob.glob("episode/vshorts/*.timeline.json")):
    sid = os.path.basename(f).replace(".timeline.json", "")
    src = json.load(open(f"episode/vshorts/{sid}.json", encoding="utf-8"))
    tl = json.load(open(f, encoding="utf-8"))
    out[sid] = {"title": src["shortTitle"], "scenes": tl["scenes"]}
    print(sid, round(sum(s["duration"] for s in tl["scenes"]), 1), "s")
json.dump(out, open("src/vshorts.json", "w", encoding="utf-8"), ensure_ascii=False)
print("wrote src/vshorts.json:", list(out.keys()))
