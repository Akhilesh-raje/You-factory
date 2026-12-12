"""
Voice auditions: the SAME script per channel through every free candidate engine. No music.
  python scripts/audition.py <engine> <outdir>
engines: kokoro | chatterbox | parler | indictts | indicspeak | judge
Each engine runs in its own virtualenv (their dependencies conflict). Every clip gets a line in
<outdir>/runs.jsonl: channel, engine, voice, seconds of audio, wall seconds, real-time factor.
"judge" transcribes every clip with Whisper and scores how well the words came through (CER/WER).
"""
import json, os, sys, time, pathlib, subprocess

OUT = pathlib.Path(sys.argv[2]); OUT.mkdir(parents=True, exist_ok=True)
ROOT = pathlib.Path(__file__).resolve().parent.parent
ENGINE = sys.argv[1]

SCRIPTS = {
    # numbers already written as words so every engine gets the same text (our normaliser does this in production)
    "hindi": ("भारत के नक्शे पर एक पतली सी पट्टी है... सिलीगुड़ी कॉरिडोर। चौड़ाई? बस बाईस किलोमीटर। और यही बाईस किलोमीटर "
              "पूरे पूर्वोत्तर भारत को बाकी देश से जोड़ते हैं। सोचिए ज़रा... अगर ये रास्ता एक दिन के लिए भी बंद हो जाए, तो क्या होगा? "
              "उन्नीस सौ सैंतालीस के बाद से, ये भारत की सबसे संवेदनशील जगहों में गिनी जाती है। लेकिन इसकी कहानी सिर्फ़ सेना की नहीं है... "
              "ये कहानी है चाय के बागानों की, व्यापार की, और करोड़ों लोगों की रोज़ की ज़िंदगी की।"),
    "geo": ("There's a strip of land in India just twenty-two kilometers wide... and the entire northeast hangs on it. "
            "Seven states. Forty-five million people. One narrow corridor. So what happens if it closes, even for a single day? "
            "That question has worried generals since nineteen forty-seven. But the real story isn't only about armies... "
            "it's about tea gardens, trade routes, and the ordinary lives that cross it every morning."),
    "kids": ("Hello friends! It's me, Polo! Do you know what starts with A? A big, red, juicy apple! "
             "Can you say it with me? Apple! Wow, great job! Now let's find something else... Look! A tiny little ant!"),
}


def chunks(text):
    import re
    parts = re.split(r"(?<=[.!?।])\s+", text.strip())
    out, cur = [], ""
    for p in parts:  # phrase groups of ~2 sentences: smoother than sentence-by-sentence
        if cur and len(cur) + len(p) > 200:
            out.append(cur); cur = p
        else:
            cur = (cur + " " + p).strip()
    if cur:
        out.append(cur)
    return out


def save(name, wav, sr, t0, channel, engine, voice):
    import numpy as np, soundfile as sf
    wav = np.asarray(wav, dtype="float32").squeeze()
    wav = wav / max(1e-6, float(abs(wav).max())) * 0.89
    p = OUT / f"{name}.wav"
    sf.write(p, wav, sr)
    secs = len(wav) / sr; wall = time.time() - t0
    with open(OUT / "runs.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"file": name, "channel": channel, "engine": engine, "voice": voice, "audio_s": round(secs, 1),
                            "wall_s": round(wall, 1), "rtf": round(wall / max(secs, 0.1), 2)}, ensure_ascii=False) + "\n")
    print(f"wrote {name}: {secs:.1f}s audio in {wall:.0f}s", flush=True)


def gap(sr, s=0.22):
    import numpy as np
    return np.zeros(int(sr * s), "float32")


