# SmartPot · Commercial narration / Narración de los comerciales

[English](#english) | [Español](#español)

<a id="english"></a>

## English

Voice-over of the 16 commercials (four systems × desktop/mobile × Spanish/English), made locally with Qwen3-TTS.

| Path | What it holds |
|---|---|
| `voice/smartpot_master_{es,en}.wav` and `.txt` | The brand voices and their exact transcripts. Every video clones these, so do not regenerate them |
| `voice/design_candidates/` | The other voices tried |
| `scripts/write_scripts.py` | The narration text; writes `videos/<code>/script.json` |
| `scripts/render_video.py` | Synthesis, timing, loudness and muxing into `../videos` |
| `scripts/design_voice.py`, `scripts/check_voice.py` | Voice design and measurements |
| `videos/<code>/out/<lang>/` | Chosen take of each scene, `timeline.json` and `subtitles.srt` |

Requires uv, ffmpeg and, to synthesize, an NVIDIA GPU with 8 GB.

```bash
cd docs/hardware/voice
uv sync
# Put the voice back into the commercials (after reencode_ad.py). No GPU needed
uv run python scripts/render_video.py --mux
# After editing the text in write_scripts.py: redo one scene, then listen before using --mux
uv run python scripts/write_scripts.py
uv run python scripts/render_video.py --systems SP-POT --langs es --only 05_respuesta --takes 4
```

<a id="español"></a>

## Español

Locución de los 16 comerciales (cuatro sistemas × escritorio/móvil × español/inglés), hecha en local con Qwen3-TTS.

| Ruta | Qué contiene |
|---|---|
| `voice/smartpot_master_{es,en}.wav` y `.txt` | Las voces de marca y su transcripción exacta. Todos los videos las clonan: no las regeneres |
| `voice/design_candidates/` | Las otras voces probadas |
| `scripts/write_scripts.py` | El texto de la narración; escribe `videos/<código>/script.json` |
| `scripts/render_video.py` | Síntesis, tiempos, sonoridad y montaje en `../videos` |
| `scripts/design_voice.py`, `scripts/check_voice.py` | Diseño y medición de voces |
| `videos/<código>/out/<idioma>/` | Toma elegida de cada escena, `timeline.json` y `subtitles.srt` |

Requiere uv, ffmpeg y, para sintetizar, una GPU NVIDIA de 8 GB.

```bash
cd docs/hardware/voice
uv sync
# Volver a poner la voz en los comerciales (después de reencode_ad.py). No necesita GPU
uv run python scripts/render_video.py --mux
# Tras editar el texto en write_scripts.py: rehacer una escena y escucharla antes de usar --mux
uv run python scripts/write_scripts.py
uv run python scripts/render_video.py --systems SP-POT --langs es --only 05_respuesta --takes 4
```
