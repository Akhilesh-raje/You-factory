"""
Hindi text -> how it should be SPOKEN, for any TTS engine (numbers, years, ordinals, units, money, %).
  from hindi_norm import speak_hi
  speak_hi("1825 में 18 किमी दूर, 3.5% और ₹200 करोड़, 18वीं सदी")
  -> "अठारह सौ पच्चीस में अठारह किलोमीटर दूर, तीन दशमलव पाँच प्रतिशत और दो सौ रुपये करोड़ ..."
Captions keep the digits; only the voice gets the words.
"""
import re

_H = ("शून्य एक दो तीन चार पाँच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस बीस इक्कीस "
      "बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस तीस इकतीस बत्तीस तैंतीस चौंतीस पैंतीस छत्तीस सैंतीस "
      "अड़तीस उनतालीस चालीस इकतालीस बयालीस तैंतालीस चवालीस पैंतालीस छियालीस सैंतालीस अड़तालीस उनचास पचास इक्यावन "
      "बावन तिरपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ साठ इकसठ बासठ तिरसठ चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर "
      "सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर पचहत्तर छिहत्तर सतहत्तर अठहत्तर उन्यासी अस्सी इक्यासी बयासी तिरासी "
      "चौरासी पचासी छियासी सत्तासी अट्ठासी नवासी नब्बे इक्यानवे बानवे तिरानवे चौरानवे पचानवे छियानवे सत्तानवे "
      "अट्ठानवे निन्यानवे").split()
assert len(_H) == 100
_DEV_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_ORD = {1: "पहली", 2: "दूसरी", 3: "तीसरी", 4: "चौथी", 6: "छठी"}
UNITS = [  # (pattern after a number, spoken)
    (r"किमी\.?|km|KM|Km", "किलोमीटर"), (r"मी\.?(?![ऀ-ॿ])|m(?![a-zA-Z])", "मीटर"), (r"kg|किग्रा\.?", "किलो"),
    (r"km²|sq\.? ?km|वर्ग किमी", "वर्ग किलोमीटर"), (r"°C", "डिग्री सेल्सियस"), (r"%", "प्रतिशत"),
    (r"ft|फीट", "फ़ीट"), (r"cm|सेमी", "सेंटीमीटर"), (r"mm|मिमी", "मिलीमीटर"),
]
ABBR = {"ई.पू.": "ईसा पूर्व", "ई.": "ईस्वी", "डॉ.": "डॉक्टर", "AD": "ईस्वी", "BC": "ईसा पूर्व", "BCE": "ईसा पूर्व", "CE": "ईस्वी",
        "UNESCO": "यूनेस्को", "ISRO": "इसरो", "UN": "यू एन", "LOC": "एल ओ सी", "LAC": "एल ए सी", "UT": "केंद्र शासित प्रदेश"}


def number(n: int) -> str:
    if n < 100:
        return _H[n]
    for size, word in ((10**7, "करोड़"), (10**5, "लाख"), (1000, "हज़ार"), (100, "सौ")):
        if n >= size:
            head, rest = divmod(n, size)
            return (number(head) + " " + word + (" " + number(rest) if rest else "")).strip()
    return str(n)


def year(n: int) -> str:
    if 1100 <= n <= 1999:
        return _H[n // 100] + " सौ" + (" " + _H[n % 100] if n % 100 else "")
    return number(n)


def ordinal(n: int, fem=True) -> str:
    if n in _ORD:
        w = _ORD[n]
        return w if fem else w[:-1] + "ा"
    return number(n) + ("वीं" if fem else "वां")


def _num_text(raw: str, as_year_ok=True) -> str:
    if "." in raw:
        a, b = raw.replace(",", "").split(".", 1)
        return number(int(a or 0)) + " दशमलव " + " ".join(_H[int(d)] for d in b)
    v = int(raw.replace(",", ""))
    if as_year_ok and "," not in raw and len(raw) == 4 and 1000 <= v <= 2099:
        return year(v)
    return number(v) if v < 10**12 else raw


def speak_hi(text: str) -> str:
    t = text.translate(_DEV_DIGITS)
    t = re.sub(r"(\d)\s*[-–]\s*(\d)", r"\1 से \2", t)                                      # 1857-58 -> 1857 से 58
    t = re.sub(r"(\d{4})(?:'?s|\s?के दशक)", lambda m: year(int(m.group(1))) + " के दशक", t)  # 1990s
    t = re.sub(r"(\d+)\s*(वीं|वां|वें|वा|th|st|nd|rd)\b", lambda m: ordinal(int(m.group(1)), m.group(2) in ("वीं",)), t)
    t = re.sub(r"₹\s*([\d,]+(?:\.\d+)?)(\s*(?:करोड़|लाख|हज़ार|हजार|अरब))?",
               lambda m: _num_text(m.group(1), False) + (m.group(2) or "") + " रुपये", t)
    t = re.sub(r"\$\s*([\d,]+(?:\.\d+)?)", lambda m: _num_text(m.group(1), False) + " डॉलर", t)
    for pat, word in UNITS:
        t = re.sub(r"([\d,]+(?:\.\d+)?)\s*(?:" + pat + r")", lambda m, w=word: _num_text(m.group(1), False) + " " + w, t)
    t = re.sub(r"(?<![\w.])\d{1,3}(?:,\d{2,3})+(?:\.\d+)?|(?<![\w.])\d+(?:\.\d+)?", lambda m: _num_text(m.group(0)), t)
    t = re.sub(r"(?<![\u0900-\u097F])किमी\.?(?![\u0900-\u097F])", "किलोमीटर", t)
    for k, v in ABBR.items():
        t = re.sub(r"(?<![\wऀ-ॿ])" + re.escape(k) + r"(?![\wऀ-ॿ])", v, t)
    return re.sub(r"\s{2,}", " ", t).strip()


if __name__ == "__main__":
    for s in ("1825 में 18 किमी दूर, 3.5% और ₹200 करोड़", "18वीं सदी में 1,20,000 लोग", "१९४७ के बाद 22 km", "1990s में 1857-58 की बात", "2.5 लाख वर्ग किमी"):
        print(s, "->", speak_hi(s))