if ENGINE == "kokoro":
    # through our production narration engine (phrase groups, pauses, number words), exactly as the factory voices
    jobs = [("hindi", "hf_alpha", 1.0, "hi-IN"), ("hindi", "hf_beta", 1.0, "hi-IN"), ("geo", "af_heart", 1.05, "en-US"),
            ("kids", "af_sky", 0.95, "en-US"), ("kids", "af_nicole", 0.95, "en-US"), ("kids", "af_bella", 0.95, "en-US")]
    import soundfile as sf
    (ROOT / "episode").mkdir(exist_ok=True)
    for ch, v, sp, lc in jobs:
        n = f"aud-{ch}-kokoro-{v}"
        json.dump({"title": n, "localVoice": v, "localSpeed": sp, "languageCode": lc, "scenes": [{"narration": SCRIPTS[ch]}]},
                  open(ROOT / "episode" / f"{n}.json", "w"), ensure_ascii=False)
        t0 = time.time()
        subprocess.run([sys.executable, "scripts/tts_local.py", f"episode/{n}.json"], cwd=ROOT, check=True, capture_output=True)
        wav, sr = sf.read(str(ROOT / "public" / "audio" / n / "scene-0.mp3"))
        save(n, wav, sr, t0, ch, "kokoro", v)

elif ENGINE in ("orpheus", "chatterbox_kids"):
    # Natively expressive voices only: no pitch/formant processing (that made a "sore throat" sound).
    import numpy as np
    KIDS_X = ["Hiii friends! It's me, Polo! <chuckle> Welcome to Mini Polo!",
              "Ooh, do you know what starts with A?",
              "A big... red... juicy APPLE! Wow!",
              "Can you say it with me? Apple! Yaaay, great job!",
              "Now let's find something else... Look! A tiny, tiny little ant!"]
    if ENGINE == "orpheus":
        from orpheus_cpp import OrpheusCpp
        orph = OrpheusCpp(verbose=False)
        for v in ("tara", "leah", "jess", "mia", "zoe"):
            t0 = time.time(); parts = []; sr = 24000
            for line in KIDS_X:
                out = orph.tts(line, options={"voice_id": v, "temperature": 0.7})
                if isinstance(out, tuple):
                    sr, w = out
                else:
                    w = out
                w = np.asarray(w).squeeze().astype("float32")
                if w.dtype != np.float32 or np.abs(w).max() > 2:
                    w = w / 32768.0
                parts += [w, gap(sr, 0.18)]
            save(f"aud-kids-orpheus-{v}", np.concatenate(parts), sr, t0, "kids", "orpheus", v)
    else:
        import torch
        from chatterbox.tts import ChatterboxTTS
        torch.set_num_threads(os.cpu_count() or 4)
        m = ChatterboxTTS.from_pretrained(device="cpu")
        ref = os.environ.get("REF_SKY")  # Kokoro af_sky (the voice the owner liked), natural - no pitch change
        for ex, cfg in ((0.85, 0.3), (1.1, 0.25)):
            t0 = time.time(); parts = []
            for line in KIDS_X:
                w = m.generate(line.replace("<chuckle>", "hehe!"), audio_prompt_path=ref, exaggeration=ex, cfg_weight=cfg)
                parts += [w.squeeze(0).numpy(), gap(m.sr, 0.18)]
            save(f"aud-kids-chatterbox-sky-excited{int(ex * 100)}", np.concatenate(parts), m.sr, t0, "kids", "chatterbox", f"af_sky ref, exaggeration {ex}")

elif ENGINE == "childvoice":
    # A child's voice differs from an adult's in two separate ways: higher pitch (F0) AND a shorter vocal tract
    # (formants higher). Plain pitch-shifting moves both together and sounds like a chipmunk; the WORLD vocoder
    # lets us move them independently and moderately, which sounds like a soft young girl instead.
    import numpy as np, soundfile as sf, pyworld as pw
    from scipy.interpolate import interp1d
    def childify(x, sr, f0_ratio, formant):
        x = x.astype(np.float64)
        f0, sp, ap = pw.wav2world(x, sr)
        f0 = f0 * f0_ratio
        bins = sp.shape[1]; k = np.arange(bins); src = np.clip(k / formant, 0, bins - 1)
        sp2 = interp1d(k, sp, axis=1)(src); ap2 = interp1d(k, ap, axis=1)(src)
        y = pw.synthesize(f0, np.ascontiguousarray(sp2), np.ascontiguousarray(ap2), sr)
        return y.astype("float32")
    (ROOT / "episode").mkdir(exist_ok=True)
    for v, sp_ in (("af_sky", 0.92), ("af_nicole", 0.95), ("af_bella", 0.92), ("af_kore", 0.92)):
        n = f"aud-kids-kokoro-{v}-src"
        json.dump({"title": n, "localVoice": v, "localSpeed": sp_, "languageCode": "en-US", "scenes": [{"narration": SCRIPTS["kids"]}]},
                  open(ROOT / "episode" / f"{n}.json", "w"), ensure_ascii=False)
        subprocess.run([sys.executable, "scripts/tts_local.py", f"episode/{n}.json"], cwd=ROOT, check=True, capture_output=True)
        wav, sr = sf.read(str(ROOT / "public" / "audio" / n / "scene-0.mp3"))
        if wav.ndim > 1:
            wav = wav.mean(1)
        for tag, r, fm in (("softgirl", 1.32, 1.10), ("child", 1.45, 1.17)):
            t0 = time.time()
            save(f"aud-kids-world-{v}-{tag}", childify(wav, sr, r, fm), sr, t0, "kids", "kokoro+world", f"{v}-{tag}")

