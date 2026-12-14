"""Flatten the story spec into the list of pictures to make.   python scripts/tv90_prompts.py spec.json prompts.json"""
import json, sys
s = json.load(open(sys.argv[1], encoding="utf-8"))
flat = [p for b in s["beats"] for p in b["shots"]]
json.dump({"style": s["style"], "negative": s.get("negative", "cartoon, illustration, painting, 3d render, deformed face, extra fingers, plastic skin, blurry, low quality, text, watermark, logo, oversaturated"), "prompts": flat}, open(sys.argv[2], "w"))
print(len(flat), "pictures")
