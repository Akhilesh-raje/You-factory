"""
Voice lab: the same text through free open-source voice engines, to compare naturalness by ear.
  python scripts/voice_lab.py <engine> <out_dir>
engines:
  chatterbox  Resemble AI Chatterbox Multilingual (MIT): emotion-exaggeration control; it imitates a
              short reference clip - we use our own Kokoro voice as the reference (no one's real voice)
  parler      AI4Bharat Indic Parler-TTS (Hindi) and Parler-TTS mini (English kids voice):
              the voice is described in words
Each engine runs in its own virtualenv (their dependencies conflict).
"""
import os, sys, pathlib, subprocess

HINDI = ("राजस्थान के जैसलमेर से बस 18 किलोमीटर दूर एक गांव है... कुलधरा। कहा जाता है कि 1825 की एक रात यहां के "
         "हज़ारों लोग अचानक गायब हो गए। लेकिन सच क्या है? सोचिए ज़रा... कोई अपना घर, अपने खेत, अपना सब कुछ एक ही रात में "
         "क्यों छोड़ देगा? चलिए, आज इस राज़ की परतें खोलते हैं।")
KIDS = ("Hello friends! It's me, Polo, and this is Mini Polo! Today, we are going to learn the letter A! "
        "What starts with A? A big, red, juicy apple! Can you say it with me? Apple! Yay, great job!")

# number-heavy test (raw digits on purpose): the voice gets them as spoken Hindi via hindi_norm
HINDI_NUM = ("राजस्थान के जैसलमेर से बस 18 किमी दूर एक गांव है... कुलधरा। कहा जाता है कि 1825 की एक रात यहां के "
             "करीब 1,500 लोग अचानक गायब हो गए। 84 गांव, एक ही रात में खाली! लेकिन सच क्या है? सोचिए ज़रा... 19वीं सदी में "
             "कोई अपना घर, अपने खेत, अपना सब कुछ क्यों छोड़ देगा? आज, लगभग 200 साल बाद, यहां हर साल 2.5 लाख से ज़्यादा "
             "लोग आते हैं। चलिए, इस राज़ की परतें खोलते हैं।")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from hindi_norm import speak_hi  # noqa: E402
if os.environ.get("LAB_ONLY") == "hindi":
    HINDI = speak_hi(HINDI_NUM)
    print("spoken text:", HINDI, flush=True)
engine, out = sys.argv[1], pathlib.Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)


def save(wav, sr, name):
    import soundfile as sf
    p = out / f"{name}.wav"
    sf.write(p, wav, sr)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(p), "-b:a", "128k", str(out / f"{name}.mp3")], check=True)
    p.unlink()
    print("wrote", name, flush=True)


if engine == "chatterbox":
    import torch, torchaudio as ta
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS
    torch.set_num_threads(os.cpu_count() or 4)
    m = ChatterboxMultilingualTTS.from_pretrained(device="cpu")
    jobs = (("hi", HINDI, os.environ.get("REF_HI"), "hindi"), ("en", KIDS, os.environ.get("REF_EN"), "kids"))
    if os.environ.get("LAB_ONLY") == "hindi":
        jobs = (("hi", HINDI, os.environ.get("REF_HI"), "hindi-numbers"),)
    for lang, text, ref, tag in jobs:
        for ex, cfg in ((0.55, 0.5), (0.8, 0.35)):
            parts = []
            for chunk in [c.strip() for c in text.replace("? ", "?|").replace("। ", "।|").replace("! ", "!|").split("|") if c.strip()]:
                w = m.generate(chunk, language_id=lang, audio_prompt_path=ref, exaggeration=ex, cfg_weight=cfg)
                parts.append(w.squeeze(0).numpy()); parts.append(torch.zeros(int(m.sr * 0.18)).numpy())
            import numpy as np
            save(np.concatenate(parts), m.sr, f"lab-chatterbox-{tag}-emotion{int(ex * 100)}")

elif engine == "parler":
    import torch, numpy as np
    from parler_tts import ParlerTTSForConditionalGeneration
    from transformers import AutoTokenizer
    torch.set_num_threads(os.cpu_count() or 4)
    jobs = [("ai4bharat/indic-parler-tts", HINDI, "hindi-divya",
             "Divya speaks in a warm, expressive and engaging storytelling voice with a moderate pace and natural pauses. "
             "The recording is very clear and close-sounding, with no background noise."),
            ("ai4bharat/indic-parler-tts", HINDI, "hindi-rohit-style-female",
             "A female speaker delivers a slightly animated, curious and emotional narration at a moderate speed, with clear audio."),
            ("parler-tts/parler-tts-mini-v1.1", KIDS, "kids-young-girl",
             "A young girl speaks in a soft, sweet, high-pitched and cheerful voice, slowly and clearly, with a happy and "
             "playful tone. The recording is very clear and close-sounding.")]
    for repo, text, tag, desc in jobs:
        model = ParlerTTSForConditionalGeneration.from_pretrained(repo)
        tok = AutoTokenizer.from_pretrained(repo)
        dtok = AutoTokenizer.from_pretrained(model.config.text_encoder._name_or_path)
        parts = []
        for chunk in [c.strip() for c in text.replace("? ", "?|").replace("। ", "।|").replace("! ", "!|").split("|") if c.strip()]:
            d = dtok(desc, return_tensors="pt")
            p = tok(chunk, return_tensors="pt")
            g = model.generate(input_ids=d.input_ids, attention_mask=d.attention_mask,
                               prompt_input_ids=p.input_ids, prompt_attention_mask=p.attention_mask)
            parts.append(g.cpu().numpy().squeeze()); parts.append(np.zeros(int(model.config.sampling_rate * 0.15)))
        save(np.concatenate(parts), model.config.sampling_rate, f"lab-parler-{tag}")
