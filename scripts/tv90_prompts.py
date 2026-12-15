"""Flatten the story spec into the list of pictures to make.   python scripts/tv90_prompts.py spec.json prompts.json"""
import json, sys
s = json.load(open(sys.argv[1], encoding="utf-8"))
miss = set(json.load(open(sys.argv[3]))) if len(sys.argv) > 3 and __import__("os").path.exists(sys.argv[3]) else set()   # archive shots that found nothing -> their AI fallback prompt
shots = [p for b in s["beats"] for p in b["shots"]]
flat = [p if isinstance(p, str) else (p.get("fallback", "") if i in miss else "") for i, p in enumerate(shots)]   # dict shots = real archive pictures (scripts/archive_fetch.py)
json.dump({"style": s["style"], "negative": s.get("negative", "cartoon, illustration, painting, 3d render, deformed face, extra fingers, plastic skin, blurry, low quality, text, watermark, logo, oversaturated"), "prompts": flat}, open(sys.argv[2], "w"))
print(len(flat), "pictures")
