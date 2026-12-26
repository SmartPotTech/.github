# SmartPot · Production plan / Plan de producción

[English](#english) | [Español](#español)

---

<a id="english"></a>

# English

Plan of the Bob films: ray-traced macro and interior shots of every sensor and actuator, the whole system around them,
and one extended film per system. The shots, their order, captions and narration live in
[`tools/shots.py`](tools/shots.py); each shot's design is in its card ([`SHOT_BIBLE.md`](SHOT_BIBLE.md)); the edit and
the voice are in [`SCRIPT_ES_EN.md`](SCRIPT_ES_EN.md); the tower follows
[`TOWER_RENDER_RUNBOOK.md`](TOWER_RENDER_RUNBOOK.md).

## Deliverables

| Deliverable | Count | Path |
| --- | --- | --- |
| Macro clip, no captions | 19 shots × 2 formats | `videos/SmartPot_macro_<id>_<format>.mp4` |
| Macro poster | one per clip | `web/posters/SmartPot_macro_<id>_<format>.webp` |
| Still 2560×1440 / 1440×2560 | 19 macros + 4 openings, × 2 formats | `renders/SmartPot_macro_<id>_<format>.jpg` |
| Extended film with captions | 4 systems × 2 formats × 2 languages = 16 | `videos/SmartPot_<code>_film_<format>_<lang>.mp4` |
| Subtitles (captions + narration) | one per film | `videos/SmartPot_<code>_film_<format>_<lang>.vtt` |
| Scroll sequence of each film | 4 systems × 2 formats | `web/<code>/scroll/` |
| GLB of every Bob part | one per part | `bob/models/` |
| Catalogue for the web | 1 | `web/catalog.json` (`macros` and videos of kind `film` with `subtitles`) |

Clips, stills, posters, scroll frames and models go to Git LFS (`.gitattributes`); subtitles are plain text.

## Pipeline

1. **Scenes.** One `.pipe` per shot in `scenes/micro/` (macro shots) and `scenes/hero/` (opening, growth and closing of each
   system). They reuse parts (`parts/`), shared light and water (`common/underwater.pipe`, `common/studio.pipe`),
   generated textures (`textures/`, `tools/make_textures.py`) and, for the system scenes, meshes exported from the
   Blender models (`tools/export_systems.py`, `tools/make_hero_parts.py`). `tools/bobkit.py` composes the `@use`
   fragments and passes `T0`, `MOBILE` and `DUR` (the duration in `shots.py`) to each scene.
2. **Gate.** `bobkit.py check` on every scene: watertight parts, no errors, the scene's `DUR` equals `shots.py`, and the
   protagonist (`# @hero`) visible at the start, the climax and the end in both formats.
3. **Look.** `bobkit.py preview` at three moments and both formats (960 px, 12 spp): the art director approves the shot
   or returns it with notes (section *Review loop*).
4. **Render** on the tower with `tools/render_suite.py --backend bob-gpu` (Bob 1.2.1 on the graphics card and the CPU at
   once, resumable): macros, system scenes and stills; NVENC encoding with an x264 fallback.
5. **Edit.** `tools/make_film.py` chains the shots with 0.6 s crossfades, draws the captions (Outfit and Geist, brand
   palette, a clear zone per format), adds the opening and closing cards and writes the WebVTT subtitles.
6. **Web.** `blender/make_scroll.py`, `blender/make_catalog.py`, then `blender/publish_media.py` to the media host.

## Structure

Seven acts per film. The delivery shot depends on the system; the raft has no soil sensor, pump or valve.

| Act | Shots |
| --- | --- |
| Opening | `open_<system>` (7 s): brand and system |
| Sense | `ph`, `tds`, `soil` (pot and tower), `light`, `climate` |
| Decide | `board`, `relay`, `lcd` |
| Water and chemistry | `pump`, `valve` (pot, NFT, tower), delivery (`drip`, `film`, `cascade` or `bubbles`), `phdoser`, `nutrient` |
| Air and light | `growlight`, `fan`, `humidifier` |
| Grow | `grow_<system>` (6 s) |
| Closing | `close_<system>` (6 s): smartpot.app |

| Film | Shots | Length | Film frames per format |
| --- | --- | --- | --- |
| SP-POT | 19 | 136.2 s | 3269 |
| SP-NFT | 18 | 128.8 s | 3091 |
| SP-TWR | 19 | 136.2 s | 3269 |
| SP-RFT | 16 | 113.0 s | 2712 |

Length = sum of the shots − 0.6 s × (shots − 1). Shared shots are rendered once and reused by every film.

## Render budget

| Group | Scenes | Seconds | Frames per format | Both formats |
| --- | --- | --- | --- | --- |
| Macro shots | 19 | 152 | 3648 | 7296 |
| System scenes | 12 | 76 | 1824 | 3648 |
| **Total** | **31** | **228** | **5472** | **10,944** |

Plus 46 stills at 96 spp. Projection for the tower measured on the final scenes (2026-12-26,
[`GPU_EVALUATION.md`](GPU_EVALUATION.md)): about 13 h (11–16 h) with `--backend bob-gpu` (2 card lanes and 1 CPU lane),
about 112 h on the CPU alone; the CPU averages 38 s per macro frame and 30 s per system frame, the card 7 s. Without a
bench, `render_suite.py all --dry-run` uses those figures; `render_suite.py bench --backend bob-gpu` measures the tower
and the dry-run then uses its rates. Cost target per shot: about 25 s per 1080p frame on the tower CPU. Quality comes first: a heavier shot is simplified only
when a side-by-side crop of the same frame shows no difference. `film`, `cascade` and `bubbles` stay above the target
for that reason.

## Review loop

| Step | Who | Pass condition |
| --- | --- | --- |
| Brief | art director | story beat, physics, palette, caption zone and cost of the shot written in its card |
| Build | artist of the act | `bobkit.py check` clean for the shot and its parts |
| Look | artist | previews at the start, climax and end, desktop and mobile, read one by one |
| Review | art director with the artists of the neighbouring acts | the beat reads without the caption, the physics are right, the frame is clean behind the caption, light and materials hold at 1080p, the shot hands over to the next one |
| Approve or return | art director | approved shots are frozen; returned shots get numbered notes and a new iteration |
| Card | artist | `cards/<id>.md` updated (EN and ES), then `python bob/tools/make_docs.py` |

Only approved and frozen scenes go to the tower. A change after the tower started a shot means `--fresh` for that shot.

## Quality control

- `bobkit.py check`: 0 FAIL over every scene, both formats.
- `render_suite.py doctor` ending in DONE, and `all --dry-run` read before rendering.
- `make_docs.py --check --sources`: documents up to date, every card present, every cited fact still in its source.
- `render_suite.py verify` after the render: duration ± 1 frame, 24 fps, no black sections, subtitles that match the
  captions, contact sheets in `build/bob/review/` read before publishing.
- Captions: each fits its zone (`make_film.py` refuses titles and texts that take too many lines).
- Catalogue: every path exists and is served by the media host (`publish_media.py --dry-run`).

## Risks

| Risk | Effect | Action |
| --- | --- | --- |
| A shot is heavier on the tower than measured on the laptop | The render takes longer | `bench` before the first stage; heavy shots first in the queue |
| Power cut or Ctrl+C during days of render | Lost time | Frames count only when complete (IEND); the same command resumes |
| 24 GB of RAM on the tower | A lane stops | One lane; `--min-free-gb 3` waits for free memory |
| A fact in a caption or the voice drifts from the code | Wrong claim on screen | Every fact has a source; `make_docs.py --sources` checks them |
| Dosers and the humidifier are not on the default board | May read as available features | Captions and voice say "planned design" and "physical prototype" |
| Bloom is sized in pixels | Glow looks wider in small previews | Judge glow at 1080p (`bob/calib/bloomcal.pipe`) |

---

<a id="español"></a>

# Español

Plan de las películas de Bob: tomas macro e interiores con trazado de rayos de cada sensor y actuador, el sistema
completo alrededor de ellos y una película extendida por sistema. Las tomas, su orden, rótulos y narración están en
[`tools/shots.py`](tools/shots.py); el diseño de cada toma, en su ficha ([`SHOT_BIBLE.md`](SHOT_BIBLE.md)); el montaje y
la voz, en [`SCRIPT_ES_EN.md`](SCRIPT_ES_EN.md); la torre sigue [`TOWER_RENDER_RUNBOOK.md`](TOWER_RENDER_RUNBOOK.md).

## Entregables

| Entregable | Cantidad | Ruta |
| --- | --- | --- |
| Clip macro sin rótulos | 19 tomas × 2 formatos | `videos/SmartPot_macro_<id>_<formato>.mp4` |
| Póster de la macro | uno por clip | `web/posters/SmartPot_macro_<id>_<formato>.webp` |
| Foto 2560×1440 / 1440×2560 | 19 macros + 4 aperturas, × 2 formatos | `renders/SmartPot_macro_<id>_<formato>.jpg` |
| Película extendida con rótulos | 4 sistemas × 2 formatos × 2 idiomas = 16 | `videos/SmartPot_<código>_film_<formato>_<idioma>.mp4` |
| Subtítulos (rótulos + narración) | uno por película | `videos/SmartPot_<código>_film_<formato>_<idioma>.vtt` |
| Secuencia de scroll de cada película | 4 sistemas × 2 formatos | `web/<código>/scroll/` |
| GLB de cada pieza de Bob | uno por pieza | `bob/models/` |
| Catálogo para la web | 1 | `web/catalog.json` (`macros` y videos de tipo `film` con `subtitles`) |

Clips, fotos, pósteres, cuadros de scroll y modelos van por Git LFS (`.gitattributes`); los subtítulos son texto plano.

## Flujo

1. **Escenas.** Un `.pipe` por toma en `scenes/micro/` (macros) y `scenes/hero/` (apertura, crecimiento y cierre de cada
   sistema). Reutilizan piezas (`parts/`), luz y agua comunes (`common/underwater.pipe`, `common/studio.pipe`), texturas
   generadas (`textures/`, `tools/make_textures.py`) y, en las escenas de sistema, mallas exportadas de los modelos de
   Blender (`tools/export_systems.py`, `tools/make_hero_parts.py`). `tools/bobkit.py` compone los fragmentos `@use` y
   pasa a cada escena `T0`, `MOBILE` y `DUR` (la duración de `shots.py`).
2. **Compuerta.** `bobkit.py check` sobre cada escena: piezas estancas, sin errores, el `DUR` de la escena igual al de
   `shots.py` y el protagonista (`# @hero`) visible al inicio, en el clímax y al final en los dos formatos.
3. **Mirada.** `bobkit.py preview` en tres momentos y los dos formatos (960 px, 12 spp): la dirección de arte aprueba la
   toma o la devuelve con notas (sección *Ciclo de revisión*).
4. **Render** en la torre con `tools/render_suite.py --backend bob-gpu` (Bob 1.2.1 en la tarjeta gráfica y la CPU a la
   vez, reanudable): macros, escenas de sistema y fotos; codificación NVENC con respaldo x264.
5. **Montaje.** `tools/make_film.py` encadena las tomas con fundidos de 0,6 s, dibuja los rótulos (Outfit y Geist,
   paleta de la marca, zona libre por formato), añade las tarjetas de apertura y cierre y escribe los subtítulos WebVTT.
6. **Web.** `blender/make_scroll.py`, `blender/make_catalog.py` y luego `blender/publish_media.py` hacia el servidor de
   medios.

## Estructura

Siete actos por película. La toma de riego depende del sistema; la balsa no tiene sensor de sustrato, bomba ni válvula.

| Acto | Tomas |
| --- | --- |
| Apertura | `open_<sistema>` (7 s): marca y sistema |
| Sentir | `ph`, `tds`, `soil` (maceta y torre), `light`, `climate` |
| Decidir | `board`, `relay`, `lcd` |
| Agua y química | `pump`, `valve` (maceta, NFT y torre), riego (`drip`, `film`, `cascade` o `bubbles`), `phdoser`, `nutrient` |
| Aire y luz | `growlight`, `fan`, `humidifier` |
| Crecer | `grow_<sistema>` (6 s) |
| Cierre | `close_<sistema>` (6 s): smartpot.app |

| Película | Tomas | Duración | Cuadros de película por formato |
| --- | --- | --- | --- |
| SP-POT | 19 | 136,2 s | 3269 |
| SP-NFT | 18 | 128,8 s | 3091 |
| SP-TWR | 19 | 136,2 s | 3269 |
| SP-RFT | 16 | 113,0 s | 2712 |

Duración = suma de las tomas − 0,6 s × (tomas − 1). Las tomas comunes se renderizan una vez y las reutilizan todas las
películas.

## Presupuesto de render

| Grupo | Escenas | Segundos | Cuadros por formato | Dos formatos |
| --- | --- | --- | --- | --- |
| Tomas macro | 19 | 152 | 3648 | 7296 |
| Escenas de sistema | 12 | 76 | 1824 | 3648 |
| **Total** | **31** | **228** | **5472** | **10.944** |

Más 46 fotos a 96 spp. Proyección para la torre medida con las escenas finales (2026-12-26,
[`GPU_EVALUATION.md`](GPU_EVALUATION.md)): unas 13 h (11–16 h) con `--backend bob-gpu` (2 carriles de tarjeta y 1 de CPU) y
unas 112 h solo con la CPU; la CPU promedia 38 s por cuadro macro y 30 s por cuadro de sistema, la tarjeta 7 s. Sin bench,
`render_suite.py all --dry-run` usa esas cifras; `render_suite.py bench --backend bob-gpu` mide la torre y el dry-run pasa
a usar sus tasas. Meta de costo por toma: unos 25 s por cuadro de 1080p en la CPU de la torre. La calidad va primero: una toma más pesada solo se simplifica si
un recorte del mismo cuadro, lado a lado, no muestra diferencia. Por eso `film`, `cascade` y `bubbles` quedan por
encima de la meta.

## Ciclo de revisión

| Paso | Quién | Condición para pasar |
| --- | --- | --- |
| Encargo | dirección de arte | momento del relato, física, paleta, zona de rótulos y costo de la toma escritos en su ficha |
| Construcción | artista del acto | `bobkit.py check` limpio para la toma y sus piezas |
| Mirada | artista | vistas previas al inicio, en el clímax y al final, escritorio y móvil, leídas una a una |
| Revisión | dirección de arte con los artistas de los actos vecinos | el momento se entiende sin el rótulo, la física es correcta, el cuadro está limpio detrás del rótulo, luz y materiales aguantan a 1080p y la toma entrega bien a la siguiente |
| Aprobar o devolver | dirección de arte | las tomas aprobadas se congelan; las devueltas reciben notas numeradas y otra iteración |
| Ficha | artista | `cards/<id>.md` al día (EN y ES) y luego `python bob/tools/make_docs.py` |

Solo las escenas aprobadas y congeladas van a la torre. Un cambio después de que la torre empezó una toma obliga a
`--fresh` en esa toma.

## Control de calidad

- `bobkit.py check`: 0 FAIL en todas las escenas y los dos formatos.
- `render_suite.py doctor` termina en DONE y `all --dry-run` leído antes de renderizar.
- `make_docs.py --check --sources`: documentos al día, todas las fichas presentes y cada dato citado aún en su fuente.
- `render_suite.py verify` tras el render: duración ± 1 cuadro, 24 fps, sin tramos negros, subtítulos iguales a los
  rótulos y hojas de contacto en `build/bob/review/` revisadas antes de publicar.
- Rótulos: cada uno cabe en su zona (`make_film.py` rechaza títulos y textos que ocupan demasiadas líneas).
- Catálogo: cada ruta existe y la sirve el servidor de medios (`publish_media.py --dry-run`).

## Riesgos

| Riesgo | Efecto | Acción |
| --- | --- | --- |
| Una toma pesa más en la torre que en el portátil | El render tarda más | `bench` antes de la primera etapa; las tomas pesadas primero en la cola |
| Corte de luz o Ctrl+C durante días de render | Tiempo perdido | Un cuadro solo cuenta completo (IEND); el mismo comando reanuda |
| 24 GB de RAM en la torre | Un carril se detiene | Un carril; `--min-free-gb 3` espera a que haya memoria libre |
| Un dato de un rótulo o de la voz se aleja del código | Afirmación falsa en pantalla | Cada dato tiene fuente; `make_docs.py --sources` la comprueba |
| Dosificadores y humidificador no están en la placa por defecto | Pueden parecer funciones disponibles | Rótulos y voz dicen «diseño previsto» y «prototipo físico» |
| El bloom se mide en píxeles | El brillo parece más ancho en vistas previas pequeñas | Juzgar el brillo a 1080p (`bob/calib/bloomcal.pipe`) |
