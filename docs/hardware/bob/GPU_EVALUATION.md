# SmartPot · Final render backend / Motor del render final

[English](#english) | [Español](#español)

---

<a id="english"></a>

# English

## 2026-12-26: bob-gpu, the same Bob on the graphics card

**Verdict: render on the tower with Bob 1.2.1 on the graphics card and the CPU at once (`render_suite.py all --backend
bob-gpu`, 2 card lanes and 1 CPU lane): about 13 h (11–16 h) instead of about 112 h on the CPU alone.** bob-gpu is a
separate program of the same Bob version (CUDA, no OptiX); with the same seed it gives the same picture as the CPU, so
the blocks of one shot can be shared between both devices. Both programs must be the same version: 1.3.1 was evaluated
and not adopted (below).

Method: the 31 production scenes (19 macros, 12 system scenes) at 960×540 with their final samples, at the middle of
the shot, on the laptop (i7-12800H 14 cores / 20 threads, NVIDIA T1200 4 GB, driver 621.47). Similarity is SSIM
(Gaussian 11×11, σ 1.5, on luma) and RGB PSNR; the noise floor is the CPU against itself with another seed. No final
frame was rendered on the laptop: the 1920×1080 times are projected from 64×36, 480×270 and 960×540.

### Fidelity

| Measure                        | Result                                                                                   |
|--------------------------------|------------------------------------------------------------------------------------------|
| Card vs CPU, same seed         | SSIM 0.938–0.9999 (median 0.994), PSNR 30.6–65.3 dB (median 41.8 dB)                     |
| Against the noise floor        | 25 of 31 scenes closer than a second CPU seed; the other 6 within 0.0015 SSIM and 0.4 dB |
| Brightness                     | 0.9997–1.025 of the CPU (the 2.5 % is `light`, a dark frame; identical by eye)           |
| Silent fallback to the CPU     | none: every render line says `backend=gpu`                                               |
| `bob-gpu check` (its own test) | 16 reference scenes and 3 determinism tests passed                                       |
| Memory per process             | up to 3.6 GB of RAM and 1.0 GB of VRAM (system scenes of the raft and the NFT)           |

`shots.CPU_ONLY` stays empty. The lowest scores (`soil`, `bubbles`, `grow_nft`, `film`) are fur, roots and leaves,
where both devices differ only in noise: [`evidence/bobgpu_fidelity.jpg`](evidence/bobgpu_fidelity.jpg) (CPU, card,
difference ×4).

### Where the time goes

Each frame has a part on one core (scene evaluation, animation and BVH: 0.2–6.5 s on the laptop, 18 s in `film`) and a
part that scales with pixels × samples. bob-gpu evaluates the scene of the next frame while the card traces the
current one, so a card frame costs about the larger of the two. With motion blur (`pump`, `fan`) the card traces in
passes of 2 samples and rebuilds the scene for each pass.

| Per frame at 1920×1080 (projected) | `ph`  | `climate` | `bubbles` | `film` | `grow_nft` | `open_raft` |
|------------------------------------|-------|-----------|-----------|--------|------------|-------------|
| Laptop CPU                         | 5.4 s | 55 s      | 45 s      | 48 s   | 60 s       | 11 s        |
| Laptop card (T1200)                | 4.5 s | 35 s      | 127 s     | 34 s   | 55 s       | 11 s        |
| Tower CPU                          | 8.3 s | 85 s      | 69 s      | 72 s   | 92 s       | 17 s        |
| Tower card (RTX 5060), 1 lane      | 0.7 s | 5.7 s     | 20 s      | 25 s   | 12 s       | 8.1 s       |

On the laptop the T1200 is about as fast as the CPU (faster in 16 scenes, 3× slower in `bubbles`). On the tower the card
is 2–15× the CPU and its frames wait on the scene, which runs on one core: the card is idle about half of each frame,
so a second card lane keeps it busy and a third saves about 1 h more.

### Projection (10,944 frames at 1920×1080, 46 stills and about 1 h of encoding and checks)

| Configuration                         | Laptop | Tower (range)    |
|---------------------------------------|--------|------------------|
| CPU only (`--backend bob`)            | 73 h   | 112 h (100–124)  |
| Card only, 1 lane                     | 84 h   | 24 h (20–28)     |
| Card only, 2 lanes                    | 80 h   | 16 h (13–19)     |
| Card + CPU, 1 + 1 lanes               | 35 h   | 18 h (15–21)     |
| **Card + CPU, 2 + 1 lanes (default)** | 34 h   | **13 h (11–16)** |
| Card + CPU, 3 + 1 lanes               | 35 h   | 12 h (10–15)     |

Laptop: an idle machine. With the background load of that day (other programs took 20–85 % of the CPU) the CPU alone
measured about 98 h, and after hours of load it reached 99 °C and slowed down, so long renders stay on the tower.
Tower: one core 0.65–0.80× the laptop (Cinebench R23 single core: i7-9700K 1,336, i7-12800H median 1,828), all cores
0.58–0.72× (multi core about 9,400–10,300 against 14,400–16,200), RTX 5060 5–9× the T1200 in CUDA without RT cores
(3,840 against 1,024 CUDA cores, 448 against 192 GB/s, 32 MB of L2). The laptop ran partly throttled, so the tower
figures lean pessimistic. On the tower, `render_suite.py bench --backend bob-gpu` replaces these estimates with
measurements, and `bob-gpu check` gives the card factor directly: the T1200 traced its 1920×1080 speed tests in
`still` 5.84 s, `room` 17.48 s, `house` 17.54 s, `rain` 4.75 s, `snow` 35.85 s and `fur` 210.56 s.

### Bob 1.3.1, not adopted

`bobkit.py check` passed 237/237 with 1.3.1 and its card still matches its CPU, but against 1.2.1 it changes approved
shots beyond noise (PSNR below the noise floor in `ph`, `phdoser`, `nutrient` and `pump`: highlights on tubes and
screws, the water in the hose; `light` 1.7 % darker: [`evidence/bob131_vs_121.jpg`](evidence/bob131_vs_121.jpg),
1.2.1, 1.3.1 and difference ×4). Run back to back on the
laptop, its card traced 0–23 % faster (`climate` 0 %, `film` 15 %, `bubbles` 23 %) and its CPU 10–110 % slower
(`bubbles`, `open_pot`, `climate`). On the tower that moves the total between −6 % (card only) and +2 % (the default
2 + 1 lanes, since its CPU lane gets slower), not worth re-approving 31 scenes, so the film stays on 1.2.1 for both
programs (`doctor` checks the version). Evaluate the next release after the film.

## 2026-12-24: bridge to Blender + OptiX, rejected

Evaluation of 2026-12-24: native Bob 1.2.1 on the CPU against a bridge to Blender 5.3 Cycles with OptiX on the GPU
(`bob eval --scene --out` per frame, import with the Bob importer, OptiX render, then Bob's tone curve and bloom).
Measured on the laptop (i7-12800H, NVIDIA T1200 4 GB) with 480×270 validation frames only; projected to the tower
(`DESKTOP-SLO2005`: i7-9700KF 8C/8T, RTX 5060 8 GB, 24 GB RAM).

**Verdict then: render the film with Bob on the tower CPU (`render_suite.py --backend bob`).** The bridge changes
glass, water and translucent leaves more than Bob's own sampling noise does, and saves at most about 15 % on the tower,
because most of each bridge frame is CPU work (rebuilding the procedural scene, export, import, sync and the bloom pass)
that the GPU does not speed up. `--backend blender-optix` stays as a hook and refuses to run without a bridge module.

### Fidelity (SSIM / PSNR against Bob at 16 spp)

| Scene        | Bridge vs Bob   | Bob vs Bob, other seed (noise floor) | Verdict                                                                 |
|--------------|-----------------|--------------------------------------|-------------------------------------------------------------------------|
| `ph`         | 0.968 / 29.3 dB | 0.991 / 36.1 dB                      | Rejected: denoiser blotches on the glass stem, softer coil              |
| `humidifier` | 0.954 / 27.6 dB | 0.991 / 36.7 dB                      | Rejected: the water jet turns dark and opaque (Bob: clear, refracting)  |
| `growlight`  | 0.879 / 23.1 dB | Bob at 4 spp: 0.946                  | Rejected: LED domes, leaf and stem differ; 64 spp or OIDN do not fix it |
| `open_pot`   | 0.972 / 30.0 dB | 0.992 / 39.3 dB                      | Acceptable                                                              |

What the bridge matched exactly: Bob's ACES curve (per channel, then sRGB), emission units, depth of field and bloom
(three Gaussians of 1.5, 3.7 and 14 px). What it did not: water and glass seen through depth, the denoiser look on
refractive parts, diffuse light about 10 % brighter, and motion blur (`shutter`) on `fan` and `pump`.

### Speed (projection to the tower, 10,944 frames at 1920×1080 and 16 spp)

| Route                     | Per frame                                                      | Total         |
|---------------------------|----------------------------------------------------------------|---------------|
| Bob on the CPU            | `ph` 8 s, `open_pot` 13 s, `humidifier` 19 s, `growlight` 23 s | about 46 h¹   |
| Blender bridge with OptiX | 5–23 s; the GPU stage is the smallest part                     | about 32–45 h |

Assumptions: 16× the pixels of the validation frames; tower CPU ≈ 0.7× the laptop; RTX 5060 ≈ 4–6× the T1200 (not
sourced; a larger factor only shrinks the GPU stage, which is not the bottleneck). `render_suite.py bench` measures the
real rates on the tower before the run. ¹ Measured on early scenes; with the final scenes (more geometry, water and
24 spp) the 2026-12-26 projection for the CPU is about 112 h.

### Bloom is sized in pixels

The bloom kernel appears to be fixed in pixels: a 960 px preview shows glow about twice as wide, relative to the frame,
as the 1920×1080 film. Judge glow on 1080p stills. On the tower, one frame of `bob/calib/bloomcal.pipe` at 1920×1080
settles it (`bob eval -q --render build/bob/bloomcal.png bob/calib/bloomcal.pipe`).

### Evidence

`bob/evidence/gpu_ph_nobloom.jpg`, `gpu_humidifier_final.jpg`, `gpu_growlight_variants.jpg` and `gpu_open_pot_final.jpg`
(Bob, bridge and difference ×4, side by side).

---

<a id="español"></a>

# Español

## 2026-12-26: bob-gpu, el mismo Bob en la tarjeta gráfica

**Veredicto: renderizar en la torre con Bob 1.2.1 en la tarjeta gráfica y la CPU a la vez (`render_suite.py all
--backend bob-gpu`, 2 carriles de tarjeta y 1 de CPU): unas 13 h (11–16 h) en lugar de unas 112 h solo con la CPU.**
bob-gpu es un programa aparte de la misma versión de Bob (CUDA, sin OptiX); con la misma semilla da la misma imagen que
la CPU, así que los bloques de una toma se pueden repartir entre los dos dispositivos. Los dos programas deben ser de la
misma versión: la 1.3.1 se evaluó y no se adopta (más abajo).

Método: las 31 escenas de producción (19 macros y 12 escenas de sistema) a 960×540 con sus muestras finales, a mitad de
la toma, en el portátil (i7-12800H de 14 núcleos y 20 hilos, NVIDIA T1200 de 4 GB, controlador 621.47). La similitud es
SSIM (gaussiana de 11×11, σ 1,5, sobre la luminancia) y PSNR en RGB; el piso de ruido es la CPU frente a sí misma con
otra semilla. En el portátil no se renderizó ningún cuadro final: los tiempos a 1920×1080 se proyectan desde 64×36,
480×270 y 960×540.

### Fidelidad

| Medida                              | Resultado                                                                                                 |
|-------------------------------------|-----------------------------------------------------------------------------------------------------------|
| Tarjeta frente a CPU, misma semilla | SSIM 0,938–0,9999 (mediana 0,994), PSNR 30,6–65,3 dB (mediana 41,8 dB)                                    |
| Frente al piso de ruido             | 25 de 31 escenas más cerca que una segunda semilla de CPU; las otras 6 a menos de 0,0015 de SSIM y 0,4 dB |
| Brillo                              | 0,9997–1,025 del de la CPU (el 2,5 % es `light`, un cuadro oscuro; igual a la vista)                      |
| Paso silencioso a la CPU            | ninguno: cada línea de render dice `backend=gpu`                                                          |
| `bob-gpu check` (su propia prueba)  | 16 escenas de referencia y 3 pruebas de determinismo superadas                                            |
| Memoria por proceso                 | hasta 3,6 GB de RAM y 1,0 GB de VRAM (escenas de sistema de la balsa y del NFT)                           |

`shots.CPU_ONLY` queda vacío. Los puntajes más bajos (`soil`, `bubbles`, `grow_nft`, `film`) son pelo, raíces y hojas,
donde los dos dispositivos solo difieren en ruido: [`evidence/bobgpu_fidelity.jpg`](evidence/bobgpu_fidelity.jpg) (CPU,
tarjeta y diferencia ×4).

### En qué se va el tiempo

Cada cuadro tiene una parte en un solo núcleo (evaluación de la escena, animación y BVH: 0,2–6,5 s en el portátil, 18 s
en `film`) y una parte que crece con píxeles × muestras. bob-gpu evalúa la escena del cuadro siguiente mientras la
tarjeta traza el actual, así que un cuadro en la tarjeta cuesta más o menos la mayor de las dos. Con desenfoque de
movimiento (`pump`, `fan`) la tarjeta traza en pasadas de 2 muestras y rehace la escena en cada una.

| Por cuadro a 1920×1080 (proyectado)      | `ph`  | `climate` | `bubbles` | `film` | `grow_nft` | `open_raft` |
|------------------------------------------|-------|-----------|-----------|--------|------------|-------------|
| CPU del portátil                         | 5,4 s | 55 s      | 45 s      | 48 s   | 60 s       | 11 s        |
| Tarjeta del portátil (T1200)             | 4,5 s | 35 s      | 127 s     | 34 s   | 55 s       | 11 s        |
| CPU de la torre                          | 8,3 s | 85 s      | 69 s      | 72 s   | 92 s       | 17 s        |
| Tarjeta de la torre (RTX 5060), 1 carril | 0,7 s | 5,7 s     | 20 s      | 25 s   | 12 s       | 8,1 s       |

En el portátil la T1200 rinde más o menos como la CPU (más rápida en 16 escenas, 3 veces más lenta en `bubbles`). En la
torre la tarjeta rinde de 2 a 15 veces la CPU y sus cuadros esperan a la escena, que corre en un núcleo: la tarjeta queda
ociosa cerca de la mitad de cada cuadro, así que un segundo carril de tarjeta la mantiene ocupada y un tercero ahorra
alrededor de 1 h más.

### Proyección (10.944 cuadros a 1920×1080, 46 fotos y cerca de 1 h de codificación y verificación)

| Configuración                                   | Portátil | Torre (rango)    |
|-------------------------------------------------|----------|------------------|
| Solo CPU (`--backend bob`)                      | 73 h     | 112 h (100–124)  |
| Solo tarjeta, 1 carril                          | 84 h     | 24 h (20–28)     |
| Solo tarjeta, 2 carriles                        | 80 h     | 16 h (13–19)     |
| Tarjeta + CPU, 1 + 1 carriles                   | 35 h     | 18 h (15–21)     |
| **Tarjeta + CPU, 2 + 1 carriles (por defecto)** | 34 h     | **13 h (11–16)** |
| Tarjeta + CPU, 3 + 1 carriles                   | 35 h     | 12 h (10–15)     |

Portátil: equipo sin otra carga. Con la carga de fondo de ese día (otros programas ocupaban el 20–85 % de la CPU) la CPU
sola midió unas 98 h, y tras horas de carga llegó a 99 °C y se frenó, así que los renders largos se quedan en la torre.
Torre: un núcleo rinde 0,65–0,80 veces el del portátil (Cinebench R23 de un núcleo: i7-9700K 1.336, i7-12800H mediana
1.828), todos los núcleos 0,58–0,72 veces (multinúcleo de unos 9.400–10.300 frente a 14.400–16.200), y la RTX 5060 de 5 a
9 veces la T1200 en CUDA sin núcleos RT (3.840 frente a 1.024 núcleos CUDA, 448 frente a 192 GB/s, 32 MB de L2). El
portátil corrió en parte frenado por temperatura, así que las cifras de la torre tiran a pesimistas. En la torre,
`render_suite.py bench --backend bob-gpu` cambia estas estimaciones por mediciones, y `bob-gpu check` da directamente el
factor de la tarjeta: la T1200 trazó sus pruebas de velocidad a 1920×1080 en `still` 5,84 s, `room` 17,48 s, `house`
17,54 s, `rain` 4,75 s, `snow` 35,85 s y `fur` 210,56 s.

### Bob 1.3.1, no se adopta

`bobkit.py check` pasó 237/237 con la 1.3.1 y su tarjeta sigue igualando a su CPU, pero frente a la 1.2.1 cambia tomas
aprobadas más allá del ruido (PSNR por debajo del piso de ruido en `ph`, `phdoser`, `nutrient` y `pump`: brillos en tubos
y tornillos, el agua de la manguera; `light` un 1,7 % más oscuro:
[`evidence/bob131_vs_121.jpg`](evidence/bob131_vs_121.jpg), 1.2.1, 1.3.1 y diferencia ×4). En corridas
alternadas en el portátil, su tarjeta trazó un 0–23 % más rápido (`climate` 0 %, `film` 15 %, `bubbles` 23 %) y su CPU un
10–110 % más lento (`bubbles`, `open_pot`, `climate`). En la torre eso mueve el total entre −6 % (solo tarjeta) y +2 % (los 2 + 1
carriles por defecto, porque su carril de CPU se vuelve más lento), y no compensa volver a aprobar 31 escenas, así que la
película sigue en la 1.2.1 en los dos programas (`doctor` comprueba la versión). La siguiente versión
se evalúa después de la película.

## 2026-12-24: puente a Blender + OptiX, descartado

Evaluación del 2026-12-24: Bob 1.2.1 nativo en la CPU frente a un puente a Cycles de Blender 5.3 con OptiX en la GPU
(`bob eval --scene --out` por cuadro, importación con el importador de Bob, render OptiX y luego la curva de tono y el
resplandor de Bob). Medido en el portátil (i7-12800H, NVIDIA T1200 de 4 GB) solo con cuadros de validación de 480×270 y
proyectado a la torre (`DESKTOP-SLO2005`: i7-9700KF 8N/8H, RTX 5060 de 8 GB, 24 GB de RAM).

**Veredicto de entonces: renderizar la película con Bob en la CPU de la torre (`render_suite.py --backend bob`).** El
puente cambia el vidrio, el agua y las hojas translúcidas más que el propio ruido de muestreo de Bob, y en
la torre ahorra como mucho un 15 %, porque la mayor parte de cada cuadro del puente es trabajo de CPU (reconstruir la
escena procedural, exportar, importar, sincronizar y el resplandor) que la GPU no acelera. `--backend blender-optix` queda
como enganche y se niega a correr sin un módulo de puente.

### Fidelidad (SSIM / PSNR frente a Bob a 16 muestras)

| Escena       | Puente frente a Bob | Bob frente a Bob con otra semilla (piso de ruido) | Veredicto                                                          |
|--------------|---------------------|---------------------------------------------------|--------------------------------------------------------------------|
| `ph`         | 0,968 / 29,3 dB     | 0,991 / 36,1 dB                                   | Rechazado: manchas del eliminador de ruido en el vástago de vidrio |
| `humidifier` | 0,954 / 27,6 dB     | 0,991 / 36,7 dB                                   | Rechazado: el chorro de agua se vuelve oscuro y opaco (Bob: claro) |
| `growlight`  | 0,879 / 23,1 dB     | Bob a 4 muestras: 0,946                           | Rechazado: cambian las cúpulas LED, la hoja y el tallo             |
| `open_pot`   | 0,972 / 30,0 dB     | 0,992 / 39,3 dB                                   | Aceptable                                                          |

Lo que el puente igualó con exactitud: la curva ACES de Bob (por canal y luego sRGB), las unidades de emisión, la
profundidad de campo y el resplandor (tres gaussianas de 1,5, 3,7 y 14 px). Lo que no: agua y vidrio vistos en
profundidad, el aspecto del eliminador de ruido en piezas refractivas, luz difusa un 10 % más brillante y el desenfoque
de movimiento (`shutter`) de `fan` y `pump`.

### Velocidad (proyección a la torre, 10.944 cuadros a 1920×1080 y 16 muestras)

| Ruta                        | Por cuadro                                                     | Total        |
|-----------------------------|----------------------------------------------------------------|--------------|
| Bob en la CPU               | `ph` 8 s, `open_pot` 13 s, `humidifier` 19 s, `growlight` 23 s | unas 46 h¹   |
| Puente de Blender con OptiX | 5–23 s; la etapa de GPU es la parte más pequeña                | unas 32–45 h |

Supuestos: 16 veces los píxeles de los cuadros de validación; CPU de la torre ≈ 0,7 veces la del portátil; RTX 5060 ≈ 4–6
veces la T1200 (sin fuente; un factor mayor solo acorta la etapa de GPU, que no es el cuello de botella).
`render_suite.py bench` mide en la torre las tasas reales antes de la corrida. ¹ Medido con las primeras escenas; con las
finales (más geometría, agua y 24 spp) la proyección del 2026-12-26 para la CPU es de unas 112 h.

### El resplandor se mide en píxeles

El núcleo del resplandor parece fijo en píxeles: un preview de 960 px muestra el brillo unas dos veces más ancho, en
proporción al cuadro, que la película a 1920×1080. El brillo se juzga en fotos a 1080p. En la torre, un cuadro de
`bob/calib/bloomcal.pipe` a 1920×1080 lo confirma (`bob eval -q --render build/bob/bloomcal.png bob/calib/bloomcal.pipe`).

### Evidencia

`bob/evidence/gpu_ph_nobloom.jpg`, `gpu_humidifier_final.jpg`, `gpu_growlight_variants.jpg` y `gpu_open_pot_final.jpg`
(Bob, puente y diferencia ×4, lado a lado).
