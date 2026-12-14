"""Word-exact timings from any voice-over (so captions and cuts land on the real words).
  python scripts/stt_words.py voice.wav words.json"""
import json, sys
from faster_whisper import WhisperModel
m = WhisperModel("base.en", device="cpu", compute_type="int8")
import soundfile as sf
audio, _sr = sf.read(sys.argv[1], dtype="float32")
segs, _ = m.transcribe(audio, word_timestamps=True, language="en", vad_filter=False, beam_size=5)
words = [{"w": w.word.strip(), "start": round(w.start, 3), "end": round(w.end, 3)} for s in segs for w in s.words]
json.dump(words, open(sys.argv[2], "w"))
print(len(words), "words;", words[:3], "...", words[-2:])
