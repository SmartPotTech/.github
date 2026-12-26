# SmartPot film render runbook (render tower)

[English](#english) | [Español](#español)

## English

This runbook is for the render tower (`DESKTOP-SLO2005`: i7-9700KF, 8 cores, RTX 5060 8 GB, 24 GB RAM). It renders the
Bob macro and interior shots, the system scenes, the stills and the four extended films. Every scene, caption and
cut is already decided in the repository; the tower only runs these commands.

- Backend: **Bob on the CPU**, one lane. The Blender + OptiX bridge was measured and rejected
  ([GPU_EVALUATION.md](GPU_EVALUATION.md)); the GPU is used only to encode the videos (NVENC).
- Single source of truth for shots, durations, captions and narration: [`tools/shots.py`](tools/shots.py).
- Never edit scenes on the tower. If a shot looks wrong, report it and wait for a corrected commit.

### 1. What gets rendered

| Stage | Output | Where |
| --- | --- | --- |
| `macros` | 19 macro shots × desktop (1920×1080) and mobile (1080×1920), 24 fps | `videos/SmartPot_macro_<id>_<format>.mp4` |
| `heroes` | opening, growth and closing of each system (12 scenes) × 2 formats | frames in `build/bob/frames/` |
| `stills` | one still per macro shot and per system opening, 2560×1440 and 1440×2560, 96 spp | `renders/SmartPot_macro_<id>_<format>.jpg` |
| `films` | 4 systems × 2 formats × es/en, with captions and WebVTT subtitles | `videos/SmartPot_<code>_film_<format>_<lang>.mp4` + `.vtt` |
| `scroll` | scroll sequences of each film for the web | `web/<code>/scroll/` |
| `models` | GLB of every Bob part | `bob/models/` |
| `catalog` | `web/catalog.json` with what exists (`macros`, `film`, `subtitles`), posters and web stills | `web/catalog.json`, `web/posters/`, `web/stills/` |
| `verify` | ffprobe, black frames, subtitles and contact sheets | `build/bob/review/` |

Film lengths: SP-POT 136.2 s (19 shots), SP-NFT 128.8 s (18), SP-TWR 136.2 s (19), SP-RFT 113.0 s (16).

### 2. Install checklist (once)

Run in PowerShell. After installing, open a new terminal so `PATH` is refreshed.

| Tool | Install | Check |
| --- | --- | --- |
| Bob 1.2.1 | copy `bob.exe` to a folder in `PATH` (or set `BOB` to its full path) | `bob --version` |
| FFmpeg (full build, with NVENC) | `winget install Gyan.FFmpeg` | `ffmpeg -hide_banner -encoders \| findstr nvenc` |
| ImageMagick 7 | `winget install ImageMagick.ImageMagick` | `magick -version` |
| uv | `winget install astral-sh.uv` | `uv --version` |
| Git + Git LFS | `winget install Git.Git GitHub.GitLFS`, then `git lfs install` | `git lfs version` |
| Blender 5.3 | install in `C:\Program Files\Blender Foundation\Blender 5.3` (or set `BLENDER`) | `blender --version` |
| NVIDIA driver | current Game Ready or Studio driver | `nvidia-smi` |
| Fonts (Outfit, Geist) | `bun install` in a `SmartPot-Web` clone next to `.github`, **or** copy `outfit.ttf` and `geist.ttf` to `docs\hardware\build\bob\fonts`, **or** set `SMARTPOT_FONTS` | reported by `doctor` |

Power plan: set Windows to *High performance*, disable sleep while plugged in, and keep the tower ventilated: a full
run takes days of 100 % CPU.

### 3. Get the code

```powershell
cd C:\Users\Sebastian\SmartPotTech\.github
git pull
git lfs pull
cd docs\hardware
```

All the following commands run from `docs\hardware`.

### 4. Regenerate the system meshes (once per change of the 3D models)

The system scenes use meshes exported from the Blender models into `build\bob\systems\` (not versioned):

```powershell
& "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" -b --factory-startup -P bob/tools/export_systems.py -- pot nft tower raft
uv run --no-project --with pillow python bob/tools/make_hero_parts.py
```

### 5. Run order

```powershell
# 1) Requirements: every PENDING line prints its fix. Repeat until the last line is DONE.
python bob/tools/render_suite.py doctor

# 2) Check of every scene: composition, durations and visibility of each protagonist (a few minutes, small renders).
python bob/tools/bobkit.py check

# 3) Real speed of this machine at 1920x1080 (a few minutes). It saves the rates for the dry run.
python bob/tools/render_suite.py bench

# 4) Hours, disk and pending work with the measured rates. Nothing is rendered.
python bob/tools/render_suite.py all --dry-run

# 5) Stages, one by one (each one resumes by itself; see section 6).
python bob/tools/render_suite.py macros
python bob/tools/render_suite.py heroes
python bob/tools/render_suite.py stills
python bob/tools/render_suite.py films
python bob/tools/render_suite.py scroll
python bob/tools/render_suite.py models
python bob/tools/render_suite.py catalog
python bob/tools/render_suite.py verify

# 6) What would be uploaded to the media bucket (no upload).
python blender/publish_media.py --dry-run
```

`python bob/tools/render_suite.py all` runs steps 5 in that order in one go; running the stages one by one lets you
check each result before going on. To get a first complete film early, render one system first:

```powershell
python bob/tools/render_suite.py macros,heroes,films,verify --systems pot --formats desktop --langs es
```

Upload (only after reviewing the contact sheets, and with a Cloudflare token that has R2 Storage Edit and Cache Purge):

```powershell
$env:CLOUDFLARE_API_TOKEN = "<token>"   # never commit it or paste it in a file
python blender/publish_media.py
Remove-Item Env:CLOUDFLARE_API_TOKEN
```

Then commit the media (Git LFS) with an English imperative message that ends with `[skip deploy] #no-deploy`.

### 6. Pause, resume, power cuts

- Stop at any moment with `Ctrl+C`, or close the window. A frame counts only when its PNG is complete (it is written
  under a temporary name and renamed after Bob closes it), so a power cut never leaves a broken frame behind.
- To resume, run **the same command** again. Finished frames and stills are kept; only missing ones are rendered.
- A block of 12 frames that fails is retried (`--retries 2` by default) and then skipped; the summary lists what is
  pending and the exit code is 1. Run the stage again to retry the pending blocks.
- `build\bob\logs\suite_status.json` is rewritten after every stage; `build\bob\logs\suite.log` keeps the history.
- `--fresh` deletes and redoes the frames and stills of the selected shots (use it only after a scene changed):
  `python bob/tools/render_suite.py macros --only ph --fresh`.
- Two machines can share the frames of one build folder with `--shard 1/2` and `--shard 2/2`.

### 7. Quality settings

- Samples per pixel: each shot has its own value in `shots.py` (16 by default); stills use 96. Do not lower them for
  the final renders. `--spp` exists for tests only.
- Lanes: keep `--workers 1`. At 1920×1080, two lanes save 1-3 % and double the RAM.
- `--min-free-gb 3` (default): a lane waits while free RAM is below 3 GB.
- Bloom is sized in pixels: judge glow on 1080p frames, not on previews. One calibration frame confirms it:
  `bob eval -q --render build/bob/bloomcal.png bob/calib/bloomcal.pipe`.
- Encoder: NVENC (`h264_nvenc`, preset p7, VBR with constant quality 19, spatial and temporal AQ, High profile, `yuv420p`, `faststart`) when it works, libx264
  (`slow`, CRF 18) otherwise. Force one with `$env:SMARTPOT_ENCODER = "x264"` or `"nvenc"`.

### 8. Validation

`verify` checks every delivery: duration, black sections, subtitles and contact sheets in `build\bob\review\`. Open the
contact sheets before publishing. A manual check of one file:

```powershell
ffprobe -v error -select_streams v:0 -show_entries stream=codec_name,width,height,r_frame_rate,pix_fmt -show_entries format=duration -of compact videos/SmartPot_SP-POT_film_desktop_es.mp4
```

Expected: `h264`, 1920×1080 (desktop) or 1080×1920 (mobile), `24/1`, `yuv420p`, and the duration of section 1.

### 9. Troubleshooting

| Symptom | Fix |
| --- | --- |
| `doctor` reports missing system meshes | run section 4 |
| `doctor` reports missing fonts | see the fonts row of section 2 |
| `doctor` reports a missing texture | run the command it prints (`uv run ... bob/tools/make_textures.py`) |
| `uv cannot load pillow, fonttools and brotli` | run `uv run --no-project --with pillow --with fonttools --with brotli python bob/tools/make_film.py --list` once with internet access |
| encoding fails with NVENC | update the NVIDIA driver, or set `$env:SMARTPOT_ENCODER = "x264"` |
| the machine runs out of memory | close other programs; keep `--workers 1` |
| a shot keeps failing | send its line of `suite.log` and its pending blocks; do not edit the scene on the tower |

---

## Español

Este runbook es para la torre de render (`DESKTOP-SLO2005`: i7-9700KF, 8 núcleos, RTX 5060 8 GB, 24 GB de RAM).
Renderiza las tomas macro e interiores de Bob, las escenas de sistema, las fotos y las cuatro películas extendidas.
Cada escena, rótulo y corte ya está decidido en el repositorio; la torre solo ejecuta estos comandos.

- Backend: **Bob en la CPU**, un carril. El puente Blender + OptiX se midió y se descartó
  ([GPU_EVALUATION.md](GPU_EVALUATION.md)); la GPU solo codifica los videos (NVENC).
- Fuente única de tomas, duraciones, rótulos y narración: [`tools/shots.py`](tools/shots.py).
- Nunca edites escenas en la torre. Si una toma se ve mal, avísalo y espera un commit corregido.

### 1. Qué se renderiza

| Etapa | Resultado | Dónde |
| --- | --- | --- |
| `macros` | 19 tomas macro × escritorio (1920×1080) y móvil (1080×1920), 24 fps | `videos/SmartPot_macro_<id>_<formato>.mp4` |
| `heroes` | apertura, crecimiento y cierre de cada sistema (12 escenas) × 2 formatos | cuadros en `build/bob/frames/` |
| `stills` | una foto por toma macro y por apertura de sistema, 2560×1440 y 1440×2560, 96 spp | `renders/SmartPot_macro_<id>_<formato>.jpg` |
| `films` | 4 sistemas × 2 formatos × es/en, con rótulos y subtítulos WebVTT | `videos/SmartPot_<código>_film_<formato>_<idioma>.mp4` + `.vtt` |
| `scroll` | secuencias de scroll de cada película para la web | `web/<código>/scroll/` |
| `models` | GLB de cada pieza de Bob | `bob/models/` |
| `catalog` | `web/catalog.json` con lo que existe (`macros`, `film`, `subtitles`), pósteres y fotos para la web | `web/catalog.json`, `web/posters/`, `web/stills/` |
| `verify` | ffprobe, tramos negros, subtítulos y hojas de contacto | `build/bob/review/` |

Duración de las películas: SP-POT 136,2 s (19 tomas), SP-NFT 128,8 s (18), SP-TWR 136,2 s (19), SP-RFT 113,0 s (16).

### 2. Lista de instalación (una vez)

En PowerShell. Tras instalar, abre una terminal nueva para que se actualice el `PATH`.

| Herramienta | Instalación | Comprobación |
| --- | --- | --- |
| Bob 1.2.1 | copia `bob.exe` a una carpeta del `PATH` (o define `BOB` con su ruta completa) | `bob --version` |
| FFmpeg (completo, con NVENC) | `winget install Gyan.FFmpeg` | `ffmpeg -hide_banner -encoders \| findstr nvenc` |
| ImageMagick 7 | `winget install ImageMagick.ImageMagick` | `magick -version` |
| uv | `winget install astral-sh.uv` | `uv --version` |
| Git + Git LFS | `winget install Git.Git GitHub.GitLFS` y luego `git lfs install` | `git lfs version` |
| Blender 5.3 | instálalo en `C:\Program Files\Blender Foundation\Blender 5.3` (o define `BLENDER`) | `blender --version` |
| Controlador NVIDIA | Game Ready o Studio actual | `nvidia-smi` |
| Fuentes (Outfit, Geist) | `bun install` en un clon de `SmartPot-Web` junto a `.github`, **o** copia `outfit.ttf` y `geist.ttf` a `docs\hardware\build\bob\fonts`, **o** define `SMARTPOT_FONTS` | lo informa `doctor` |

Energía: plan de Windows en *Alto rendimiento*, sin suspensión con el equipo enchufado y la torre bien ventilada: una
corrida completa son días de CPU al 100 %.

### 3. Traer el código

```powershell
cd C:\Users\Sebastian\SmartPotTech\.github
git pull
git lfs pull
cd docs\hardware
```

Todos los comandos siguientes se ejecutan desde `docs\hardware`.

### 4. Regenerar las mallas de los sistemas (una vez por cada cambio de los modelos 3D)

Las escenas de sistema usan mallas exportadas de los modelos de Blender a `build\bob\systems\` (no se versiona):

```powershell
& "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" -b --factory-startup -P bob/tools/export_systems.py -- pot nft tower raft
uv run --no-project --with pillow python bob/tools/make_hero_parts.py
```

### 5. Orden de ejecución

```powershell
# 1) Requisitos: cada línea PENDING dice cómo arreglarla. Repite hasta que la última línea sea DONE.
python bob/tools/render_suite.py doctor

# 2) Comprobación de todas las escenas: composición, duraciones y visibilidad de cada protagonista (unos minutos, renders pequeños).
python bob/tools/bobkit.py check

# 3) Velocidad real de esta máquina a 1920x1080 (unos minutos). Guarda las tasas para el ensayo.
python bob/tools/render_suite.py bench

# 4) Horas, disco y trabajo pendiente con las tasas medidas. No renderiza nada.
python bob/tools/render_suite.py all --dry-run

# 5) Etapas, una a una (cada una se reanuda sola; ver la sección 6).
python bob/tools/render_suite.py macros
python bob/tools/render_suite.py heroes
python bob/tools/render_suite.py stills
python bob/tools/render_suite.py films
python bob/tools/render_suite.py scroll
python bob/tools/render_suite.py models
python bob/tools/render_suite.py catalog
python bob/tools/render_suite.py verify

# 6) Qué se subiría al bucket de medios (sin subir nada).
python blender/publish_media.py --dry-run
```

`python bob/tools/render_suite.py all` ejecuta el paso 5 en ese orden de una vez; ir etapa por etapa permite revisar
cada resultado antes de seguir. Para tener pronto una primera película completa, renderiza primero un sistema:

```powershell
python bob/tools/render_suite.py macros,heroes,films,verify --systems pot --formats desktop --langs es
```

Subida (solo tras revisar las hojas de contacto y con un token de Cloudflare con R2 Storage Edit y Cache Purge):

```powershell
$env:CLOUDFLARE_API_TOKEN = "<token>"   # nunca lo subas al repo ni lo pegues en un archivo
python blender/publish_media.py
Remove-Item Env:CLOUDFLARE_API_TOKEN
```

Después, commit de los medios (Git LFS) con un mensaje en inglés, imperativo, que termine en `[skip deploy] #no-deploy`.

### 6. Pausa, reanudación y cortes de luz

- Se puede detener en cualquier momento con `Ctrl+C` o cerrando la ventana. Un cuadro solo cuenta cuando su PNG está
  completo (se escribe con un nombre temporal y se renombra cuando Bob lo cierra), así que un corte de luz nunca deja
  un cuadro roto.
- Para reanudar, ejecuta **el mismo comando** otra vez. Se conservan los cuadros y fotos terminados; solo se
  renderiza lo que falta.
- Un bloque de 12 cuadros que falla se reintenta (`--retries 2` por defecto) y luego se salta; el resumen lista lo
  pendiente y el código de salida es 1. Vuelve a ejecutar la etapa para reintentar los bloques pendientes.
- `build\bob\logs\suite_status.json` se reescribe tras cada etapa; `build\bob\logs\suite.log` guarda el historial.
- `--fresh` borra y rehace los cuadros y fotos de las tomas elegidas (úsalo solo si cambió una escena):
  `python bob/tools/render_suite.py macros --only ph --fresh`.
- Dos máquinas pueden repartirse los cuadros de una misma carpeta de build con `--shard 1/2` y `--shard 2/2`.

### 7. Ajustes de calidad

- Muestras por píxel: cada toma tiene su valor en `shots.py` (16 por defecto); las fotos usan 96. No las bajes en el
  render final. `--spp` existe solo para pruebas.
- Carriles: deja `--workers 1`. A 1920×1080, dos carriles ahorran un 1-3 % y duplican la RAM.
- `--min-free-gb 3` (por defecto): un carril espera mientras la RAM libre esté por debajo de 3 GB.
- El bloom se mide en píxeles: juzga el brillo en cuadros a 1080p, no en las vistas previas. Un cuadro de calibración
  lo confirma: `bob eval -q --render build/bob/bloomcal.png bob/calib/bloomcal.pipe`.
- Codificador: NVENC (`h264_nvenc`, preset p7, VBR con calidad constante 19, AQ espacial y temporal, perfil High, `yuv420p`, `faststart`) cuando funciona; si
  no, libx264 (`slow`, CRF 18). Para forzar uno: `$env:SMARTPOT_ENCODER = "x264"` o `"nvenc"`.

### 8. Validación

`verify` revisa cada entrega: duración, tramos negros, subtítulos y hojas de contacto en `build\bob\review\`. Abre las
hojas de contacto antes de publicar. Comprobación manual de un archivo:

```powershell
ffprobe -v error -select_streams v:0 -show_entries stream=codec_name,width,height,r_frame_rate,pix_fmt -show_entries format=duration -of compact videos/SmartPot_SP-POT_film_desktop_es.mp4
```

Se espera: `h264`, 1920×1080 (escritorio) o 1080×1920 (móvil), `24/1`, `yuv420p` y la duración de la sección 1.

### 9. Problemas frecuentes

| Síntoma | Solución |
| --- | --- |
| `doctor` informa que faltan las mallas de los sistemas | ejecuta la sección 4 |
| `doctor` informa que faltan las fuentes | ver la fila de fuentes de la sección 2 |
| `doctor` informa que falta una textura | ejecuta el comando que imprime (`uv run ... bob/tools/make_textures.py`) |
| `uv cannot load pillow, fonttools and brotli` | ejecuta una vez con internet `uv run --no-project --with pillow --with fonttools --with brotli python bob/tools/make_film.py --list` |
| falla la codificación con NVENC | actualiza el controlador NVIDIA o define `$env:SMARTPOT_ENCODER = "x264"` |
| la máquina se queda sin memoria | cierra otros programas; deja `--workers 1` |
| una toma falla siempre | envía su línea de `suite.log` y sus bloques pendientes; no edites la escena en la torre |