elif ENGINE == "chatterbox":
    import torch, numpy as np
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS
    torch.set_num_threads(os.cpu_count() or 4)
    m = ChatterboxMultilingualTTS.from_pretrained(device="cpu")
    ref_hi = os.environ.get("REF_HI")  # our own Kokoro voice as the reference: no real person's voice
    for ch, lang, ref, ex, cfg, tag in (("hindi", "hi", ref_hi, 0.6, 0.45, "warm"), ("geo", "en", None, 0.5, 0.5, "default"),
                                        ("kids", "en", None, 0.75, 0.3, "playful")):
        t0 = time.time(); parts = []
        for c in chunks(SCRIPTS[ch]):
            w = m.generate(c, language_id=lang, audio_prompt_path=ref, exaggeration=ex, cfg_weight=cfg)
            parts += [w.squeeze(0).numpy(), gap(m.sr)]
        save(f"aud-{ch}-chatterbox-{tag}", np.concatenate(parts), m.sr, t0, ch, "chatterbox", tag)

elif ENGINE == "parler":
    import torch, numpy as np
    from parler_tts import ParlerTTSForConditionalGeneration
    from transformers import AutoTokenizer
    torch.set_num_threads(os.cpu_count() or 4)
    jobs = [("parler-tts/parler-tts-mini-v1.1", "geo", "jon",
             "Jon's voice is warm and calm, a documentary narrator speaking at a moderate pace with natural emphasis. Very clear, close recording."),
            ("parler-tts/parler-tts-mini-v1.1", "kids", "laura-cheerful",
             "Laura speaks in a cheerful, bright, high-pitched and very expressive voice, slowly and clearly, smiling as she talks. Very clear, close recording."),
            ("parler-tts/parler-tts-mini-v1.1", "kids", "young-female",
             "A young woman with a soft, sweet, high-pitched voice speaks slowly and playfully, with lots of excitement. Very clear, close recording.")]
    if os.environ.get("HF_TOKEN"):
        jobs = [("ai4bharat/indic-parler-tts", "hindi", "divya",
                 "Divya speaks in a warm, mature, expressive storytelling voice at a moderate pace with natural pauses. Very clear, close recording."),
                ("ai4bharat/indic-parler-tts", "hindi", "rohit",
                 "Rohit speaks in a warm, deep, engaging documentary voice at a moderate pace, slightly expressive. Very clear, close recording.")] + jobs
    else:
        print("Indic Parler-TTS is gated on Hugging Face: add an HF_TOKEN secret (after accepting its licence) to audition it")
    cache = {}
    for repo, ch, tag, desc in jobs:
        if repo not in cache:
            mdl = ParlerTTSForConditionalGeneration.from_pretrained(repo)
            cache = {repo: (mdl, AutoTokenizer.from_pretrained(repo), AutoTokenizer.from_pretrained(mdl.config.text_encoder._name_or_path))}
        mdl, tok, dtok = cache[repo]
        torch.manual_seed(7)
        t0 = time.time(); parts = []
        for c in chunks(SCRIPTS[ch]):
            d = dtok(desc, return_tensors="pt"); p = tok(c, return_tensors="pt")
            g = mdl.generate(input_ids=d.input_ids, attention_mask=d.attention_mask, prompt_input_ids=p.input_ids, prompt_attention_mask=p.attention_mask)
            parts += [g.cpu().numpy().squeeze(), gap(mdl.config.sampling_rate)]
        save(f"aud-{ch}-parler-{tag}", np.concatenate(parts), mdl.config.sampling_rate, t0, ch, "parler", tag)

