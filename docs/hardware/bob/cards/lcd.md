<!-- card: lcd -->
### EN
| Field | Detail |
|---|---|
| Goal | The viewer reads on the unit's LCD2004 that the pump is now on (P) and that a fresh reading arrived, on a real character display with its pixel grid. |
| Beats | `0.0–0.6 s` presentation: grazing macro on row 4, the 5×8 dot cells and the unlit grid in blue backlight. `0.6–2.15 s` the camera glides left to right along row 4 (`TDS 2050ppm [-L--]`). `2.15 s` P lights up as the pump turns on: `[PL--]`. `2.2–3.7 s` the camera opens into an orbit to the right and back. `3.55–3.85 s` the MQTT LED blinks twice and at `3.7 s` the new reading replaces the values (T 24.4C, H 67 %, Light 1416 lux, TDS 2046 ppm), each changed cell cross-fading. `3.9–6.0 s` settle on a three-quarter view with all four rows legible, PWR/WIFI/MQTT LEDs below. |
| Physics | HD44780-type 20×4 display: each character is a 5×8 dot cell (dots 0.55 mm), unlit dots stay faintly visible over the LED backlight. Row layout and the 4-flag `[PLFH]` field (pump, UV light, fan, humidifier) follow the firmware's `display_layout.rs` and `display.py`; readings every 30 s. |
| Camera | One cubic Bézier with smootherstep; the look target runs along row 4 until it reaches the P at the moment it lights, then moves to the screen centre. Desktop: (-3.7,-3.3,-1.55) → (5.0,-9.2,0.6); mobile closer and lower, ending with the screen in the upper half. |
| Lens | fov 28° desktop / 44° mobile; aperture shrinks from 0.018 to 0.007 × focus distance, so the start is a shallow macro and the end reads all four rows sharply. |
| Light | The panel leads: dot and backlight emission plus a blue spill area light in front of the glass; soft cold key from top left, cold rim from the right, low leaf-tinted fill; world leaf-900/950 at 0.55; bloom 0.25, ACES, exposure 0. |
| Materials | Generated dot matrix (`_lcd_dots.pipe`) with on, fading and off dots, backlight texture `lcd_a.png`, black bezel with chamfered window, steel screws, ABS grey lid with brand band (SMARTPOT, CONTROL UNIT), three leaf-500 LED lenses with labels. |
| In / out | In: the pump relay has just closed in `relay`. Out: full display with `[PL--]` and the updated values → dissolve to `pump`. |
| Desktop 16:9 | Row 4 at the start, P on the right of centre at the climax, at the end the display sits in the upper middle, all four rows above the caption band (y 720–1000). |
| Mobile 9:16 | Bigger macro on `pH` and `[PL--]`; at the end the display fills the width in the upper half with the LEDs below; nothing important in the bottom 330 px. |
| Scale | 1 unit = 10 mm; active area 70.4 × 20.8 mm; character 2.95 × 4.75 mm; dot 0.55 mm. |
| Render | Quiet machine: 1.5–1.8 s per frame at 960 px, 12 spp → 1080p at 16 spp ≈ 5.4 s. Shared machine (`--threads 4`): 12–14 s desktop / 17–28 s mobile per preview frame. |
### ES
| Campo | Detalle |
|---|---|
| Objetivo | El espectador lee en el LCD2004 de la unidad que la bomba ya está encendida (P) y que llegó una lectura nueva, en una pantalla de caracteres real con su rejilla de puntos. |
| Tiempos | `0,0–0,6 s` presentación: macro rasante sobre la fila 4, las celdas de 5×8 puntos y la rejilla apagada con retroiluminación azul. `0,6–2,15 s` la cámara se desliza de izquierda a derecha por la fila 4 (`TDS 2050ppm [-L--]`). `2,15 s` la P se enciende con la bomba: `[PL--]`. `2,2–3,7 s` la cámara se abre en órbita hacia la derecha y atrás. `3,55–3,85 s` el testigo MQTT parpadea dos veces y a los `3,7 s` la lectura nueva reemplaza los valores (T 24.4C, H 67 %, Light 1416 lux, TDS 2046 ppm), con un fundido en cada celda que cambia. `3,9–6,0 s` asiento en un tres cuartos con las cuatro filas legibles y los LED PWR/WIFI/MQTT debajo. |
| Física | Pantalla de 20×4 tipo HD44780: cada carácter es una celda de 5×8 puntos (puntos de 0,55 mm) y los puntos apagados se ven tenues sobre la retroiluminación LED. La maqueta de filas y el campo de 4 indicadores `[PLFH]` (bomba, luz UV, ventilador, humidificador) siguen `display_layout.rs` y `display.py` del firmware; lecturas cada 30 s. |
| Cámara | Una Bézier cúbica con smootherstep; el objetivo recorre la fila 4 hasta llegar a la P justo cuando se enciende y luego pasa al centro de la pantalla. Escritorio: (-3,7,-3,3,-1,55) → (5,0,-9,2,0,6); móvil más cerca y más bajo, terminando con la pantalla en la mitad superior. |
| Óptica | fov 28° escritorio / 44° móvil; la apertura baja de 0,018 a 0,007 × distancia de foco, así que el inicio es una macro de poca profundidad y el final lee las cuatro filas con nitidez. |
| Luz | Manda el panel: emisión de puntos y retroiluminación más una luz de área azul de derrame delante del vidrio; llave fría y suave arriba a la izquierda, borde frío a la derecha y relleno bajo teñido de verde de marca; mundo leaf-900/950 a 0,55; bloom 0,25, ACES, exposición 0. |
| Materiales | Matriz de puntos generada (`_lcd_dots.pipe`) con puntos encendidos, en fundido y apagados, textura de retroiluminación `lcd_a.png`, marco negro con ventana biselada, tornillos de acero, tapa de ABS gris con franja de marca (SMARTPOT, CONTROL UNIT) y tres lentes LED leaf-500 con sus rótulos. |
| Entrada / salida | Entrada: el relé de la bomba acaba de cerrar en `relay`. Salida: pantalla completa con `[PL--]` y los valores actualizados → fundido a `pump`. |
| Escritorio 16:9 | Fila 4 al inicio, la P a la derecha del centro en el clímax y al final la pantalla en el centro superior, con las cuatro filas sobre la franja de rótulos (y 720–1000). |
| Móvil 9:16 | Macro más grande sobre `pH` y `[PL--]`; al final la pantalla llena el ancho en la mitad superior con los LED debajo; nada importante en los 330 px inferiores. |
| Escala | 1 unidad = 10 mm; área activa de 70,4 × 20,8 mm; carácter de 2,95 × 4,75 mm; punto de 0,55 mm. |
| Render | Equipo libre: 1,5–1,8 s por cuadro a 960 px y 12 spp → 1080p a 16 spp ≈ 5,4 s. Equipo compartido (`--threads 4`): 12–14 s escritorio / 17–28 s móvil por cuadro de vista previa. |
