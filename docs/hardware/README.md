# SmartPot · Hydroponic Hardware / Hardware hidropónico

[English](#english) | [Español](#español)

---

<a id="english"></a>

# English

Four hydroponic garden designs that the SmartPot platform drives through one control unit. Each design is built from standard commercial parts and comes with a 3D model, dimensioned drawings, photorealistic renders, a technical assembly video, a commercial, and web assets for the PWA.

![The four SmartPot systems](renders/SmartPot_lineup.jpg)

| Code | System | Platform form | Crops | Drawing |
|---|---|---|---|---|
| `SP-POT` | Recirculating drip pot | `POT` | Tomato, bell pepper | [SP-HW-01](plans/SP-HW-01_SP-POT.pdf) |
| `SP-NFT` | Three-level NFT rack | `NFT` | Lettuce, spinach, basil | [SP-HW-02](plans/SP-HW-02_SP-NFT.pdf) |
| `SP-TWR` | Vertical tower | `TOWER` | Strawberry, lettuce | [SP-HW-03](plans/SP-HW-03_SP-TWR.pdf) |
| `SP-RFT` | Floating raft (DWC) | `RAFT` | Lettuce, basil | [SP-HW-04](plans/SP-HW-04_SP-RFT.pdf) |
| `SP-CTL` | Control unit (shared) | — | — | [SP-HW-05](plans/SP-HW-05_SP-CTL.pdf) |

Every system carries the same sensors and actuators as the firmware and the API: `WATER_PUMP`, `UV_LIGHT`, `FAN`, `HUMIDIFIER`, `PH_DOSER` and `NUTRIENT_DOSER`. The sensors report `temperature`, `humidity`, `atmosphere`, `brightness`, `ph` and `tds`; the pot and the tower also carry a capacitive substrate moisture probe (`soilMoisture`), which the NFT rack and the raft do not need because they grow without substrate. In the raft, the air pump runs on the `WATER_PUMP` channel.

## Contents

| Folder | What it holds |
|---|---|
| [`plans/`](plans) | A3 sheets in first-angle projection: page 1 has the general arrangement (front, top and left views with dimensions in mm, bill of materials, notes and title block) and page 2 has the assembly sequence with a commissioning checklist. Each page has a WebP preview |
| [`renders/`](renders) | Photorealistic stills (Cycles) for each system and crop, close-up details, the control unit closed and in X-ray, and the line-up |
| [`videos/`](videos) | Technical assembly videos, commercials and turntables, as MP4 with Spanish (`_es`) and English (`_en`) captions plus an animated WebP preview |
| [`web/`](web) | Assets for the web app and the admin panel (see below) |
| [`models/`](models) | Blender scenes (`.blend`) of every system, with one collection per layer |
| [`blender/`](blender) | The generator: every part, dimension and material comes from [`smartpot_hw/spec.py`](blender/smartpot_hw/spec.py) |

## Drawings

![SP-HW-02, page 1](plans/SP-HW-02_SP-NFT_p1.webp)

Sheets follow ISO 5456-2 (first angle), with dimensions in millimetres and general tolerances ISO 2768-m. Views are exact orthographic renders of the model at a standard scale (1:2, 1:5, 1:10 or 1:20). Every dimension is computed from `spec.py`, so a change to a measurement updates the model, the views and the dimension lines together.

## Videos

| Video | Purpose |
|---|---|
| `SmartPot_<code>_assembly_{es,en}.mp4` | Technical sequence: frame, reservoir, growing module, plumbing, net cups, electronics, wiring and crop, with one numbered caption per step. The key frames make up page 2 of each drawing |
| `SmartPot_<code>_ad_{es,en}.mp4` | Commercial in five shots: macro of the control unit being assembled, parts flying into place, an X-ray pass showing water, air and sensor data, lights on with the crop growing, and the end card |
| `SmartPot_<code>_<CROP>_turntable.mp4` | 360° turntable for galleries |

## Web and admin panel integration

`web/<code>/` holds everything the SolidJS app needs to show a system interactively:

| File | Use |
|---|---|
| `<code>_hardware.glb` | The system without plants, Draco-compressed, Y up, in metres. Every interactive part is a node whose glTF `extras.smartpot` carries `id`, `kind` (`actuator`, `sensor`, `controller`, `structure`), `label_es`, `label_en`, `actuators` and `telemetry` |
| `<code>_<crop>.glb` | Plants only, in the same coordinates, so the crop can be swapped without reloading the hardware |
| `spin/<crop>/NN.webp` | 24 frames of a 360° spin on a transparent background, for a lightweight viewer without WebGL |
| `manifest.json` | Parts with their actuators and telemetry fields, anchor point and bounding box in glTF coordinates, and per spin frame the normalized screen position (`x`, `y`) and visibility of each part's hotspot |

Usage notes:

- To highlight an actuator when a command runs, look up the part whose `actuators` list contains the command's `actuator` and emphasize the nodes carrying that `id`.
- To overlay live readings, map each telemetry field to the part whose `telemetry` list contains it and place the label at its `anchor` (3D) or at the frame's hotspot (spin).
- Hide hotspots whose `visible` is `false` in the current frame: those parts are behind the structure from that angle.

## Regeneration

Requirements: Blender 5.3 (CUDA or OptiX recommended), ffmpeg, ImageMagick and typst.

```bash
cd docs/hardware
# One job per Blender process; existing outputs are skipped (use --force to redo them)
python blender/render_all.py
# A second runner can share the queue: Cycles jobs (stills, web) on the CPU while the GPU renders the EEVEE videos
SMARTPOT_DEVICE=CPU SMARTPOT_THREADS=16 python blender/render_all.py --only web
# A single job
blender -b --factory-startup -P blender/build.py -- --system nft --save --stills --details --plan
blender -b --factory-startup -P blender/build.py -- --system nft --ad --video-res 1920x1080
# Sheets (after --plan, --stills and --assembly)
python blender/make_plans.py
# Re-encode a commercial (captions and preview) from its frames, without Blender
python blender/reencode_ad.py nft
```

`build/` holds the intermediate files (frames, orthographic views, sheet sources) and is not versioned. `--quick` renders a small, fast version to check a scene, and `--frames 30,120` renders only those frames of an animated mode.

---

<a id="español"></a>

# Español

Cuatro diseños de jardín hidropónico que la plataforma SmartPot maneja con una misma unidad de control. Cada diseño usa piezas comerciales estándar e incluye modelo 3D, planos acotados, renders fotorrealistas, video técnico de montaje, comercial y recursos web para la PWA.

![Los cuatro sistemas SmartPot](renders/SmartPot_lineup.jpg)

| Código | Sistema | Forma en la plataforma | Cultivos | Lámina |
|---|---|---|---|---|
| `SP-POT` | Maceta con goteo recirculante | `POT` | Tomate, pimentón | [SP-HW-01](plans/SP-HW-01_SP-POT.pdf) |
| `SP-NFT` | Rack NFT de tres niveles | `NFT` | Lechuga, espinaca, albahaca | [SP-HW-02](plans/SP-HW-02_SP-NFT.pdf) |
| `SP-TWR` | Torre vertical | `TOWER` | Fresa, lechuga | [SP-HW-03](plans/SP-HW-03_SP-TWR.pdf) |
| `SP-RFT` | Balsa flotante (DWC) | `RAFT` | Lechuga, albahaca | [SP-HW-04](plans/SP-HW-04_SP-RFT.pdf) |
| `SP-CTL` | Unidad de control (común) | — | — | [SP-HW-05](plans/SP-HW-05_SP-CTL.pdf) |

Todos los sistemas llevan los mismos sensores y actuadores que el firmware y la API: `WATER_PUMP`, `UV_LIGHT`, `FAN`, `HUMIDIFIER`, `PH_DOSER` y `NUTRIENT_DOSER`. Los sensores reportan `temperature`, `humidity`, `atmosphere`, `brightness`, `ph` y `tds`; la maceta y la torre llevan además una sonda capacitiva de humedad del sustrato (`soilMoisture`), que el rack NFT y la balsa no necesitan porque cultivan sin sustrato. En la balsa, la bomba de aire va en el canal `WATER_PUMP`.

## Contenido

| Carpeta | Qué contiene |
|---|---|
| [`plans/`](plans) | Láminas A3 en primer diedro: la hoja 1 trae la disposición general (vistas frontal, planta y lateral izquierda acotadas en mm, lista de materiales, notas y rótulo) y la hoja 2 la secuencia de montaje con la lista de puesta en marcha. Cada hoja tiene una vista previa en WebP |
| [`renders/`](renders) | Fotos fotorrealistas (Cycles) de cada sistema y cultivo, detalles de cerca, la unidad de control cerrada y en rayos X, y la foto de los cuatro sistemas |
| [`videos/`](videos) | Videos técnicos de montaje, comerciales y giros de 360°, en MP4 con subtítulos en español (`_es`) e inglés (`_en`) y una vista previa en WebP animado |
| [`web/`](web) | Recursos para la aplicación web y el panel de administración (ver abajo) |
| [`models/`](models) | Escenas de Blender (`.blend`) de cada sistema, con una colección por capa |
| [`blender/`](blender) | El generador: cada pieza, medida y material sale de [`smartpot_hw/spec.py`](blender/smartpot_hw/spec.py) |

## Planos

![SP-HW-02, hoja 1](plans/SP-HW-02_SP-NFT_p1.webp)

Las láminas siguen la ISO 5456-2 (primer diedro), con cotas en milímetros y tolerancias generales ISO 2768-m. Las vistas son renders ortogonales exactos del modelo a escala normalizada (1:2, 1:5, 1:10 o 1:20). Cada cota se calcula desde `spec.py`: si cambia una medida, el modelo, las vistas y las cotas cambian juntos.

## Videos

| Video | Para qué sirve |
|---|---|
| `SmartPot_<código>_assembly_{es,en}.mp4` | Secuencia técnica: estructura, depósito, módulo de cultivo, hidráulica, canastillas, electrónica, cableado y cultivo, con un subtítulo numerado por paso. Sus cuadros clave forman la hoja 2 de cada lámina |
| `SmartPot_<código>_ad_{es,en}.mp4` | Comercial en cinco tomas: macro de la unidad de control armándose, piezas que llegan a su lugar, pasada en rayos X con el agua, el aire y los datos de los sensores, luces encendidas con el cultivo creciendo y cierre con la marca |
| `SmartPot_<código>_<CULTIVO>_turntable.mp4` | Giro de 360° para galerías |

## Integración en la web y el panel de administración

`web/<código>/` reúne lo que la aplicación en SolidJS necesita para mostrar un sistema de forma interactiva:

| Archivo | Uso |
|---|---|
| `<código>_hardware.glb` | El sistema sin plantas, comprimido con Draco, eje Y hacia arriba y en metros. Cada pieza interactiva es un nodo cuyo `extras.smartpot` de glTF trae `id`, `kind` (`actuator`, `sensor`, `controller`, `structure`), `label_es`, `label_en`, `actuators` y `telemetry` |
| `<código>_<cultivo>.glb` | Solo las plantas, en las mismas coordenadas, para cambiar de cultivo sin recargar el hardware |
| `spin/<cultivo>/NN.webp` | 24 cuadros de un giro de 360° con fondo transparente, para un visor liviano sin WebGL |
| `manifest.json` | Piezas con sus actuadores y campos de telemetría, punto de anclaje y caja envolvente en coordenadas glTF y, por cada cuadro del giro, la posición normalizada (`x`, `y`) y la visibilidad del punto de cada pieza |

Notas de uso:

- Para resaltar un actuador cuando se ejecuta una orden, busca la pieza cuya lista `actuators` contiene el `actuator` de la orden y resalta los nodos con ese `id`.
- Para mostrar lecturas en vivo, asocia cada campo de telemetría a la pieza cuya lista `telemetry` lo contiene y ubica la etiqueta en su `anchor` (3D) o en el punto del cuadro (giro).
- Oculta los puntos con `visible` en `false` en el cuadro actual: desde ese ángulo la pieza queda detrás de la estructura.

## Regenerar

Requisitos: Blender 5.3 (recomendado con CUDA u OptiX), ffmpeg, ImageMagick y typst.

```bash
cd docs/hardware
# Un trabajo por proceso de Blender; lo que ya existe se omite (--force para rehacerlo)
python blender/render_all.py
# Un segundo carril puede compartir la cola: trabajos de Cycles (fotos, web) en la CPU mientras la GPU hace los videos EEVEE
SMARTPOT_DEVICE=CPU SMARTPOT_THREADS=16 python blender/render_all.py --only web
# Un trabajo suelto
blender -b --factory-startup -P blender/build.py -- --system nft --save --stills --details --plan
blender -b --factory-startup -P blender/build.py -- --system nft --ad --video-res 1920x1080
# Láminas (después de --plan, --stills y --assembly)
python blender/make_plans.py
# Volver a codificar un comercial (rótulos y vista previa) desde sus cuadros, sin Blender
python blender/reencode_ad.py nft
```

`build/` guarda los intermedios (cuadros, vistas ortogonales, fuentes de las láminas) y no se versiona. `--quick` hace una versión pequeña y rápida para revisar una escena, y `--frames 30,120` renderiza solo esos cuadros de un modo animado.
