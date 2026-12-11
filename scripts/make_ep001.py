"""
Episode 001 generator: "Africa Before Colonization: The Lost Kingdoms and Forgotten Empires"
Channel: Empires of Africa
Run: python scripts/make_ep001.py
"""
import json, os

os.makedirs("episode", exist_ok=True)

GOLD = "#d4a843"
CRIMSON = "#b83227"
EMERALD = "#2b8a57"
ROYAL_BLUE = "#2457a6"
BRONZE = "#a66d2e"
SLATE = "#5d6470"

# Country groups (using exact world-atlas/countries-50m.json spellings)
AFRICA_ALL = [
    "Morocco", "Algeria", "Tunisia", "Libya", "Egypt", "Mauritania", "Mali", "Niger",
    "Chad", "Sudan", "Ethiopia", "Eritrea", "Senegal", "Guinea", "Ghana", "Nigeria",
    "Dem. Rep. Congo", "Angola", "Tanzania", "Kenya", "Zimbabwe", "Mozambique",
    "Botswana", "Namibia", "South Africa", "Madagascar"
]
NILE = ["Egypt", "Sudan", "S. Sudan", "Ethiopia", "Saudi Arabia"]
RED_SEA = ["Ethiopia", "Eritrea", "Sudan", "Egypt", "Saudi Arabia", "Yemen"]
WEST_SAHEL = ["Mauritania", "Mali", "Senegal", "Guinea", "Niger", "Burkina Faso", "Morocco", "Algeria"]
MALI_PILGRIMAGE = ["Mali", "Mauritania", "Algeria", "Niger", "Libya", "Egypt", "Saudi Arabia"]
SONGHAI_MAP = ["Mali", "Niger", "Burkina Faso", "Nigeria", "Morocco", "Algeria"]
KONGO_MAP = ["Dem. Rep. Congo", "Congo", "Angola", "Gabon"]
KONGO_ATL = ["Portugal", "Morocco", "Senegal", "Dem. Rep. Congo", "Angola"]
BENIN_MAP = ["Nigeria", "Benin", "Niger", "Cameroon", "Togo"]
ZIM_MAP = ["Zimbabwe", "Mozambique", "Botswana", "South Africa", "Tanzania"]
ASANTE_MAP = ["Ghana", "Côte d'Ivoire", "Togo", "Burkina Faso"]
ADWA_MAP = ["Ethiopia", "Eritrea", "Sudan", "Somalia", "Italy"]


def M(focus, hl, color=GOLD, **k):
    return {"type": "map", "focus": focus, "highlight": hl, "color": color, "guide": False, **k}


def P(key, cap=None, sub=None, **k):
    d = {"type": "image", "src": f"images/ep001/{key}.jpg", **k}
    if cap:
        d["caption"] = cap
    if sub:
        d["sub"] = sub
    return d


def C(title, a, b, sub="approx."):
    return {
        "type": "info",
        "kind": "compare",
        "title": title,
        "items": [
            {"label": a[0], "value": a[1], "sub": sub, "color": a[2]},
            {"label": b[0], "value": b[1], "sub": sub, "color": b[2]},
        ],
    }


def B(title, sub, items):
    return {
        "type": "info",
        "kind": "bars",
        "title": title,
        "sub": sub,
        "items": [{"label": l, "value": v, "color": c} for l, v, c in items],
    }


def Q(text, by="", mood="dark"):
    return {"type": "quote", "mood": mood, "text": text, "by": by}


def T(text, hold=2.4):
    return {"type": "title", "text": text, "narration": "", "hold": hold}


def c(cue, shot):
    return {"cue": cue, **shot}


meta = {
    "title": "Africa Before Colonization: The Lost Kingdoms and Forgotten Empires",
    "localVoice": "bm_george",
    "localSpeed": 1.22,
    "captions": False,
    "guide": False,
    "thumbnail": {
        "style": "map",
        "theme": "gold",
        "focus": ["Morocco", "Egypt", "Mali", "Nigeria", "Ethiopia", "Dem. Rep. Congo", "Zimbabwe", "South Africa"],
        "highlight": [
            "Morocco", "Algeria", "Tunisia", "Libya", "Egypt", "Mauritania", "Mali", "Niger", "Chad", "Sudan",
            "S. Sudan", "Ethiopia", "Eritrea", "Djibouti", "Somalia", "Senegal", "Gambia", "Guinea-Bissau", "Guinea",
            "Sierra Leone", "Liberia", "Côte d'Ivoire", "Burkina Faso", "Ghana", "Togo", "Benin", "Nigeria",
            "Cameroon", "Central African Rep.", "Eq. Guinea", "Gabon", "Congo", "Dem. Rep. Congo", "Uganda",
            "Kenya", "Tanzania", "Rwanda", "Burundi", "Angola", "Zambia", "Malawi", "Mozambique", "Zimbabwe",
            "Botswana", "Namibia", "South Africa", "eSwatini", "Lesotho", "Madagascar"
        ],
        "fit": [[90, 210], [1080, 1040]],
        "labels": ["AFRICA'S LOST EMPIRES", "THE HISTORY THEY NEVER TOLD YOU"],
        "bigSize": 76,
        "smallSize": 40,
        "smallColor": "#f4ca64",
        "face": {"src": "images/ep001/mansa_musa_crop.jpg", "x": 1150, "y": 170, "w": 680, "h": 830, "frame": True},
    },
}

