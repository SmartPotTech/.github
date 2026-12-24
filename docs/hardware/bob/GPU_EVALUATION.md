# SmartPot · Final render backend / Motor del render final

[English](#english) | [Español](#español)

---

<a id="english"></a>

# English

Evaluation of 2026-12-24: native Bob 1.2.1 on the CPU against a bridge to Blender 5.3 Cycles with OptiX on the GPU
(`bob eval --scene --out` per frame, import with the Bob importer, OptiX render, then Bob's tone curve and bloom).
Measured on the laptop (i7-12800H, NVIDIA T1200 4 GB) with 480×270 validation frames only; projected to the tower
(`DESKTOP-SLO2005`: i7-9700KF 8C/8T, RTX 5060 8 GB, 24 GB RAM).

**Verdict: render the film with Bob on the tower CPU (`render_suite.py --backend bob`, the default).** The bridge changes
glass, water and translucent leaves more than Bob's own sampling noise does, and saves at most about 15 % on the tower,
because most of each bridge frame is CPU work (rebuilding the procedural scene, export, import, sync and the bloom pass)
that the GPU does not speed up. `--backend blender-optix` stays as a hook and refuses to run without a bridge module.

## Fidelity (SSIM / PSNR against Bob at 16 spp)

| Scene        | Bridge vs Bob    | Bob vs Bob, other seed (noise floor) | Verdict                                                               |
|--------------|------------------|--------------------------------------|-----------------------------------------------------------------------|
| `ph`         | 0.968 / 29.3 dB  | 0.991 / 36.1 dB                      | Rejected: denoiser blotches on the glass stem, softer coil            |
| `humidifier` | 0.954 / 27.6 dB  | 0.991 / 36.7 dB                      | Rejected: the water jet turns dark and opaque (Bob: clear, refracting) |
| `growlight`  | 0.879 / 23.1 dB  | Bob at 4 spp: 0.946                  | Rejected: LED domes, leaf and stem differ; 64 spp or OIDN do not fix it |
| `open_pot`   | 0.972 / 30.0 dB  | 0.992 / 39.3 dB                      | Acceptable                                                            |

What the bridge matched exactly: Bob's ACES curve (per channel, then sRGB), emission units, depth of field and bloom
(three Gaussians of 1.5, 3.7 and 14 px). What it did not: water and glass seen through depth, the denoiser look on
refractive parts, diffuse light about 10 % brighter, and motion blur (`shutter`) on `fan` and `pump`.

## Speed (projection to the tower, 10,944 frames at 1920×1080 and 16 spp)

| Route                          | Per frame                                                    | Total        |
|--------------------------------|--------------------------------------------------------------|--------------|
| Bob on the CPU                 | `ph` 8 s, `open_pot` 13 s, `humidifier` 19 s, `growlight` 23 s | about 46 h   |
| Blender bridge with OptiX      | 5–23 s; the GPU stage is the smallest part                    | about 32–45 h |

Assumptions: 16× the pixels of the validation frames; tower CPU ≈ 0.7× the laptop; RTX 5060 ≈ 4–6× the T1200 (not
sourced; a larger factor only shrinks the GPU stage, which is not the bottleneck). `render_suite.py bench` measures the
real rates on the tower before the run.

## Bloom is sized in pixels

The bloom kernel appears to be fixed in pixels: a 960 px preview shows glow about twice as wide, relative to the frame,
as the 1920×1080 film. Judge glow on 1080p stills. On the tower, one frame of `bob/calib/bloomcal.pipe` at 1920×1080
settles it (`bob eval -q --render build/bob/bloomcal.png bob/calib/bloomcal.pipe`).

## Evidence

`bob/evidence/gpu_ph_nobloom.jpg`, `gpu_humidifier_final.jpg`, `gpu_growlight_variants.jpg` and `gpu_open_pot_final.jpg`
(Bob, bridge and difference ×4, side by side).

---

<a id="español"></a>

# Español

Evaluación del 2026-12-24: Bob 1.2.1 nativo en la CPU frente a un puente a Cycles de Blender 5.3 con OptiX en la GPU
(`bob eval --scene --out` por cuadro, importación con el importador de Bob, render OptiX y luego la curva de tono y el
resplandor de Bob). Medido en el portátil (i7-12800H, NVIDIA T1200 de 4 GB) solo con cuadros de validación de 480×270 y
proyectado a la torre (`DESKTOP-SLO2005`: i7-9700KF 8N/8H, RTX 5060 de 8 GB, 24 GB de RAM).

**Veredicto: renderizar la película con Bob en la CPU de la torre (`render_suite.py --backend bob`, el valor por
defecto).** El puente cambia el vidrio, el agua y las hojas translúcidas más que el propio ruido de muestreo de Bob, y en
la torre ahorra como mucho un 15 %, porque la mayor parte de cada cuadro del puente es trabajo de CPU (reconstruir la
escena procedural, exportar, importar, sincronizar y el resplandor) que la GPU no acelera. `--backend blender-optix` queda
como enganche y se niega a correr sin un módulo de puente.

## Fidelidad (SSIM / PSNR frente a Bob a 16 muestras)

| Escena       | Puente frente a Bob | Bob frente a Bob con otra semilla (piso de ruido) | Veredicto                                                            |
|--------------|---------------------|---------------------------------------------------|----------------------------------------------------------------------|
| `ph`         | 0,968 / 29,3 dB     | 0,991 / 36,1 dB                                   | Rechazado: manchas del eliminador de ruido en el vástago de vidrio    |
| `humidifier` | 0,954 / 27,6 dB     | 0,991 / 36,7 dB                                   | Rechazado: el chorro de agua se vuelve oscuro y opaco (Bob: claro)    |
| `growlight`  | 0,879 / 23,1 dB     | Bob a 4 muestras: 0,946                           | Rechazado: cambian las cúpulas LED, la hoja y el tallo               |
| `open_pot`   | 0,972 / 30,0 dB     | 0,992 / 39,3 dB                                   | Aceptable                                                            |

Lo que el puente igualó con exactitud: la curva ACES de Bob (por canal y luego sRGB), las unidades de emisión, la
profundidad de campo y el resplandor (tres gaussianas de 1,5, 3,7 y 14 px). Lo que no: agua y vidrio vistos en
profundidad, el aspecto del eliminador de ruido en piezas refractivas, luz difusa un 10 % más brillante y el desenfoque
de movimiento (`shutter`) de `fan` y `pump`.

## Velocidad (proyección a la torre, 10.944 cuadros a 1920×1080 y 16 muestras)

| Ruta                          | Por cuadro                                                   | Total            |
|-------------------------------|--------------------------------------------------------------|------------------|
| Bob en la CPU                 | `ph` 8 s, `open_pot` 13 s, `humidifier` 19 s, `growlight` 23 s | unas 46 h        |
| Puente de Blender con OptiX   | 5–23 s; la etapa de GPU es la parte más pequeña               | unas 32–45 h     |

Supuestos: 16 veces los píxeles de los cuadros de validación; CPU de la torre ≈ 0,7 veces la del portátil; RTX 5060 ≈ 4–6
veces la T1200 (sin fuente; un factor mayor solo acorta la etapa de GPU, que no es el cuello de botella).
`render_suite.py bench` mide en la torre las tasas reales antes de la corrida.

## El resplandor se mide en píxeles

El núcleo del resplandor parece fijo en píxeles: un preview de 960 px muestra el brillo unas dos veces más ancho, en
proporción al cuadro, que la película a 1920×1080. El brillo se juzga en fotos a 1080p. En la torre, un cuadro de
`bob/calib/bloomcal.pipe` a 1920×1080 lo confirma (`bob eval -q --render build/bob/bloomcal.png bob/calib/bloomcal.pipe`).

## Evidencia

`bob/evidence/gpu_ph_nobloom.jpg`, `gpu_humidifier_final.jpg`, `gpu_growlight_variants.jpg` y `gpu_open_pot_final.jpg`
(Bob, puente y diferencia ×4, lado a lado).
