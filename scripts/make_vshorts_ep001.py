"""
4 standalone native vertical Shorts (1080x1920) for Episode 001: Africa Before Colonization.
Ready for YouTube Shorts, TikTok, Instagram Reels, and Facebook Reels.
Run: python scripts/make_vshorts_ep001.py
"""
import json, pathlib

I = "images/ep001/"
GOLD, CRIMSON, EMERALD, ROYAL = "#d4a843", "#b83227", "#2b8a57", "#2457a6"
META = {"localVoice": "bm_george", "localSpeed": 1.0, "captions": False, "guide": False}


def sc(first, narration, *shots):
    return {**first, "narration": narration, "shots": list(shots)}


def c(cue, shot):
    return {"cue": cue, **shot}


def photo(src, caption=None, sub=None, **k):
    return {"type": "photo", "src": I + (src if "." in src else src + ".jpg"), "caption": caption, "sub": sub, **k}


def vmap(focus, hl, color, bg, caption=None, margin=0.28, **k):
    return {"type": "map", "focus": focus, "highlight": hl, "color": color, "margin": margin, "mapScale": 1.0, "bg": I + bg, "caption": caption, **k}


SHORTS = {
    "ep001-s1": {
        "title": ["MANSA MUSA:", "PILGRIMAGE OF GOLD"],
        "scenes": [
            sc(
                photo("mansa_musa_crop", "Mansa Musa", "Catalan Atlas, 1375", old=True, fit="contain"),
                "In 1324, the ruler of Mali set out on a pilgrimage to Mecca that made his kingdom famous across the medieval world.",
            ),
            sc(
                vmap(["Mali", "Mauritania", "Algeria", "Egypt", "Saudi Arabia"], ["Mali"], GOLD, "sahara_caravan.jpg", "MALI · 1324",
                     routes=[{"cue": "cairo", "path": [[-9.0, 12.5], [-3.0, 16.8], [31.2, 30.0], [39.8, 21.4]], "label": "Cairo & Mecca"}]),
                "His enormous entourage crossed the Sahara and passed through Cairo, where chroniclers wrote of his extraordinary generosity with gold.",
            ),
            sc(
                photo("mansa_musa_atlas", "The Catalan Atlas", "drawn in 1375", old=True, move="in"),
                "Half a century later, European mapmakers placed him on the Catalan Atlas holding gold, turning Mali into a legend of wealth.",
            ),
            sc(
                photo("timbuktu_manuscript", "Timbuktu", "centre of astronomy & law", move="in"),
                "Yet Mali was more than gold. Its city of Timbuktu became a renowned centre of manuscripts, mosques, and scholarship.",
                c("mosques", photo("sankore", "Sankore Mosque", "Timbuktu, Mali", move="out")),
            ),
            sc(
                {"type": "text", "text": "WHO WERE AFRICA'S OTHER EMPIRES?", "by": "Full Episode on Empires of Africa", "bg": I + "africa_space.jpg"},
                "And Mali was just one of Africa's great precolonial civilizations. Watch the full episode to explore all nine.",
            ),
        ],
    },
    "ep001-s2": {
        "title": ["THE STONE CITY", "BUILT WITHOUT MORTAR"],
        "scenes": [
            sc(
                photo("great_zimbabwe_aerial", "Great Zimbabwe", "11th–15th centuries CE", move="in"),
                "Deep in southern Africa stands an enormous granite city whose massive curved walls were built entirely without mortar.",
            ),
            sc(
                vmap(["Zimbabwe", "Mozambique", "South Africa"], ["Zimbabwe"], EMERALD, "great_zimbabwe_wall.jpg", "GREAT ZIMBABWE",
                     routes=[{"cue": "indian", "path": [[30.93, -20.27], [34.7, -20.1], [40.0, -16.0]], "label": "Indian Ocean trade"}]),
                "Between the eleventh and fifteenth centuries, Great Zimbabwe linked gold and ivory from the interior to Indian Ocean trade.",
            ),
            sc(
                photo("great_zimbabwe_wall", "The Great Enclosure", "built by ancestors of the Shona", move="left"),
                "Archaeologists found Chinese porcelain and imported glass beads inside its ruins, proving global connections.",
            ),
            sc(
                {"type": "text", "text": "CONFIRMED AFRICAN ORIGINS", "by": "Built by ancestors of the Shona people", "bg": I + "great_zimbabwe_aerial.jpg"},
                "For years, some European writers denied Africans built it. Modern archaeology proved them wrong. It was built by ancestors of the Shona people.",
            ),
        ],
    },
    "ep001-s3": {
        "title": ["THE NUBIAN KINGS", "WHO RULED EGYPT"],
        "scenes": [
            sc(
                photo("meroe", "Kingdom of Kush", "Sudan, Nile Valley", move="in"),
                "Most people know the pyramids of Egypt. Far fewer know that Sudan has more than two hundred royal pyramids of its own.",
            ),
            sc(
                vmap(["Egypt", "Sudan"], ["Sudan", "Egypt"], CRIMSON, "taharqa.jpg", "25TH DYNASTY",
                     routes=[{"cue": "north", "path": [[31.8, 18.5], [32.6, 25.7], [31.2, 30.0]], "label": "Piye's campaign"}]),
                "In the eighth century BCE, Kushite kings from Nubia marched north and established Egypt's Twenty-fifth Dynasty.",
            ),
            sc(
                photo("taharqa", "Pharaoh Taharqo", "c. 690–664 BCE", move="in"),
                "Rulers like Piye and Taharqo governed both Nubia and Egypt, blending Egyptian royal traditions with Nubian identity.",
            ),
            sc(
                {"type": "stat", "count": 1000, "suffix": "+ YRS", "label": "OF KUSHITE POWER", "sub": "c. 760 BCE to 350 CE · Napata & Meroë", "bg": I + "meroe2.jpg"},
                "For over a thousand years, Kush shaped the Nile Valley through architecture, ironworking, and trade.",
            ),
        ],
    },
    "ep001-s4": {
        "title": ["THE STOLEN", "BENIN BRONZES"],
        "scenes": [
            sc(
                photo("benin_bronze", "Edo Brass Plaque", "16th century CE · Nigeria", fit="contain"),
                "In the sixteenth century, master guilds in West Africa cast intricate brass plaques that stunned European visitors.",
            ),
            sc(
                vmap(["Nigeria", "Benin", "Cameroon"], ["Nigeria"], GOLD, "benin_warriors.jpg", "MODERN NIGERIA"),
                "This was the Edo Kingdom of Benin, located in present-day Nigeria, not the modern Republic of Benin.",
            ),
            sc(
                photo("benin_warriors", "Historical Records in Brass", "palace art & royal history", fit="contain"),
                "These plaques were not mere decoration. They recorded royal ceremonies, military history, and political authority.",
            ),
            sc(
                {"type": "text", "text": "1897: LOOTED BY BRITAIN", "by": "Thousands of royal works dispersed worldwide", "bg": I + "benin_bronze.jpg"},
                "In 1897, British forces invaded Benin City and looted thousands of these treasures, known today as the Benin Bronzes.",
            ),
        ],
    },
}

out = pathlib.Path("episode/vshorts")
out.mkdir(parents=True, exist_ok=True)
for k, v in SHORTS.items():
    scenes = []
    for s in v["scenes"]:
        s = {kk: vv for kk, vv in s.items() if vv is not None}
        s["shots"] = [{kk: vv for kk, vv in x.items() if vv is not None} for x in s["shots"]]
        scenes.append(s)
    (out / f"{k}.json").write_text(
        json.dumps({"title": " / ".join(v["title"]), "shortTitle": v["title"], **META, "scenes": scenes}, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    print(k, sum(len(s["narration"].split()) for s in scenes), "words")