scenes = [
    # =========================================================================
    # CHAPTER 1 — THE CONTINENT HISTORY FORGOT
    # =========================================================================
    {
        **P("africa_space", "AFRICA BEFORE COLONIZATION", "The Lost Kingdoms and Forgotten Empires", move="in"),
        "date": "EPISODE 001",
        "narration": (
            "Imagine a continent where gold travelled across endless deserts, where enormous stone cities rose from the earth, "
            "where kings controlled international trade routes, and where scholars studied astronomy, mathematics, religion and philosophy. "
            "Imagine cities filled with merchants, artisans, architects and travellers arriving from distant lands."
        ),
        "shots": [
            c("deserts", P("sahara_caravan", "Trans-Saharan Trade", "connecting West Africa to the Mediterranean", move="left")),
            c("stone", P("great_zimbabwe_aerial", "Great Zimbabwe", "monumental dry-stone architecture", move="in")),
            c("scholars", P("timbuktu_manuscript", "Timbuktu Manuscripts", "astronomy, mathematics, law and theology", move="in")),
            c("merchants", P("sankore", "Centres of Commerce & Learning", "West African urban life", move="right")),
        ],
    },
    {
        **Q("Civilizations existed across Africa centuries before European colonial rule.", "Empires of Africa · Episode 001", mood="dark"),
        "date": "THE OVERVIEW",
        "narration": (
            "Now imagine that many of these civilizations existed centuries before European colonial rule transformed the political map of Africa. "
            "This was Africa. But the history of this continent is far more complex than a single story. "
            "From the banks of the Nile to the forests of West Africa, from the Ethiopian highlands to the southern African plateau, "
            "powerful societies developed their own political systems, economies, cultures and traditions."
        ),
        "shots": [
            c("this", M(AFRICA_ALL, ["Egypt", "Sudan", "Ethiopia", "Mali", "Nigeria", "Zimbabwe"], GOLD, margin=0.08, label="INDEPENDENT CIVILIZATIONS ACROSS CENTURIES")),
            c("nile", P("meroe", "The Nile Valley", "pyramids of Nubia", move="in")),
            c("ethiopian", P("aksum_stela", "The Ethiopian Highlands", "monumental stelae of Aksum", move="out")),
            c("southern", P("great_zimbabwe_wall", "Southern African Plateau", "granite enclosures built without mortar", move="left")),
        ],
    },
    {
        **P("benin_bronze", "Masterwork Metalwork", "Edo brass plaques of Benin", move="in", fit="contain"),
        "date": "HISTORICAL SCOPE",
        "narration": (
            "Some built monumental pyramids. Others constructed enormous stone enclosures without mortar. "
            "Some controlled the world's most valuable gold and salt trading networks. Others became famous for extraordinary metalwork, architecture and scholarship. "
            "Their rulers negotiated with foreign powers, fought wars, formed alliances and governed vast territories. "
            "Yet their histories are often reduced to a few names and a handful of familiar events. "
            "Today, we travel across centuries to explore the kingdoms and empires that shaped Africa before colonial domination. "
            "This is the story of Africa's forgotten empires."
        ),
        "shots": [
            c("pyramids", P("meroe2", "Pyramids of Meroë", "ancient Nubia", move="right")),
            c("gold", P("mansa_musa_atlas", "The Catalan Atlas, 1375", "West African gold and global fame", old=True, move="in")),
            c("rulers", P("adwa", "Diplomacy, War & Sovereignty", "Ethiopian painting of Adwa", move="left")),
            c("today", P("africa_npp", "Africa Before Colonization", "many independent civilizations", move="out")),
        ],
    },

    # =========================================================================
    # CHAPTER 2 — THE KINGDOM OF KUSH
    # =========================================================================
    T("CHAPTER 2 · THE KINGDOM OF KUSH"),
    {
        **M(NILE, ["Sudan"], CRIMSON, date="C. 760 BCE–350 CE", label="NUBIA · KINGDOM OF KUSH",
            markers=[{"cue": "nubia", "pos": [31.8, 18.5], "label": "Napata"}, {"cue": "nile", "pos": [33.75, 16.94], "label": "Meroë"}]),
        "narration": (
            "Our journey begins along the Nile, in a region known historically as Nubia, in what is now northern Sudan and southern Egypt. "
            "Here emerged the Kingdom of Kush, one of the great powers of the ancient African world. "
            "Kush developed its own political institutions, religious traditions, monumental architecture and economic networks. "
            "Its rulers controlled strategically important parts of the Nile Valley, connecting central African resources with Egypt and the wider Mediterranean world."
        ),
        "shots": [
            c("kush", P("meroe", "The Kingdom of Kush", "royal cemetery of Meroë, Sudan", move="in")),
            c("institutions", P("taharqa", "Kushite Royal Art", "granite sphinx of Taharqo", move="right")),
            c("strategically", M(NILE, ["Sudan", "Egypt"], BRONZE, routes=[{"cue": "egypt", "path": [[33.7, 17.0], [32.6, 25.7], [31.2, 30.0]], "label": "Nile trade corridor"}])),
        ],
    },
    {
        **M(NILE, ["Sudan", "Egypt"], GOLD, date="25TH DYNASTY · C. 747–656 BCE", label="KUSHITE PHARAOHS RULED EGYPT",
            routes=[{"cue": "northwards", "path": [[31.8, 18.5], [32.6, 25.7], [31.2, 30.0]], "label": "Piye's campaign"}]),
        "narration": (
            "By the eighth century before the common era, Kushite rulers had become powerful enough to expand northwards into Egypt. "
            "The Kushite king Piye led a successful campaign against rival Egyptian rulers. His successors established Egypt's Twenty-fifth Dynasty. "
            "For a period, rulers originating in Nubia governed both Egypt and Kush. "
            "These kings adopted many Egyptian royal traditions, but they also maintained distinctive Nubian identities and practices. "
            "Among these rulers was Taharqo, whose reign left an important architectural and religious legacy."
        ),
        "shots": [
            c("piye", Q("Egypt's 25th Dynasty was ruled by Kushite kings from Nubia.", "c. 747–656 BCE", mood="dark")),
            c("governed", P("taharqa", "Pharaoh Taharqo", "reigned c. 690–664 BCE", move="in")),
            c("nubian", C("Kushite timeline", ("25th Dynasty", "c. 747–656 BCE", GOLD), ("Meroë era", "c. 300 BCE–350 CE", CRIMSON), sub="approx. dates")),
        ],
    },
    {
        **P("meroe2", "Meroë, Sudan", "royal pyramids of the southern capital", move="left"),
        "date": "C. 300 BCE–350 CE",
        "narration": (
            "But Kush was much more than its relationship with Egypt. "
            "Farther south, the city of Meroë became a major political and economic center. "
            "Its landscape was marked by royal pyramids, temples and workshops. "
            "Iron production, agriculture, craft industries and regional trade all contributed to its prosperity. "
            "The Kingdom of Kush eventually declined around the fourth century of the common era, "
            "but its monuments remain powerful evidence of a civilization that shaped the history of the Nile Valley."
        ),
        "shots": [
            c("landscape", P("meroe", "Pyramids of Meroë", "over 200 pyramids built across Nubia", move="in")),
            c("iron", Q("Meroë was a major center of ironworking, temples and trade.", "Kingdom of Kush · c. 760 BCE–350 CE", mood="dark")),
            c("fourth", M(NILE, ["Sudan"], CRIMSON, label="DECLINED C. 4TH CENTURY CE")),
        ],
    },
    {
        **Q("Meanwhile, far to the east, another power rose across the Red Sea.", "Transition to East Africa", mood="dark"),
        "date": "EAST AFRICA",
        "narration": (
            "The story of ancient Africa did not end in the Nile Valley. "
            "Far to the east, another powerful civilization was building connections across the Red Sea."
        ),
        "shots": [
            c("east", M(RED_SEA, ["Ethiopia", "Eritrea"], EMERALD, label="THE HORN OF AFRICA")),
        ],
    },

    # =========================================================================
    # CHAPTER 3 — THE AKSUMITE EMPIRE
    # =========================================================================
    T("CHAPTER 3 · THE AKSUMITE EMPIRE"),
    {
        **M(RED_SEA, ["Ethiopia", "Eritrea"], EMERALD, date="1ST–8TH C. CE", label="KINGDOM OF AKSUM",
            markers=[{"cue": "adulis", "pos": [39.66, 15.26], "label": "Adulis"}],
            routes=[{"cue": "arabia", "path": [[39.66, 15.26], [42.0, 14.0], [44.0, 13.0]], "label": "Red Sea trade"}]),
        "narration": (
            "In the highlands of present-day Ethiopia and Eritrea, the Kingdom of Aksum emerged as one of the most influential states of late antiquity. "
            "Aksum occupied a remarkable geographical position. "
            "Its networks connected the African interior with Arabia, the Mediterranean and the Indian Ocean. "
            "Through the Red Sea port of Adulis, merchants traded goods including ivory and other valuable commodities."
        ),
        "shots": [
            c("highlands", P("aksum_stela", "Stelae of Aksum", "monumental carved stone obelisks", move="in")),
            c("geographical", M(RED_SEA, ["Ethiopia", "Eritrea"], EMERALD, label="CROSSROADS OF THREE TRADE ZONES")),
            c("indian", M(RED_SEA, ["Ethiopia", "Eritrea"], EMERALD, routes=[
                {"at": 0.2, "path": [[38.72, 14.13], [39.66, 15.26], [35.0, 23.0], [32.5, 29.9]], "label": "to the Mediterranean"},
                {"at": 0.4, "path": [[39.66, 15.26], [43.5, 12.6], [52.0, 13.5]], "label": "to the Indian Ocean"},
            ])),
            c("adulis", P("aksum_salt", "Port of Adulis & Aksum", "ivory & Red Sea commerce", old=True, move="right")),
        ],
    },
    {
        **P("aksum_salt", "Aksumite Monuments", "historical illustration of Aksum", old=True, move="in"),
        "date": "4TH CENTURY CE",
        "narration": (
            "Aksum developed monumental architecture, royal inscriptions and its own coinage. "
            "Its rulers used coins bearing royal imagery and inscriptions, demonstrating the kingdom's political authority and participation in international commerce. "
            "One of the most significant transformations came during the fourth century, when Christianity became associated with the royal court under King Ezana. "
            "Aksum's religious and cultural history would continue to influence the development of Ethiopia long after the ancient kingdom's political power declined. "
            "Its enormous stone stelae still stand as reminders of its architectural achievements. "
            "Aksum shows us that ancient African history was not isolated from the rest of the world. It was deeply connected to international trade, religion and diplomacy."
        ),
        "shots": [
            c("coins", Q("Aksum minted its own gold, silver and bronze coinage.", "1st–7th centuries CE", mood="dark")),
            c("commerce", M(RED_SEA, ["Ethiopia", "Eritrea"], EMERALD, label="AKSUMITE COINAGE & AUTHORITY")),
            c("ezana", P("aksum_stela", "King Ezana's Era", "4th century CE royal stelae", move="out")),
            c("influence", Q("Christianity became associated with Aksum's royal court under King Ezana.", "4th century CE", mood="dark")),
            c("reminders", P("aksum_salt", "Architectural Legacy", "monumental granite stelae", old=True, move="left")),
            c("isolated", M(RED_SEA, ["Ethiopia", "Eritrea"], EMERALD, label="CONNECTED TO THE ANCIENT WORLD")),
        ],
    },

    # =========================================================================
    # CHAPTER 4 — THE EMPIRE OF GHANA (WAGADU)
    # =========================================================================
    T("CHAPTER 4 · THE EMPIRE OF GHANA"),
    {
        **M(WEST_SAHEL, ["Mauritania", "Mali"], BRONZE, date="9TH–12TH C. CE", label="GHANA (WAGADU) · NOT MODERN GHANA",
            markers=[{"cue": "mauritania", "pos": [-7.98, 15.76], "label": "Koumbi Saleh (approx.)"}]),
        "narration": (
            "We now travel west, into the vast Sahel region south of the Sahara Desert. "
            "Here, one of West Africa's earliest well-documented powerful states became famous for its wealth. "
            "The Empire of Ghana, also associated with the Soninke name Wagadu. "
            "This was not the modern country of Ghana. Its historical heartland lay much farther northwest, in areas of present-day southeastern Mauritania and western Mali."
        ),
        "shots": [
            c("sahel", P("sahara_caravan", "The Sahel & Sahara", "land of trans-Saharan trade", move="left")),
            c("wagadu", Q("Known to the Soninke people as Wagadu.", "Prominent by the 9th century CE", mood="dark")),
            c("heartland", M(WEST_SAHEL, ["Mauritania", "Mali"], BRONZE, label="HISTORICAL CORE: MAURITANIA & MALI")),
        ],
    },
    {
        **M(WEST_SAHEL, ["Mauritania", "Mali"], BRONZE, date="TRANS-SAHARAN TRADE",
            routes=[
                {"cue": "salt", "path": [[-5.0, 31.0], [-4.0, 22.6], [-7.98, 15.76]], "label": "salt from the north"},
                {"cue": "gold", "path": [[-9.5, 11.5], [-7.98, 15.76]], "label": "gold from the south"},
            ]),
        "narration": (
            "The empire's importance grew through its position within trans-Saharan trade networks. "
            "Across the desert, merchants transported salt from northern regions. "
            "From the south came gold, agricultural products and other valuable commodities. "
            "These routes connected communities across enormous distances. "
            "Ghana's rulers benefited from their ability to regulate and tax commerce passing through their territory. "
            "Arab writers described a powerful king and a wealthy political center, although many details of the empire remain debated by historians."
        ),
        "shots": [
            c("desert", P("sahara_caravan", "Desert Trade Routes", "salt moving south, gold moving north", move="right")),
            c("enormous", P("sahara_old", "Saharan Caravans", "archival photograph, 1909", old=True, move="in")),
            c("regulate", C("Trans-Saharan Exchange", ("From the North", "Salt", "#e8e2d6"), ("From the South", "Gold", GOLD), sub="regulated & taxed by Wagadu")),
            c("debated", Q("Arab chroniclers wrote of Ghana's king, though many details remain debated.", "Historical caution", mood="dark")),
        ],
    },
    {
        **P("sahara_caravan", "Connected Ecological Zones", "Sahara, Sahel and southern savannas", move="out"),
        "date": "11TH–13TH C. CE",
        "narration": (
            "One reason for its influence was the relationship between different ecological regions. "
            "The Sahara, Sahel and southern savannas were not separate worlds. "
            "They were connected through trade, migration and political relationships. "
            "Over time, Ghana's influence weakened as regional powers changed and new political centers emerged. "
            "One of those emerging powers would eventually become one of the most famous empires in African history. The Empire of Mali."
        ),
        "shots": [
            c("connected", M(WEST_SAHEL, ["Mauritania", "Mali", "Senegal"], BRONZE, label="SAHARA · SAHEL · SAVANNAS")),
            c("weakened", M(WEST_SAHEL, ["Mali", "Guinea"], GOLD, label="RISE OF A NEW POWER: MALI")),
        ],
    },

    # =========================================================================
    # CHAPTER 5 — THE GOLDEN AGE OF MALI
    # =========================================================================
    T("CHAPTER 5 · THE GOLDEN AGE OF MALI"),
    {
        **M(WEST_SAHEL, ["Mali", "Guinea", "Senegal"], GOLD, date="13TH CENTURY CE", label="THE MALI EMPIRE"),
        "narration": (
            "In the thirteenth century, a new power rose in West Africa. The Mali Empire. "
            "Its foundation is traditionally associated with Sundiata Keita, a ruler whose story survives through oral traditions, historical accounts and the epic traditions of the Mandé peoples. "
            "According to the traditions surrounding his rise, Sundiata united allied communities and defeated the forces of the Sosso ruler Sumanguru. "
            "His victory helped establish the foundations of an empire that would expand across a vast territory."
        ),
        "shots": [
            c("sundiata", Q("Sundiata Keita is remembered through Mandé oral and epic traditions.", "Founder of Mali · 13th century", mood="dark")),
            c("expand", M(WEST_SAHEL, ["Mali", "Guinea", "Senegal", "Mauritania"], GOLD, label="EXPANSION ACROSS WEST AFRICA")),
        ],
    },
    {
        **C("Pillars of Mali's Economy", ("South", "Gold Fields", GOLD), ("North", "Saharan Salt", "#e8e2d6"), sub="taxation, agriculture & trade"),
        "date": "13TH–14TH C. CE",
        "narration": (
            "Mali's power rested on more than military strength. "
            "It developed through political alliances, agricultural production, taxation and control over important trading networks. "
            "Gold was among its most valuable commodities. Salt was equally important. "
            "In regions where salt was difficult to obtain, it was an essential resource for preservation, nutrition and commerce. "
            "Caravans connected the gold-producing regions of the south with markets across the Sahara and beyond. "
            "But the most famous ruler of Mali was Mansa Musa."
        ),
        "shots": [
            c("commodities", P("sahara_caravan", "Gold & Salt Caravans", "linking West Africa to global markets", move="in")),
            c("preservation", Q("Salt was vital for preservation, nutrition, and trade across West Africa.", "13th–14th centuries CE", mood="dark")),
            c("markets", M(WEST_SAHEL, ["Mali", "Guinea", "Senegal"], GOLD, label="CONTROLLING KEY TRADE NETWORKS")),
            c("mansa", P("mansa_musa_crop", "Mansa Musa", "depicted in the 1375 Catalan Atlas", old=True, fit="contain")),
        ],
    },
    {
        **M(MALI_PILGRIMAGE, ["Mali", "Egypt", "Saudi Arabia"], GOLD, date="1324–1325",
            routes=[{"cue": "pilgrimage", "path": [[-9.0, 12.5], [-3.0, 16.8], [5.0, 23.0], [31.2, 30.0], [39.8, 21.4]], "label": "1324–1325 Pilgrimage"}]),
        "narration": (
            "During his reign in the fourteenth century, Mansa Musa became internationally renowned. "
            "In 1324, he undertook a pilgrimage to Mecca. "
            "His enormous travelling entourage passed through North Africa and Egypt, attracting attention wherever it went. "
            "Contemporary accounts describe his generosity with gold during his journey through Cairo. "
            "These accounts became part of the wider reputation of Mali as a land of extraordinary wealth. "
            "Mansa Musa's fame reached European cartography. "
            "In the Catalan Atlas of 1375, he is depicted holding a large gold object, symbolizing the wealth associated with his empire. "
            "But Mali's importance cannot be measured in gold alone."
        ),
        "shots": [
            c("entourage", P("sahara_old", "The 1324 Pilgrimage", "travelling across North Africa to Cairo and Mecca", old=True, move="left")),
            c("cairo", Q("Contemporary accounts describe his generosity with gold in Cairo (1324–1325).", "Reported cautiously by historians", mood="dark")),
            c("catalan", P("mansa_musa_atlas", "The Catalan Atlas (1375)", "drawn by Majorcan cartographer Abraham Cresques", old=True, move="in")),
            c("symbolizing", P("mansa_musa_crop", "Symbol of Mali's Wealth", "Catalan Atlas detail, 1375", old=True, fit="contain")),
        ],
    },
    {
        **P("sankore", "Sankore Mosque, Timbuktu", "centre of Islamic scholarship and law", move="in"),
        "date": "14TH–16TH C. CE",
        "narration": (
            "The city of Timbuktu developed into an important center of commerce, religion and scholarship. "
            "Its scholars studied Islamic theology, law, literature and other subjects. "
            "Manuscripts were copied, collected and circulated. "
            "The city's mosques and schools became symbols of an intellectual tradition that extended far beyond the region. "
            "Mali's political influence eventually weakened through succession struggles, regional independence and changing economic and political conditions. "
            "But its historical legacy remains immense. "
            "It demonstrated how African states could organize large territories, participate in international trade and support centers of learning."
        ),
        "shots": [
            c("manuscripts", P("timbuktu_manuscript", "Timbuktu Manuscripts", "astronomy, mathematics and jurisprudence", move="left")),
            c("mosques", P("djinguereber", "Djinguereber Mosque, Timbuktu", "commissioned in the 14th century", move="out")),
            c("succession", Q("Internal succession struggles later weakened Mali's central power.", "15th–16th centuries CE", mood="dark")),
            c("legacy", M(WEST_SAHEL, ["Mali", "Senegal", "Guinea"], GOLD, label="TRADE · ADMINISTRATION · SCHOLARSHIP")),
        ],
    },

    # =========================================================================
    # CHAPTER 6 — THE SONGHAI EMPIRE
    # =========================================================================
    T("CHAPTER 6 · THE SONGHAI EMPIRE"),
    {
        **M(SONGHAI_MAP, ["Mali", "Niger"], CRIMSON, date="C. 1464–1591", label="THE SONGHAI EMPIRE",
            markers=[
                {"cue": "gao", "pos": [-0.04, 16.27], "label": "Gao"},
                {"cue": "timbuktu", "pos": [-3.01, 16.77], "label": "Timbuktu"},
            ]),
        "narration": (
            "As Mali's power gradually weakened, another great empire rose along the Niger River. Songhai. "
            "Its capital, Gao, developed into an important center of political authority and commerce. "
            "Under the military leader Sonni Ali, Songhai expanded its influence, taking control of major trading cities, including Timbuktu. "
            "But the empire reached another level under Askia Muhammad, who came to power in 1493. "
            "He strengthened the administration, expanded territorial control and supported Islamic scholarship. "
            "Timbuktu flourished as a center of learning, while Gao remained a major political center."
        ),
        "shots": [
            c("sonni", Q("Sonni Ali expanded Songhai along the Niger River.", "1464–1492", mood="dark")),
            c("askia", P("askia_tomb", "Tomb of Askia, Gao", "monumental Sahelian mud-brick architecture", move="in")),
            c("learning", P("sankore", "Scholarship Under Askia Muhammad", "Timbuktu and Gao flourished", move="right")),
        ],
    },
    {
        **M(SONGHAI_MAP, ["Mali", "Niger"], CRIMSON, date="1591 · BATTLE OF TONDIBI",
            routes=[{"cue": "moroccan", "path": [[-7.99, 31.63], [-4.0, 24.0], [-0.5, 17.0]], "label": "Moroccan expedition, 1591"}]),
        "narration": (
            "Songhai controlled important sections of the trans-Saharan trading system. "
            "Its influence extended across much of the western Sahel. "
            "However, the empire faced internal political struggles. "
            "In 1591, a Moroccan invasion crossed the Sahara and defeated Songhai forces at the Battle of Tondibi. "
            "The invasion involved the use of firearms and contributed to the collapse of the empire's centralized power. "
            "Songhai's decline marked a major turning point in the history of the great medieval West African empires. "
            "Yet West Africa was only one part of the continent's story."
        ),
        "shots": [
            c("internal", P("askia_tomb", "Gao, Capital of Songhai", "political fractures before 1591", move="out")),
            c("moroccan", M(SONGHAI_MAP, ["Mali", "Niger", "Morocco"], CRIMSON, routes=[{"at": 0.1, "path": [[-7.99, 31.63], [-4.0, 24.0], [-0.5, 17.0]], "label": "Moroccan expedition, 1591"}])),
            c("tondibi", Q("1591: Moroccan forces with firearms defeated Songhai at Tondibi.", "c. 1464–1591", mood="dark")),
            c("yet", M(KONGO_MAP, ["Dem. Rep. Congo", "Angola"], ROYAL_BLUE, label="MEANWHILE, IN CENTRAL AFRICA...")),
        ],
    },

    # =========================================================================
    # CHAPTER 7 — THE KINGDOM OF KONGO
    # =========================================================================
    T("CHAPTER 7 · THE KINGDOM OF KONGO"),
    {
        **M(KONGO_MAP, ["Dem. Rep. Congo", "Angola"], ROYAL_BLUE, date="14TH–17TH C. CE", label="THE KINGDOM OF KONGO",
            markers=[{"cue": "mbanza", "pos": [14.25, -6.27], "label": "Mbanza Kongo"}]),
        "narration": (
            "In Central Africa, another powerful state developed around the Congo River basin. The Kingdom of Kongo. "
            "Its political center was Mbanza Kongo, a royal city that governed a network of provinces and communities. "
            "The kingdom had its own system of rulers, officials, regional authorities and specialized craftspeople. "
            "Its economy included agriculture, trade, metalworking and the production of textiles and other valuable goods."
        ),
        "shots": [
            c("mbanza", Q("Mbanza Kongo governed a structured network of provinces.", "Central Africa · 14th century onward", mood="dark")),
            c("royal", P("mbanza_kongo", "Mbanza Kongo", "historical European view of the Kongo capital", old=True, move="in")),
            c("economy", M(KONGO_MAP, ["Dem. Rep. Congo", "Angola"], ROYAL_BLUE, label="AGRICULTURE · IRON · TEXTILES")),
        ],
    },
    {
        **M(KONGO_ATL, ["Portugal", "Dem. Rep. Congo", "Angola"], ROYAL_BLUE, date="1483–1540s",
            routes=[{"cue": "portuguese", "path": [[-9.14, 38.72], [-17.4, 14.7], [12.3, -6.0]], "label": "Portuguese arrival, 1483"}]),
        "narration": (
            "In 1483, Portuguese sailors reached the mouth of the Congo River and established contact with the kingdom. "
            "Relations initially involved diplomacy, trade and religious exchange. "
            "In 1491, King Nzinga a Nkuwu was baptized and took the Christian name João the First. "
            "His successor, Afonso the First, became particularly important in the kingdom's relationship with Portugal. "
            "Afonso adopted Christianity and sought to use diplomatic and religious connections to strengthen his state. "
            "However, relations between Kongo and Portugal became increasingly unequal and deeply affected by the expanding Atlantic slave trade. "
            "Kongo rulers attempted to resist abuses and maintain political control, but external pressure, internal disputes and conflict contributed to the kingdom's later difficulties. "
            "The story of Kongo reminds us that African rulers were not simply passive observers of European expansion. They negotiated, adapted, resisted and pursued their own political interests."
        ),
        "shots": [
            c("baptized", Q("King Afonso I corresponded directly with Lisbon on diplomacy and trade.", "Early 16th century", mood="dark")),
            c("afonso", M(KONGO_ATL, ["Portugal", "Dem. Rep. Congo", "Angola"], ROYAL_BLUE, label="DIPLOMACY BETWEEN KONGO & PORTUGAL")),
            c("unequal", P("mbanza_kongo", "Diplomacy & Tension", "resisting abuses of the Atlantic trade", old=True, move="out")),
            c("resist", Q("Kongo rulers sought to resist abuses and defend political sovereignty.", "16th–17th centuries", mood="dark")),
            c("negotiated", M(KONGO_MAP, ["Dem. Rep. Congo", "Angola"], ROYAL_BLUE, label="AFRICAN AGENCY & DIPLOMACY")),
        ],
    },

    # =========================================================================
    # CHAPTER 8 — THE KINGDOM OF BENIN
    # =========================================================================
    T("CHAPTER 8 · THE KINGDOM OF BENIN"),
    {
        **M(BENIN_MAP, ["Nigeria"], BRONZE, date="C. 900–1897 CE", label="KINGDOM OF BENIN · MODERN NIGERIA",
            markers=[{"cue": "oba", "pos": [5.62, 6.34], "label": "Benin City"}]),
        "narration": (
            "On the coast of present-day Nigeria, the Edo Kingdom of Benin developed a remarkable political and artistic tradition. "
            "Its history is associated with a long line of rulers known as the Obas. "
            "Benin City became a major political and cultural center. "
            "The kingdom developed sophisticated palace institutions and specialized hereditary guilds of artists and craftspeople."
        ),
        "shots": [
            c("obas", Q("The Obas of Benin governed from a highly organized royal palace.", "c. 900 CE onward · Edo traditions", mood="dark")),
            c("palace", P("benin_bronze", "Edo Brass Plaque", "16th century CE, Benin, Nigeria", move="in", fit="contain")),
        ],
    },
    {
        **P("benin_warriors", "Cast Brass Reliefs", "recording royal court, guilds and history", move="out", fit="contain"),
        "date": "15TH–19TH C. CE",
        "narration": (
            "Among their most famous creations were cast brass plaques, sculptures and ivory carvings. "
            "These artworks recorded royal ceremonies, important figures, military events and the authority of the monarchy. "
            "They were not simply decorations. They were also historical and political statements. "
            "Benin maintained commercial and diplomatic relationships with European traders from the fifteenth century onward. "
            "However, these relationships changed dramatically during the nineteenth century. "
            "In 1897, British forces invaded Benin City, removed the Oba from power and looted thousands of royal objects. "
            "Many of these works became known internationally as the Benin Bronzes. "
            "They remain important not only as extraordinary works of African art, but also as evidence of colonial violence and the displacement of cultural heritage."
        ),
        "shots": [
            c("statements", Q("The Benin Bronzes were historical records of royal authority and court life.", "Edo Kingdom · Modern Nigeria", mood="dark")),
            c("european", M(BENIN_MAP, ["Nigeria"], BRONZE, label="COMMERCIAL & DIPLOMATIC CONTACT")),
            c("1897", M(BENIN_MAP, ["Nigeria"], CRIMSON, label="1897 · BRITISH INVASION OF BENIN CITY")),
            c("bronzes", P("benin_bronze", "The Benin Bronzes", "cultural heritage dispersed across Europe", move="in", fit="contain")),
        ],
    },

    # =========================================================================
    # CHAPTER 9 — GREAT ZIMBABWE
    # =========================================================================
    T("CHAPTER 9 · GREAT ZIMBABWE"),
    {
        **M(ZIM_MAP, ["Zimbabwe"], EMERALD, date="C. 1100–1450 CE", label="GREAT ZIMBABWE",
            markers=[{"cue": "stone", "pos": [30.93, -20.27], "label": "Great Zimbabwe"}],
            routes=[{"cue": "indian", "path": [[30.93, -20.27], [34.7, -20.1], [40.0, -16.0]], "label": "to Indian Ocean ports"}]),
        "narration": (
            "Far to the south, on the Zimbabwean plateau, an extraordinary city was built from stone. Great Zimbabwe. "
            "Constructed and expanded between approximately the eleventh and fifteenth centuries, it became a major center of political power, agriculture and trade. "
            "Its massive stone walls were built without mortar. "
            "The Great Enclosure, the Hill Complex and the surrounding settlement areas reveal the scale and complexity of the society that created it. "
            "Great Zimbabwe was not an isolated settlement. "
            "Archaeological discoveries include imported glass beads and Chinese porcelain, as well as evidence of connections with coastal trading networks. "
            "Gold and ivory moved through regional commercial systems linking the interior with Indian Ocean markets."
        ),
        "shots": [
            c("constructed", P("great_zimbabwe_aerial", "Great Zimbabwe Aerial View", "c. 1100–1450 CE", move="in")),
            c("mortar", P("great_zimbabwe_wall", "The Great Enclosure", "dry-stone granite walls built without mortar", move="left")),
            c("porcelain", Q("Glass beads and Chinese porcelain show links to Indian Ocean trade.", "Archaeological discoveries", mood="dark")),
            c("indian", M(ZIM_MAP, ["Zimbabwe", "Mozambique"], EMERALD, routes=[{"at": 0.1, "path": [[30.93, -20.27], [34.7, -20.1], [40.0, -16.0]], "label": "to Indian Ocean ports"}])),
        ],
    },
    {
        **Q("Built by ancestors of the Shona people — confirmed by archaeology.", "Great Zimbabwe · c. 1100–1450", mood="dark"),
        "date": "ARCHAEOLOGICAL PROOF",
        "narration": (
            "The city was built by ancestors of the Shona people. "
            "Its ruins stand as one of the most significant architectural achievements in precolonial sub-Saharan Africa. "
            "Great Zimbabwe's history also carries a lesson about historical interpretation. "
            "For a long time, some European writers refused to accept that Africans had built such monumental architecture. "
            "Archaeological research has firmly established its African origins. "
            "Its stone walls remain silent witnesses to a sophisticated society."
        ),
        "shots": [
            c("european", P("great_zimbabwe_wall", "African Origins Established", "Shona stone architecture", move="out")),
            c("walls", P("great_zimbabwe_aerial", "A Sophisticated Society", "southern African plateau", move="right")),
        ],
    },

    # =========================================================================
    # CHAPTER 10 — THE ASANTE KINGDOM
    # =========================================================================
    T("CHAPTER 10 · THE ASANTE KINGDOM"),
    {
        **M(ASANTE_MAP, ["Ghana"], GOLD, date="C. 1700–1900 CE", label="THE ASANTE KINGDOM",
            markers=[{"cue": "osei", "pos": [-1.62, 6.69], "label": "Kumasi"}]),
        "narration": (
            "In the forest regions of present-day Ghana, another major political power emerged. The Asante Kingdom. "
            "Its rise is associated with Osei Tutu, who helped unite Akan states around the beginning of the eighteenth century. "
            "One of the most important symbols of this political union was the Golden Stool. "
            "According to Asante tradition, the Golden Stool descended from the sky through the spiritual authority of the priest Okomfo Anokye. "
            "It became a symbol of the collective soul, unity and sovereignty of the Asante people."
        ),
        "shots": [
            c("osei", Q("Osei Tutu united Akan states around the early eighteenth century.", "Asante Kingdom · Kumasi", mood="dark")),
            c("golden", P("asante_stool", "The Golden Stool", "photograph, Kumasi, 1935", old=True, fit="contain")),
            c("soul", Q("The Golden Stool represents the unity and sovereignty of the Asante people.", "Asante tradition · Osei Tutu & Okomfo Anokye", mood="dark")),
        ],
    },
    {
        **P("asante_gold", "Akan Gold Weights", "symbols of Asante commerce and craftsmanship", move="in"),
        "date": "18TH–19TH C. CE",
        "narration": (
            "The kingdom's political organization, military power and wealth were closely connected to regional trade, especially gold. "
            "Asante developed a powerful state with a network of chiefs and a central monarchy. "
            "Its history also included major conflicts with British imperial expansion during the nineteenth century. "
            "Despite colonial conquest, Asante political and cultural institutions continued to shape the region. "
            "The Golden Stool remains a powerful symbol of Asante identity."
        ),
        "shots": [
            c("conflicts", M(ASANTE_MAP, ["Ghana"], CRIMSON, label="RESISTED BRITISH EXPANSION IN THE 19TH C.")),
            c("symbol", P("asante_stool", "Enduring Institutions", "Asante cultural continuity", old=True, fit="contain")),
        ],
    },

    # =========================================================================
    # CHAPTER 11 — THE TRANSFORMATION OF AFRICA
    # =========================================================================
    T("CHAPTER 11 · COLONIAL TRANSFORMATION"),
    {
        **M(AFRICA_ALL, ["Morocco", "Egypt", "Mali", "Nigeria", "Dem. Rep. Congo", "Zimbabwe", "South Africa"], SLATE, date="19TH CENTURY", label="THE SCRAMBLE FOR AFRICA"),
        "narration": (
            "By the nineteenth century, the political and economic conditions of Africa were changing dramatically. "
            "For centuries, African societies had participated in complex regional and international trading systems. "
            "But the expansion of the Atlantic slave trade had already inflicted immense human and social damage on many communities. "
            "European colonial ambitions intensified during the nineteenth century. "
            "Industrial expansion, competition for resources, strategic interests and imperial rivalry all contributed to a growing European presence."
        ),
        "shots": [
            c("trade", P("sahara_caravan", "Regional & International Trade", "centuries of commercial networks", move="left")),
            c("ambitions", P("berlin_1884", "The Berlin Conference", "1884–1885", old=True, move="in")),
        ],
    },
    {
        **P("berlin_1884", "Berlin Conference, 1884–1885", "African leaders were excluded", old=True, move="out"),
        "date": "1884–1896",
        "narration": (
            "In 1884 and 1885, representatives of European powers met at the Berlin Conference. "
            "African rulers and representatives were excluded from these negotiations. "
            "The conference established rules for European claims and competition over African territories. "
            "It did not instantly create every modern national border, and conquest took place over many years. "
            "African societies resisted this expansion in different ways. "
            "Some fought military campaigns. Others used diplomacy, alliances and political negotiation. "
            "The Ethiopian Empire famously defeated Italian forces at the Battle of Adwa in 1896, preserving its independence during the period when much of Africa was being colonized. "
            "By the early twentieth century, most of the continent had come under European colonial rule, although Ethiopia and Liberia retained their independence. "
            "The political map of Africa had been transformed. But its older histories, traditions and identities did not disappear."
        ),
        "shots": [
            c("rules", Q("Berlin Conference (1884–1885) set rules for claims; borders were imposed over decades.", "Historical distinction", mood="dark")),
            c("resisted", M(AFRICA_ALL, ["Ethiopia", "Ghana", "Nigeria", "Sudan"], SLATE, label="RESISTANCE & DIPLOMACY ACROSS AFRICA")),
            c("ethiopian", P("adwa", "Battle of Adwa, 1896", "Ethiopian painting commemorating victory over Italy", move="in")),
            c("adwa", M(ADWA_MAP, ["Ethiopia"], EMERALD, markers=[{"at": 0.2, "pos": [38.9, 14.17], "label": "Adwa (1896)"}], label="ETHIOPIA PRESERVED INDEPENDENCE")),
            c("liberia", M(AFRICA_ALL, ["Ethiopia", "Liberia"], EMERALD, label="SOVEREIGN IN THE EARLY 20TH CENTURY")),
        ],
    },

    # =========================================================================
    # CHAPTER 12 — THE LEGACY OF THE EMPIRES
    # =========================================================================
    T("CHAPTER 12 · THE LEGACY OF THE EMPIRES"),
    {
        **P("meroe", "Monuments of Kush", "ancient Nubian pyramids", move="in"),
        "date": "ENDURING LEGACY",
        "narration": (
            "Today, the monuments of Kush, the stelae of Aksum, the manuscripts of Timbuktu, the artistic traditions of Benin and the stone walls of Great Zimbabwe continue to tell their stories. "
            "The history of Africa was never a single story. "
            "It was a collection of civilizations, languages, kingdoms, empires and communities, each with its own achievements, conflicts and transformations. "
            "Some rose through trade. Some expanded through conquest. Some flourished through scholarship, craftsmanship and diplomacy. "
            "Others left behind architectural achievements that continue to challenge our understanding of the ancient and medieval world."
        ),
        "shots": [
            c("stelae", P("aksum_stela", "Stelae of Aksum", "Ethiopia", move="out")),
            c("manuscripts", P("timbuktu_manuscript", "Timbuktu Manuscripts", "Mali", move="in")),
            c("benin", P("benin_bronze", "Benin Brass Art", "Nigeria", move="in", fit="contain")),
            c("zimbabwe", P("great_zimbabwe_aerial", "Great Zimbabwe", "Zimbabwe", move="left")),
        ],
    },
    {
        **Q("Africa was never without history. It was never without power. And it was never without civilization.", "Empires of Africa", mood="dark"),
        "date": "EMPIRES OF AFRICA",
        "narration": (
            "Their histories deserve to be studied not as footnotes to someone else's civilization, but as an essential part of world history. "
            "Because Africa was never without history. It was never without power. And it was never without civilization. "
            "This was Africa before colonization. And this is only the beginning. "
            "Empires of Africa. History is written across centuries. We are here to uncover it."
        ),
        "shots": [
            c("this", P("africa_npp", "EMPIRES OF AFRICA", "History is written across centuries.", move="out")),
            c("empires", T("EMPIRES OF AFRICA · EPISODE 001", hold=4)),
        ],
    },
]

out_path = "episode/ep001.json"
with open(out_path, "w", encoding="utf-8") as f:
    json.dump({**meta, "scenes": scenes}, f, ensure_ascii=False, indent=1)

total_words = sum(len((s.get("narration") or "").split()) for s in scenes)
print(f"Wrote {out_path}: {len(scenes)} scenes, {total_words} words (~{total_words / 135:.1f} min at 135 wpm)")