elif ENGINE == "indictts":
    import numpy as np
    from TTS.utils.synthesizer import Synthesizer
    base = pathlib.Path(os.environ.get("INDIC_DIR", "/tmp/indictts/hi"))
    cfg = json.loads((base / "fastpitch" / "config.json").read_text())
    spk = str(base / "fastpitch" / "speakers.pth")
    cfg["speakers_file"] = spk
    if "model_args" in cfg:
        cfg["model_args"]["speakers_file"] = spk
    (base / "fastpitch" / "config.local.json").write_text(json.dumps(cfg))
    syn = Synthesizer(tts_checkpoint=str(base / "fastpitch" / "best_model.pth"), tts_config_path=str(base / "fastpitch" / "config.local.json"),
                      tts_speakers_file=spk, vocoder_checkpoint=str(base / "hifigan" / "best_model.pth"),
                      vocoder_config=str(base / "hifigan" / "config.json"), use_cuda=False)
    print("speakers:", getattr(syn.tts_model.speaker_manager, "speaker_names", None))
    for voice in ("female", "male"):
        t0 = time.time(); parts = []
        for c in chunks(SCRIPTS["hindi"]):
            parts += [np.array(syn.tts(c.replace("...", ","), speaker_name=voice), dtype="float32"), gap(syn.output_sample_rate)]
        save(f"aud-hindi-indictts-{voice}", np.concatenate(parts), syn.output_sample_rate, t0, "hindi", "indictts", voice)

elif ENGINE == "indicspeak":
    import numpy as np
    from huggingface_hub import snapshot_download
    tok = os.environ.get("HF_TOKEN")
    if not tok:
        print("Indic-Speak is gated on Hugging Face: add an HF_TOKEN secret (after accepting its licence) to audition it"); sys.exit(0)
    for repo in ("bodhan-ai/indic-speak", "bodhan-ai/indic-speak-preview-v2"):
        try:
            d = snapshot_download(repo, token=tok); break
        except Exception as e:  # noqa: BLE001
            print("could not fetch", repo, e); d = None
    if not d:
        sys.exit(0)
    sys.path.insert(0, d)
    from inference import TTS  # noqa: E402  (the model repo's own loader)
    tts = TTS(d)
    for spk in ("Kavya", "Amit"):
        t0 = time.time(); parts = []
        for c in chunks(SCRIPTS["hindi"]):
            parts += [np.asarray(tts(c, speaker=spk), dtype="float32"), gap(24000)]
        save(f"aud-hindi-indicspeak-{spk.lower()}", np.concatenate(parts), 24000, t0, "hindi", "indicspeak", spk)

elif ENGINE == "judge":
    import re, unicodedata
    from faster_whisper import WhisperModel
    m = WhisperModel("small", device="cpu", compute_type="int8")

    def norm(s):
        s = unicodedata.normalize("NFC", s.lower())
        s = re.sub(r"[^\w\s]", " ", s)
        return re.sub(r"\s+", " ", s).strip()

    def edits(a, b):
        prev = list(range(len(b) + 1))
        for i, x in enumerate(a, 1):
            cur = [i]
            for j, y in enumerate(b, 1):
                cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
            prev = cur
        return prev[-1]

    runs = [json.loads(l) for l in open(OUT / "runs.jsonl", encoding="utf-8")]
    for r in runs:
        lang = "hi" if r["channel"] == "hindi" else "en"
        segs, _ = m.transcribe(str(OUT / f"{r['file']}.wav"), language=lang, beam_size=3)
        hyp, ref = norm(" ".join(s.text for s in segs)), norm(SCRIPTS[r["channel"]])
        r["cer"] = round(edits(ref, hyp) / max(1, len(ref)), 3)
        r["wer"] = round(edits(ref.split(), hyp.split()) / max(1, len(ref.split())), 3)
        r["heard"] = hyp[:160]
        print(r["file"], "CER", r["cer"], "WER", r["wer"], flush=True)
    with open(OUT / "report.json", "w", encoding="utf-8") as f:
        json.dump(runs, f, ensure_ascii=False, indent=1)
