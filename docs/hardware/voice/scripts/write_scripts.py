"""Guion de los comerciales -> videos/<sistema>/script.json. El texto va tal cual al .srt; `say` lo adapta a la voz."""

import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
# Inicio y fin de cada tramo: spec.AD_ACTS a 24 cps.
ACTS = [
    ("01_sistema", 0, 7), ("02_sensores", 7, 16), ("03_control", 16, 25), ("04_datos", 25, 32),
    ("05_respuesta", 32, 43), ("06_crecimiento", 43, 49), ("07_cierre", 49, 54),
]  # fmt: skip
SAY = {
    "es": {
        "28 %": "veintiocho por ciento", "31 %": "treinta y uno por ciento", "160 lux": "ciento sesenta lux",
        "29,6 °C": "Veintinueve coma seis grados", "30 segundos": "treinta segundos", "pH": "pe hache",
        "la P": "la pe", "La P": "La pe", "la L": "la ele", "la F": "la efe", "MIT": "eme i te",
        "smartpot.app": "smartpot punto app",
    },
    "en": {
        "28%": "twenty-eight percent", "31%": "thirty-one percent", "160 lux": "a hundred and sixty lux",
        "29.6 °C": "Twenty-nine point six degrees", "30 seconds": "thirty seconds", "pH": "P H", "MIT": "M I T",
        "smartpot.app": "smartpot dot app",
    },
}  # fmt: skip
TEXT = {
    "SP-POT": {
        "es": [
            "Un tomate en su maceta y, debajo, un depósito que recoge el drenaje y lo reutiliza.",
            "Acidez y nutrientes en el depósito, humedad junto a la raíz, luz y aire arriba: una lectura cada 30 segundos.",
            "Dentro, piezas estándar: placa, relés y pantalla. Si se cae la conexión, a los cinco minutos apaga bomba y humidificador.",
            "El agente conoce el rango ideal del tomate. Si cruza la línea, sale una orden.",
            "Sustrato al 28 %. En pantalla aparece la P: bomba encendida. El rotor sube el agua y la placa confirma la orden.",
            "Luego espera diez minutos antes de volver a regar. La raíz también respira.",
            "Piezas estándar, licencia MIT. Hazla tú: smartpot.app.",
        ],
        "en": [
            "One potted tomato. Below it, a tank that collects the drainage and reuses it.",
            "Acidity and nutrients in the tank, moisture at the root, light and air above: one reading every 30 seconds.",
            "Inside, standard parts: board, relays and display. If the connection drops, after five minutes it shuts off pump and humidifier.",
            "The agent knows the tomato's ideal range. Cross that line, and an order goes out.",
            "Substrate at 28%. The letter P appears on the display: pump on. The rotor lifts the water, and the board confirms the order.",
            "Then it waits ten minutes before watering again. Roots need air too.",
            "Standard parts, MIT license. Build yours at smartpot.app.",
        ],
    },
    "SP-TWR": {
        "es": [
            "Veinticuatro plantas de fresa en una sola columna, con el agua bajando por dentro.",
            "Depósito, bolsillo, luz y aire: cada sensor vigila su punto, y todos entregan datos cada 30 segundos.",
            "Se abre la tapa: placa, relés y pantalla, todo estándar. Y cada orden tiene límite: de un segundo a una hora.",
            "El agente conoce el rango ideal de la fresa. Bajo la línea, responde con una orden.",
            "Sustrato al 31 %. La P de la pantalla es la bomba: empuja el agua hasta arriba y la gravedad riega cada nivel.",
            "Entre riego y riego, al menos diez minutos, para no encharcar las raíces.",
            "Piezas estándar, licencia MIT. Hazla tú: smartpot.app.",
        ],
        "en": [
            "Twenty-four strawberry plants on a single column, with water running down the inside.",
            "Tank, pocket, light and air: each sensor watches its own spot, and they all report every 30 seconds.",
            "The lid comes off: board, relays and display, all standard. And every order has a limit: one second to one hour.",
            "The agent knows the strawberry's ideal range. Below the line, it answers with an order.",
            "Substrate at 31%. The P on the display is the pump: it pushes water to the top, and gravity feeds every level.",
            "Between waterings, at least ten minutes, so the roots never sit soaked.",
            "Standard parts, MIT license. Build yours at smartpot.app.",
        ],
    },
    "SP-NFT": {
        "es": [
            "Treinta y seis lechugas en tres niveles, alimentadas desde un solo depósito.",
            "Dos sondas leen la solución que beben las raíces. Fuera del agua, luz, temperatura y humedad. Todo cada 30 segundos.",
            "Nada raro: placa, relés y pantalla estándar. Si pierde la conexión, a los cinco minutos apaga bomba y humidificador.",
            "Hace calor. Se pasa del rango ideal de la lechuga, y el agente devuelve una orden.",
            "29,6 °C. En pantalla aparece la F, de ventilador. El aire se mueve y la bomba mantiene el agua corriendo.",
            "El pH y los nutrientes, sin prisa: máximo tres dosis al día.",
            "Piezas estándar, licencia MIT. Hazlo tú: smartpot.app.",
        ],
        "en": [
            "Thirty-six heads of lettuce on three levels, all fed from a single tank.",
            "Two probes read the solution the roots drink. Out of the water: light, temperature and humidity. Every 30 seconds.",
            "Nothing exotic: standard board, relays and display. If it loses connection, after five minutes it shuts off pump and humidifier.",
            "It's getting hot. Past the lettuce's ideal range, the agent sends back an order.",
            "29.6 °C. The letter F appears on the display: fan on. Air moves, and the pump keeps the water running.",
            "pH and nutrients, no rush: three doses a day at most.",
            "Standard parts, MIT license. Build yours at smartpot.app.",
        ],
    },
    "SP-RFT": {
        "es": [
            "Quince lechugas flotan sobre el agua, con las raíces siempre sumergidas.",
            "Las sondas atraviesan la balsa y miden la solución. Afuera, luz y clima. Una lectura completa cada 30 segundos.",
            "Por dentro, piezas estándar. Cada orden tiene límite, de un segundo a una hora, y la placa confirma que la cumplió.",
            "Se va la luz del día. Queda por debajo de lo ideal, y el agente responde.",
            "Solo 160 lux. Aparece la L y se enciende el panel. Abajo, la bomba de aire llena el agua de burbujas.",
            "La química, con calma: máximo tres dosis al día.",
            "Piezas estándar, licencia MIT. Hazla tú: smartpot.app.",
        ],
        "en": [
            "Fifteen heads of lettuce float on the water, their roots always submerged.",
            "The probes reach through the raft into the solution. Outside, light and climate. A full reading every 30 seconds.",
            "Inside, standard parts. Every order has a limit, from one second to one hour, and the board confirms it.",
            "Daylight fades. It drops below the ideal range, and the agent responds.",
            "Only 160 lux. The letter L appears, and the panel turns on. Below, the air pump fills the water with bubbles.",
            "Chemistry takes it slow: three doses a day at most.",
            "Standard parts, MIT license. Build yours at smartpot.app.",
        ],
    },
}

for code, langs in TEXT.items():
    out = {"say": SAY, "scenes": {}}
    for lang, lines in langs.items():
        assert len(lines) == len(ACTS)
        out["scenes"][lang] = [
            {"id": i, "start": a, "end": b, "seed": 100, "text": t} for (i, a, b), t in zip(ACTS, lines)
        ]
        for (i, a, b), t in zip(ACTS, lines):
            s = t
            for k, v in SAY[lang].items():
                s = s.replace(k, v)
            print(code, lang, i, f"{len(s.split()) / (b - a):.2f} pal/s")
    path = ROOT / "videos" / code / "script.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
