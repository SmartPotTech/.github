"""Fase 1: diseña candidatos de la voz de marca (Qwen3-TTS VoiceDesign).

Uso:  python scripts/design_voice.py [--lang es en] [--seeds 11 22]
Para congelar uno, copia su .wav y .txt a voice/smartpot_master_<idioma>.wav y .txt.
"""

import argparse
import pathlib

import soundfile as sf
import torch
from qwen_tts import Qwen3TTSModel

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "voice" / "design_candidates"
LANG = {"es": "Spanish", "en": "English"}
TEXT = {
    "es": "Cada sensor vigila su punto: la solución, la luz y el aire. Si algo se sale del rango ideal del cultivo, "
    "el agente responde y la bomba se enciende. Constrúyelo tú: smartpot punto app.",
    "en": "Every sensor watches its own spot: the solution, the light and the air. If anything leaves the crop's ideal "
    "range, the agent responds and the pump switches on. Build your own: smartpot dot app.",
}
ACCENT = {"es": "Neutral Latin American Spanish accent.", "en": "Neutral American English accent."}
VOICES = {
    "calido": "Adult male narrator, about 35 years old, warm medium-low baritone, calm and confident, clear diction, "
    "steady moderately brisk pace, natural documentary tone for a technology brand, close studio microphone, no music.",
    "tech": "Male voice, early thirties, clean mid-range timbre, modern and friendly tech commercial narrator, "
    "energetic but controlled, crisp articulation, brisk even pace, dry studio recording.",
    "grave": "Mature male voice, mid forties, deep resonant baritone, serene and authoritative commercial narrator, "
    "smooth, precise diction, moderate pace, dry studio recording.",
}

ap = argparse.ArgumentParser()
ap.add_argument("--lang", nargs="+", default=["es", "en"])
ap.add_argument("--seeds", nargs="+", type=int, default=[11, 22])
args = ap.parse_args()
OUT.mkdir(parents=True, exist_ok=True)
model = Qwen3TTSModel.from_pretrained(
    "Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign", device_map="cuda:0", dtype=torch.bfloat16, attn_implementation="sdpa"
)
for lang in args.lang:
    for name, desc in VOICES.items():
        for seed in args.seeds:
            torch.manual_seed(seed)
            wavs, sr = model.generate_voice_design(
                text=TEXT[lang], language=LANG[lang], instruct=desc + " " + ACCENT[lang]
            )
            path = OUT / f"{lang}_{name}_{seed}.wav"
            sf.write(path, wavs[0], sr)
            path.with_suffix(".txt").write_text(TEXT[lang], encoding="utf-8")
            print(path.name, round(len(wavs[0]) / sr, 2), "s", flush=True)
print("VRAM max GB", round(torch.cuda.max_memory_allocated() / 1e9, 2))
