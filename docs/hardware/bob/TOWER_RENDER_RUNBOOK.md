# SmartPot film render runbook (render tower)

[English](#english) | [Español](#español)

## English

This runbook is for the render tower (`DESKTOP-SLO2005`: i7-9700KF, 8 cores, RTX 5060 8 GB, 24 GB RAM). It renders the
Bob macro and interior shots, the system scenes, the stills and the four extended films. Every scene, caption and
cut is already decided in the repository; the tower only runs these commands.

- Backend: **Bob 1.2.1 on the graphics card and the CPU at once** (`--backend bob-gpu`: 2 card lanes and 1 CPU lane).
  Projected at about 13 h (11–16 h) for the whole run, against about 112 h on the CPU alone; same picture as the CPU
  with the same seed ([GPU_EVALUATION.md](GPU_EVALUATION.md)). The card also encodes the videos (NVENC).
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
| bob-gpu 1.2.1 | copy `bob-gpu-windows-x86_64.exe` of the same release next to `bob.exe` as `bob-gpu.exe` (or set `BOB_GPU`); never mix versions | `bob-gpu version`, `bob-gpu devices` (lists the RTX 5060) |
| FFmpeg (full build, with NVENC) | `winget install Gyan.FFmpeg` | `ffmpeg -hide_banner -encoders \| findstr nvenc` |
| ImageMagick 7 | `winget install ImageMagick.ImageMagick` | `magick -version` |
| uv | `winget install astral-sh.uv` | `uv --version` |
| Git + Git LFS | `winget install Git.Git GitHub.GitLFS`, then `git lfs install` | `git lfs version` |
| Blender 5.3 | install in `C:\Program Files\Blender Foundation\Blender 5.3` (or set `BLENDER`) | `blender --version` |
| NVIDIA driver | current Game Ready or Studio driver | `nvidia-smi` |
| Fonts (Outfit, Geist) | `bun install` in a `SmartPot-Web` clone next to `.github`, **or** copy `outfit.ttf` and `geist.ttf` to `docs\hardware\build\bob\fonts`, **or** set `SMARTPOT_FONTS` | reported by `doctor` |

SHA-256 of the 1.2.1 programs (`Get-FileHash <file>`): `bob-windows-x86_64.exe`
`926f51f31ba07fb42dbb9ef4cccaa80323bc0e91bfb5cbabfd94590b5611ae26`, `bob-gpu-windows-x86_64.exe`
`f94214afb78e9e6a7507dd03871da153b8182c73328f1e997e9b4e1fc025f468`.

Power plan: set Windows to *High performance*, disable sleep while plugged in, and keep the tower ventilated: a full
run keeps the card and the CPU busy for half a day or more.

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
python bob/tools/render_suite.py doctor --backend bob-gpu

# 2) The card's own test (a few minutes): it must end in PASSED. Its "how fast" lines give the card speed.
bob-gpu check 0

# 3) Check of every scene: composition, durations and visibility of each protagonist (a few minutes, small renders).
python bob/tools/bobkit.py check

# 4) Real speed of this machine at 1920x1080, card and CPU (about 20 minutes, nothing else running). It saves the rates.
python bob/tools/render_suite.py bench --backend bob-gpu

# 5) Hours, disk and pending work with the measured rates, compared with CPU only and card only. Nothing is rendered.
python bob/tools/render_suite.py all --dry-run --backend bob-gpu

# 6) Stages, one by one (each one resumes by itself; see section 6).
python bob/tools/render_suite.py macros --backend bob-gpu
python bob/tools/render_suite.py heroes --backend bob-gpu
python bob/tools/render_suite.py stills --backend bob-gpu
python bob/tools/render_suite.py films
python bob/tools/render_suite.py scroll
python bob/tools/render_suite.py models
python bob/tools/render_suite.py catalog
python bob/tools/render_suite.py verify

# 7) What would be uploaded to the media bucket (no upload).
python blender/publish_media.py --dry-run
```

`python bob/tools/render_suite.py all --backend bob-gpu` runs step 6 in that order in one go; running the stages one by
one lets you check each result before going on. Without `--backend bob-gpu` everything renders on the CPU alone (same
picture, about 8 times longer). To get a first complete film early, render one system first:

```powershell
python bob/tools/render_suite.py macros,heroes,films,verify --backend bob-gpu --systems pot --formats desktop --langs es
```

If `bob-gpu check` fails or `bob-gpu devices` does not list the card, update the NVIDIA driver and repeat; until it
passes, render with `--backend bob` (CPU only).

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
- Lanes: keep `--workers 1` (CPU) and `--gpu-lanes 2` (card). Each card lane evaluates the next frame on one core while
  the card traces, so one lane leaves the RTX 5060 idle about half the time and a second fills it; `--gpu-lanes 3`
  saves about 1 h more if `bench` shows the card below 90 % busy. Two CPU lanes save little and double the RAM.
- Memory: one Bob process takes 0.2–3.6 GB of RAM and up to about 1 GB of VRAM at 1080p, so 3 lanes fit in 24 GB of RAM
  and 8 GB of VRAM. Close games, browsers with video and other GPU programs during the run.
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
| `doctor` reports bob-gpu missing, of another version or without a card | section 2 row of bob-gpu; update the NVIDIA driver; `bob-gpu devices` must list the card |
| a card lane fails with a CUDA or out-of-memory error | close other GPU programs and run the same command again; if it repeats, `--gpu-lanes 1` |
| a shot keeps failing | send its line of `suite.log` and its pending blocks; do not edit the scene on the tower |

---

## Español

Este runbook es para la torre de render (`DESKTOP-SLO2005`: i7-9700KF, 8 núcleos, RTX 5060 8 GB, 24 GB de RAM).
Renderiza las tomas macro e interiores de Bob, las escenas de sistema, las fotos y las cuatro películas extendidas.
Cada escena, rótulo y corte ya está decidido en el repositorio; la torre solo ejecuta estos comandos.

- Motor: **Bob 1.2.1 en la tarjeta gráfica y la CPU a la vez** (`--backend bob-gpu`: 2 carriles de tarjeta y 1 de CPU).
  Proyección de unas 13 h (11–16 h) para toda la corrida, frente a unas 112 h solo con la CPU; con la misma semilla da la
  misma imagen que la CPU ([GPU_EVALUATION.md](GPU_EVALUATION.md)). La tarjeta también codifica los videos (NVENC).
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
| bob-gpu 1.2.1 | copia `bob-gpu-windows-x86_64.exe` de la misma versión junto a `bob.exe` como `bob-gpu.exe` (o define `BOB_GPU`); nunca mezcles versiones | `bob-gpu version`, `bob-gpu devices` (muestra la RTX 5060) |
| FFmpeg (completo, con NVENC) | `winget install Gyan.FFmpeg` | `ffmpeg -hide_banner -encoders \| findstr nvenc` |
| ImageMagick 7 | `winget install ImageMagick.ImageMagick` | `magick -version` |
| uv | `winget install astral-sh.uv` | `uv --version` |
| Git + Git LFS | `winget install Git.Git GitHub.GitLFS` y luego `git lfs install` | `git lfs version` |
| Blender 5.3 | instálalo en `C:\Program Files\Blender Foundation\Blender 5.3` (o define `BLENDER`) | `blender --version` |
| Controlador NVIDIA | Game Ready o Studio actual | `nvidia-smi` |
| Fuentes (Outfit, Geist) | `bun install` en un clon de `SmartPot-Web` junto a `.github`, **o** copia `outfit.ttf` y `geist.ttf` a `docs\hardware\build\bob\fonts`, **o** define `SMARTPOT_FONTS` | lo informa `doctor` |

SHA-256 de los programas 1.2.1 (`Get-FileHash <archivo>`): `bob-windows-x86_64.exe`
`926f51f31ba07fb42dbb9ef4cccaa80323bc0e91bfb5cbabfd94590b5611ae26`, `bob-gpu-windows-x86_64.exe`
`f94214afb78e9e6a7507dd03871da153b8182c73328f1e997e9b4e1fc025f468`.

Energía: plan de Windows en *Alto rendimiento*, sin suspensión con el equipo enchufado y la torre bien ventilada: una
corrida completa mantiene ocupadas la tarjeta y la CPU medio día o más.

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
python bob/tools/render_suite.py doctor --backend bob-gpu

# 2) Prueba propia de la tarjeta (unos minutos): debe terminar en PASSED. Sus líneas "how fast" dan su velocidad.
bob-gpu check 0

# 3) Comprobación de todas las escenas: composición, duraciones y visibilidad de cada protagonista (unos minutos, renders pequeños).
python bob/tools/bobkit.py check

# 4) Velocidad real de esta máquina a 1920x1080, tarjeta y CPU (unos 20 minutos, sin nada más abierto). Guarda las tasas.
python bob/tools/render_suite.py bench --backend bob-gpu

# 5) Horas, disco y trabajo pendiente con las tasas medidas, comparado con solo CPU y solo tarjeta. No renderiza nada.
python bob/tools/render_suite.py all --dry-run --backend bob-gpu

# 6) Etapas, una a una (cada una se reanuda sola; ver la sección 6).
python bob/tools/render_suite.py macros --backend bob-gpu
python bob/tools/render_suite.py heroes --backend bob-gpu
python bob/tools/render_suite.py stills --backend bob-gpu
python bob/tools/render_suite.py films
python bob/tools/render_suite.py scroll
python bob/tools/render_suite.py models
python bob/tools/render_suite.py catalog
python bob/tools/render_suite.py verify

# 7) Qué se subiría al bucket de medios (sin subir nada).
python blender/publish_media.py --dry-run
```

`python bob/tools/render_suite.py all --backend bob-gpu` ejecuta el paso 6 en ese orden de una vez; ir etapa por etapa
permite revisar cada resultado antes de seguir. Sin `--backend bob-gpu` todo se renderiza solo con la CPU (misma imagen,
unas 8 veces más lento). Para tener pronto una primera película completa, renderiza primero un sistema:

```powershell
python bob/tools/render_suite.py macros,heroes,films,verify --backend bob-gpu --systems pot --formats desktop --langs es
```

Si `bob-gpu check` falla o `bob-gpu devices` no muestra la tarjeta, actualiza el controlador NVIDIA y repite; mientras
no pase, renderiza con `--backend bob` (solo CPU).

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
- Carriles: deja `--workers 1` (CPU) y `--gpu-lanes 2` (tarjeta). Cada carril de tarjeta evalúa el cuadro siguiente en un
  núcleo mientras la tarjeta traza, así que un carril deja la RTX 5060 ociosa cerca de la mitad del tiempo y un segundo la
  llena; `--gpu-lanes 3` ahorra cerca de 1 h más si `bench` muestra la tarjeta ocupada menos del 90 %. Dos carriles de CPU
  ahorran poco y duplican la RAM.
- Memoria: un proceso de Bob ocupa 0,2–3,6 GB de RAM y hasta cerca de 1 GB de VRAM a 1080p, así que 3 carriles caben en
  24 GB de RAM y 8 GB de VRAM. Cierra juegos, navegadores con video y otros programas de GPU durante la corrida.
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
| `doctor` informa que falta bob-gpu, que es de otra versión o que no ve la tarjeta | fila de bob-gpu de la sección 2; actualiza el controlador NVIDIA; `bob-gpu devices` debe mostrar la tarjeta |
| un carril de tarjeta falla con un error de CUDA o de memoria | cierra otros programas de GPU y repite el mismo comando; si se repite, `--gpu-lanes 1` |
| una toma falla siempre | envía su línea de `suite.log` y sus bloques pendientes; no edites la escena en la torre |
