"""Mide wavs sin oírlos: tono medio (Hz), palabras por segundo, ruido de fondo y lo que entiende Whisper."""

import pathlib
import sys

import librosa
import numpy as np
from faster_whisper import WhisperModel

asr = WhisperModel("small", device="cpu", compute_type="int8", cpu_threads=3)
for p in sys.argv[1:]:
    p = pathlib.Path(p)
    y, sr = librosa.load(p, sr=16000)
    f0, _, _ = librosa.pyin(y, fmin=60, fmax=350, sr=sr)
    rms = librosa.feature.rms(y=y)[0]
    lang = "en" if p.name.startswith("en") or "_en" in p.name else "es"
    text = " ".join(s.text.strip() for s in asr.transcribe(y, language=lang)[0])
    d = len(y) / sr
    print(f"{p.name} {d:.1f}s f0={np.nanmedian(f0):.0f}±{np.nanstd(f0):.0f} wps={len(text.split())/d:.2f} "
          f"piso={20*np.log10(np.percentile(rms,5)+1e-6):.0f}dB | {text}", flush=True)
