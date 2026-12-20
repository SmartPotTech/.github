"""SmartPot hardware specification: the single source of truth for every dimension.

All lengths are millimetres. World axes: X = length (left to right in the front
view), Y = depth (front is -Y), Z = height (floor is Z = 0). The Blender models,
the orthographic views and the dimensioned drawings are all generated from here.
"""

# Este módulo no importa bpy: lo usan Blender (modelos) y CPython (planos).

DRAWN_BY = "Sebastián López Osorno"
COMPANY = "SmartPotTech"
DATE = "2026-12-19"
REVISION = "A"

# Rangos ideales de SmartPot-AI (src/domain/profiles.rs): las lecturas del LCD
# de cada render caen dentro de ellos.
CROPS = {
    "LETTUCE": {
        "es": "Lechuga",
        "en": "Lettuce",
        "spacing": 220,
        "height": 230,
        "lcd": {"temperature": 19.4, "humidity": 62, "brightness": 940, "soilMoisture": 71, "ph": 6.0, "tds": 720},
    },
    "SPINACH": {
        "es": "Espinaca",
        "en": "Spinach",
        "spacing": 220,
        "height": 210,
        "lcd": {"temperature": 18.7, "humidity": 60, "brightness": 880, "soilMoisture": 69, "ph": 6.5, "tds": 1430},
    },
    "BASIL": {
        "es": "Albahaca",
        "en": "Basil",
        "spacing": 220,
        "height": 320,
        "lcd": {"temperature": 24.6, "humidity": 52, "brightness": 1240, "soilMoisture": 61, "ph": 6.1, "tds": 910},
    },
    "STRAWBERRY": {
        "es": "Fresa",
        "en": "Strawberry",
        "spacing": 210,
        "height": 220,
        "lcd": {"temperature": 21.8, "humidity": 66, "brightness": 1180, "soilMoisture": 70, "ph": 5.9, "tds": 840},
    },
    "TOMATO": {
        "es": "Tomate",
        "en": "Tomato",
        "spacing": 450,
        "height": 1000,
        "lcd": {"temperature": 24.3, "humidity": 68, "brightness": 1420, "soilMoisture": 64, "ph": 6.0, "tds": 2050},
    },
    "PEPPER": {
        "es": "Pimentón",
        "en": "Bell pepper",
        "spacing": 450,
        "height": 650,
        "lcd": {"temperature": 25.1, "humidity": 61, "brightness": 1380, "soilMoisture": 63, "ph": 6.2, "tds": 1760},
    },
}

# Piezas comerciales comunes a los cuatro sistemas.
PROFILE = 20  # perfil de aluminio 2020 (ranura de 6 mm)
NET_CUP = {"lip_d": 66, "top_d": 52, "bottom_d": 40, "h": 50, "hole_d": 52}
CONTROL_BOX = {"w": 200, "h": 150, "d": 75}
LED_BAR = {"w": 30, "h": 12}

POT = {
    "key": "pot",
    "form": "POT",
    "code": "SP-POT",
    "sheet": "SP-HW-01",
    "name": {"es": "Maceta con goteo recirculante", "en": "Recirculating drip pot"},
    "crops": ["TOMATO", "PEPPER"],
    "tank": {"x": 500, "y": 380, "z": 300, "wall": 4, "radius": 25, "lid": 20, "water": 220, "litres": 40},
    "pot": {"x": -40, "y": 0, "top_d": 320, "base_d": 240, "h": 300, "lip": 12, "fill_below_rim": 30, "litres": 18},
    "frame": {"x": 275, "y": 215, "front_y": -200, "h": 1900, "mid_z": 1000},
    "light": {"len": 450, "z": 1700},
    "cage": {
        "rings": [(300, 750), (380, 1050), (440, 1350)],
        "foot_r": 100,
        "foot_z": 470,
        "top_r": 220,
        "top_z": 1380,
    },
    "pump": {"flow": 240, "drippers": 4, "dripper_flow": 2},
}

NFT = {
    "key": "nft",
    "form": "NFT",
    "code": "SP-NFT",
    "sheet": "SP-HW-02",
    "name": {"es": "Rack NFT de tres niveles", "en": "Three-level NFT rack"},
    "crops": ["LETTUCE", "SPINACH", "BASIL"],
    "frame": {"x": 700, "y": 190, "h": 1900},
    "tube": {"d": 110, "wall": 2.2, "len": 1500, "cap_len": 40, "cap_d": 116, "slope": 0.02},
    "tiers": [370, 920, 1470],
    "tube_y": [-100, 100],
    "holes_x": [-550, -330, -110, 110, 330, 550],
    "light": {"len": 1200},
    "tank": {"x": 700, "y": 420, "z": 230, "cx": -290, "wall": 4, "radius": 25, "lid": 20, "water": 180, "litres": 50},
    "riser_x": 850,
    "return_x": -860,
    "pump": {"flow": 600, "per_channel": 1.5},
}

TOWER = {
    "key": "tower",
    "form": "TOWER",
    "code": "SP-TWR",
    "sheet": "SP-HW-03",
    "name": {"es": "Torre vertical", "en": "Vertical tower"},
    "crops": ["STRAWBERRY", "LETTUCE"],
    "tank": {"d": 520, "z": 380, "wall": 5, "lid": 20, "water": 300, "litres": 60},
    "column": {"d": 160, "wall": 3.2, "z0": 400, "z1": 1900, "cap_h": 50},
    "pockets": {"z": [650, 860, 1070, 1280, 1490, 1700], "per_tier": 4, "d": 63, "len": 110, "tilt": 45},
    "poles": {"r": 560, "angles": [0, 120, 240], "h": 2020},
    "light": {"z0": 450, "z1": 1850},
    "pump": {"flow": 800, "head": 1.6},
}

RAFT = {
    "key": "raft",
    "form": "RAFT",
    "code": "SP-RFT",
    "sheet": "SP-HW-04",
    "name": {"es": "Balsa flotante (DWC)", "en": "Floating raft (DWC)"},
    "crops": ["LETTUCE", "BASIL"],
    "table": {"x": 480, "y": 280, "deck_z": 700, "deck_t": 15, "shelf_z": 150},
    "tank": {"x": 1000, "y": 600, "z": 260, "wall": 5, "lip": 15, "water": 200, "litres": 115},
    "raft": {"x": 960, "y": 560, "t": 30, "holes_x": [-360, -180, 0, 180, 360], "holes_y": [-170, 0, 170]},
    "gantry": {"x": 535, "y": 280, "h": 1600},
    "light": {"w": 600, "d": 300, "z": 1380},
    "air": {"flow": 360, "stones": 2},
}

SYSTEMS = {"pot": POT, "nft": NFT, "tower": TOWER, "raft": RAFT}


def tank_top(system):
    """Altura de la tapa del depósito de un sistema."""
    t = system["tank"]
    return t["z"] + t.get("lid", 0)


def raft_water_z():
    t = RAFT["tank"]
    return RAFT["table"]["deck_z"] + t["wall"] + t["water"]


def lcd_rows(crop, states=("P", "L", "-"), online=True, readings=None):
    """Las cuatro filas del LCD2004 tal como las arma display.py del firmware (readings cambia algunos valores)."""
    r = dict(CROPS[crop]["lcd"], **(readings or {}))
    rows = [
        "T {:4.1f}C H {:3.0f}%".format(r["temperature"], r["humidity"]),
        "Light {:5.0f} lux".format(r["brightness"]),
        "Soil {:3.0f}% pH {:4.1f}".format(r["soilMoisture"], r["ph"]),
        "TDS {:4.0f}ppm [{}{}{}]".format(r["tds"], *states),
    ]
    rows = [(row + " " * 20)[:20] for row in rows]
    rows[0] = rows[0][:19] + ("\u25b2" if online else "x")
    return rows


# --- Cotas de los planos ---------------------------------------------------
# Cada cota: (vista, tipo, p1, p2, desplazamiento en mm de papel, texto opcional).
# Las vistas son "front" (u = X, v = Z), "top" (u = X, v = Y) y "left" (u = -Y, v = Z).
# tipo "h" acota la distancia horizontal (u) y "v" la vertical (v).


def dims_pot():
    t, p, f, light = POT["tank"], POT["pot"], POT["frame"], POT["light"]
    hx, hy = t["x"] / 2, t["y"] / 2
    pr = p["top_d"] / 2 + 8
    lid = tank_top(POT)
    return [
        ("front", "h", (-hx, 0, 0), (hx, 0, 0), -8, None),
        ("front", "h", (-f["x"] - 10, 0, f["h"] + 20), (f["x"] + 10, 0, f["h"] + 20), 8, None),
        (
            "front",
            "h",
            (p["x"] - pr, 0, lid + p["h"]),
            (p["x"] + pr, 0, lid + p["h"]),
            6,
            "\u00d8{}".format(p["top_d"]),
        ),
        ("front", "v", (hx, 0, 0), (hx, 0, lid), 24, None),
        ("front", "v", (p["x"] + pr, 0, lid), (p["x"] + pr, 0, lid + p["h"]), 30, None),
        ("front", "v", (f["x"] + 10, 0, 0), (f["x"] + 10, 0, f["h"] + 20), 30, None),
        ("front", "v", (light["len"] / 2, 0, 0), (light["len"] / 2, 0, light["z"]), 40, None),
        ("top", "h", (-f["x"] - 10, f["front_y"], 0), (f["x"] + 10, f["front_y"], 0), -8, None),
        ("top", "v", (hx, -hy, 0), (hx, hy, 0), 22, None),
        ("left", "h", (0, f["front_y"], 0), (0, f["y"] + 10, 0), -16, None),
        ("left", "h", (0, -hy, lid), (0, hy, lid), -24, None),
    ]


def dims_nft():
    f, tube = NFT["frame"], NFT["tube"]
    half = tube["len"] / 2
    ends = half + tube["cap_len"]
    t1, t2, t3 = NFT["tiers"]
    hx = NFT["holes_x"]
    tk = NFT["tank"]
    return [
        ("front", "h", (-half, 0, t3), (half, 0, t3), 22, None),
        ("front", "h", (-f["x"] - 10, 0, 0), (f["x"] + 10, 0, 0), -8, None),
        ("front", "h", (hx[3], 0, t2), (hx[4], 0, t2), 12, None),
        ("front", "h", (tk["cx"] - tk["x"] / 2, 0, 0), (tk["cx"] + tk["x"] / 2, 0, 0), -16, None),
        ("front", "v", (ends, 0, 0), (ends, 0, t1), 10, None),
        ("front", "v", (ends, 0, t1), (ends, 0, t2), 10, None),
        ("front", "v", (ends, 0, t2), (ends, 0, t3), 10, None),
        ("front", "v", (f["x"] + 10, 0, 0), (f["x"] + 10, 0, f["h"] + 20), 26, None),
        ("top", "h", (-ends, -tk["y"] / 2, 0), (ends, -tk["y"] / 2, 0), -8, None),
        ("top", "v", (f["x"] + 10, -f["y"] - 10, 0), (f["x"] + 10, f["y"] + 10, 0), 14, None),
        ("top", "v", (-half, NFT["tube_y"][0], 0), (-half, NFT["tube_y"][1], 0), -20, None),
        ("left", "h", (0, -f["y"] - 10, 0), (0, f["y"] + 10, 0), -8, None),
        ("left", "v", (0, -tk["y"] / 2, 0), (0, -tk["y"] / 2, tank_top(NFT)), 8, None),
    ]


def dims_tower():
    tk, col, poles, pk = TOWER["tank"], TOWER["column"], TOWER["poles"], TOWER["pockets"]
    r = tk["d"] / 2
    return [
        ("front", "h", (-r, 0, 0), (r, 0, 0), -8, "\u00d8{}".format(tk["d"])),
        ("front", "h", (-col["d"] / 2, 0, col["z1"]), (col["d"] / 2, 0, col["z1"]), 10, "\u00d8{}".format(col["d"])),
        ("front", "v", (r, 0, 0), (r, 0, tank_top(TOWER)), 10, None),
        ("front", "v", (col["d"] / 2, 0, col["z0"]), (col["d"] / 2, 0, col["z1"] + col["cap_h"]), 34, None),
        ("front", "v", (-col["d"] / 2, 0, pk["z"][0]), (-col["d"] / 2, 0, pk["z"][1]), -34, None),
        ("front", "v", (poles["r"], 0, 0), (poles["r"], 0, poles["h"]), 12, None),
        ("top", "h", (-poles["r"] / 2 - 10, -poles["r"] * 0.866, 0), (poles["r"] + 10, 0, 0), -8, None),
        ("left", "h", (0, -r, 0), (0, r, 0), -8, None),
    ]


def dims_raft():
    tb, tk, rf, g, light = RAFT["table"], RAFT["tank"], RAFT["raft"], RAFT["gantry"], RAFT["light"]
    top = tb["deck_z"] + tk["z"]
    return [
        ("front", "h", (-tk["x"] / 2, 0, top), (tk["x"] / 2, 0, top), 8, None),
        ("front", "h", (-g["x"] - 10, 0, 0), (g["x"] + 10, 0, 0), -8, None),
        ("front", "h", (rf["holes_x"][2], 0, top), (rf["holes_x"][3], 0, top), 16, None),
        ("front", "v", (tk["x"] / 2, 0, 0), (tk["x"] / 2, 0, tb["deck_z"]), 10, None),
        ("front", "v", (tk["x"] / 2, 0, tb["deck_z"]), (tk["x"] / 2, 0, top), 10, None),
        ("front", "v", (light["w"] / 2, 0, top), (light["w"] / 2, 0, light["z"]), 32, None),
        ("front", "v", (g["x"] + 10, 0, 0), (g["x"] + 10, 0, g["h"] + 20), 34, None),
        ("top", "v", (tk["x"] / 2, -tk["y"] / 2, 0), (tk["x"] / 2, tk["y"] / 2, 0), 10, None),
        ("top", "h", (-rf["x"] / 2, -rf["y"] / 2, 0), (rf["x"] / 2, -rf["y"] / 2, 0), -12, None),
        ("top", "v", (-tk["x"] / 2 - 20, rf["holes_y"][0], 0), (-tk["x"] / 2 - 20, rf["holes_y"][1], 0), -8, None),
        ("left", "h", (0, -tk["y"] / 2, 0), (0, tk["y"] / 2, 0), -8, None),
    ]


def dims_control():
    """Unidad de control sola: caja a 20 mm del suelo de la escena, como la arma build.control_unit()."""
    c = CONTROL_BOX
    w, h, d, z0 = c["w"], c["h"], c["d"], 20
    return [
        ("front", "h", (-w / 2, 0, z0), (w / 2, 0, z0), -12, None),
        ("front", "v", (w / 2, 0, z0), (w / 2, 0, z0 + h), 10, None),
        ("front", "h", (-39, 0, z0 + h / 2 - 6 + 14), (39, 0, z0 + h / 2 - 6 + 14), 12, None),
        ("top", "v", (w / 2, -d / 2, 0), (w / 2, d / 2, 0), 10, None),
        ("left", "h", (0, -d / 2, z0), (0, d / 2, z0), -12, None),
    ]


DIMS = {"pot": dims_pot, "nft": dims_nft, "tower": dims_tower, "raft": dims_raft, "control": dims_control}


# --- Listas de materiales --------------------------------------------------
# (cantidad, descripción es, descripción en, especificación)

_COMMON_TAIL = [
    (
        "1",
        "Unidad de control SmartPot (ver SP-HW-05)",
        "SmartPot control unit (see SP-HW-05)",
        "ESP32 · 4 relés · LCD2004",
    ),
    ("1", "Sondas de pH (BNC) y TDS", "pH (BNC) and TDS probes", "pH 0–14 · TDS 0–1000 ppm"),
    ("1", "BME280 en abrigo y sensor de luz BH1750", "BME280 in shield and BH1750 light sensor", "I²C 0x76 · 0x23"),
    (
        "1",
        "Dosificadoras peristálticas ×2 y botellas 1 L (opcional)",
        "Peristaltic dosers ×2 and 1 L bottles (optional)",
        "12 V · pH− · nutrientes",
    ),
]

BOM = {
    "pot": [
        ("1", "Depósito HDPE negro 500×380×300", "Black HDPE tank 500×380×300", "40 L útiles / usable"),
        ("1", "Tapa HDPE con pasamuros", "HDPE lid with bulkheads", "510×390×20"),
        ("1", "Maceta PP terracota", "Terracotta PP pot", "Ø320/Ø240×300 · 18 L"),
        ("16 L", "Sustrato coco 70 % + perlita 30 %", "Substrate: 70 % coir + 30 % perlite", "—"),
        ("1", "Bomba sumergible", "Submersible pump", "12 V CC · 240 L/h"),
        ("1", "Manguera PE 13 mm + araña de 4 goteros", "13 mm PE hose + 4-way drip manifold", "4 × 2 L/h"),
        ("1", "Retorno pasamuros maceta → depósito", "Pot → tank drain bulkhead", "Ø25"),
        ("6", "Perfil aluminio 2020 negro", "Black 2020 aluminium extrusion", "2×1900 · 2×420 · 2×550"),
        ("1", "Tutor tomatero galvanizado, 3 aros", "Galvanised tomato cage, 3 rings", "Ø4 · 1250"),
        ("1", "Barra LED espectro completo (UV_LIGHT)", "Full-spectrum LED bar (UV_LIGHT)", "450 mm · 30 W"),
        ("1", "Ventilador de pinza (FAN)", "Clip fan (FAN)", "Ø150 · 5 V"),
        ("1", "Humidificador ultrasónico (HUMIDIFIER)", "Ultrasonic humidifier (HUMIDIFIER)", "2 L"),
        ("1", "Sensor de humedad capacitivo v1.2", "Capacitive moisture sensor v1.2", "ADC GPIO32"),
    ]
    + _COMMON_TAIL,
    "nft": [
        ("6", "Tubo PVC sanitario 110 mm", "110 mm PVC drain pipe", "1500 · e = 2,2"),
        ("12", "Tapón PVC 110 mm", "110 mm PVC end cap", "Ø116"),
        ("36", 'Canastilla de red 2"', '2" net cup', "Ø52 · h 50"),
        ("1", "Depósito HDPE negro 700×420×230", "Black HDPE tank 700×420×230", "50 L útiles / usable"),
        ("1", "Bomba sumergible", "Submersible pump", "12 V CC · 600 L/h"),
        ("1", "Montante PE 25 mm + 6 válvulas de 16 mm", "25 mm PE riser + 6 × 16 mm valves", "1–2 L/min por canal"),
        ("1", "Bajante de retorno PVC 40 mm", "40 mm PVC return drop", "con codos / with elbows"),
        ("22", "Perfil aluminio 2020 negro", "Black 2020 aluminium extrusion", "4×1880 · 8×1420 · 10×400"),
        ("12", "Silleta de tubo (pendiente 2 %)", "Pipe saddle (2 % slope)", "h 11 / 39"),
        ("3", "Barra LED espectro completo (UV_LIGHT)", "Full-spectrum LED bar (UV_LIGHT)", "1200 mm · 40 W"),
        ("1", "Ventilador de pinza (FAN)", "Clip fan (FAN)", "Ø150 · 5 V"),
        ("1", "Humidificador ultrasónico (HUMIDIFIER)", "Ultrasonic humidifier (HUMIDIFIER)", "2 L"),
    ]
    + _COMMON_TAIL,
    "tower": [
        ("1", "Depósito cilíndrico HDPE", "Round HDPE tank", "Ø520×380 · 60 L"),
        ("1", "Columna PVC 160 mm con tapa", "160 mm PVC column with cap", "1500 · e = 3,2"),
        ("24", 'Bolsillo PVC 2" a 45°', '2" PVC pocket at 45°', "Ø63 · 110"),
        ("24", 'Canastilla de red 2" + coco', '2" net cup + coir', "Ø52 · h 50"),
        ("1", 'Bomba sumergible + tubo interior ½"', 'Submersible pump + ½" inner riser', "800 L/h · 1,6 m"),
        ("1", "Difusor de cabeza (riego por gravedad)", "Top spray head (gravity trickle)", "—"),
        ("9", "Perfil aluminio 2020 negro", "Black 2020 aluminium extrusion", "3×2020 · 6×970"),
        ("3", "Barra LED vertical (UV_LIGHT)", "Vertical LED bar (UV_LIGHT)", "1400 mm · 45 W"),
        ("1", "Ventilador de pinza (FAN)", "Clip fan (FAN)", "Ø150 · 5 V"),
        ("1", "Humidificador ultrasónico (HUMIDIFIER)", "Ultrasonic humidifier (HUMIDIFIER)", "2 L"),
        ("1", "Sensor de humedad capacitivo v1.2", "Capacitive moisture sensor v1.2", "en un bolsillo"),
    ]
    + _COMMON_TAIL,
    "raft": [
        ("1", "Tina HDPE negra con ceja", "Black HDPE tub with lip", "1000×600×260 · 115 L"),
        ("1", "Balsa de poliestireno alimentario", "Food-grade polystyrene raft", "960×560×30"),
        ("15", 'Canastilla de red 2"', '2" net cup', "Ø52 · paso 180×170"),
        ("1", "Bomba de aire (canal WATER_PUMP)", "Air pump (WATER_PUMP channel)", "6 L/min · 2 salidas"),
        ("2", "Difusor de barra", "Air-stone bar", "Ø25×300"),
        ("1", "Mesa de perfil 2040 con repisa", "2040 extrusion table with shelf", "1000×600×700"),
        ("1", "Tablero fenólico y repisa", "Phenolic deck and shelf", "15 / 12 mm"),
        ("5", "Perfil aluminio 2020 (pórtico)", "2020 extrusion (gantry)", "2×1600 · 3×1090"),
        ("1", "Panel LED tipo quantum board (UV_LIGHT)", "Quantum-board LED panel (UV_LIGHT)", "600×300 · 100 W"),
        ("1", "Ventilador de pinza (FAN)", "Clip fan (FAN)", "Ø150 · 5 V"),
        ("1", "Humidificador ultrasónico (HUMIDIFIER)", "Ultrasonic humidifier (HUMIDIFIER)", "2 L"),
    ]
    + _COMMON_TAIL,
}

NOTES = {
    "pot": {
        "es": [
            "Riego por goteo recirculante: la bomba (WATER_PUMP) alimenta 4 goteros de 2 L/h y el drenaje vuelve al depósito.",
            "Ciclos del agente: 10 s preventivo, 15 s aviso y 30 s crítico, con 10 min de enfriamiento.",
            "Luz a 1700 mm del suelo; subirla 50 mm por semana a medida que crece la planta.",
            "Tutor: amarrar el tallo principal cada 25 cm; podar chupones en tomate.",
        ],
        "en": [
            "Recirculating drip: the pump (WATER_PUMP) feeds four 2 L/h drippers and the drain returns to the tank.",
            "Agent cycles: 10 s preventive, 15 s warning and 30 s critical, with a 10 min cooldown.",
            "Light 1700 mm above the floor; raise it 50 mm a week as the plant grows.",
            "Cage: tie the main stem every 25 cm; remove tomato suckers.",
        ],
    },
    "nft": {
        "es": [
            "Pendiente de los canales 2 % (30 mm en 1500 mm): entrada a la derecha, salida a la izquierda.",
            "Caudal por canal 1–2 L/min; lámina de solución de 3–5 mm. La bomba corre en ciclos del agente.",
            "36 plantas a 220 mm entre centros; una barra LED por nivel a 150–180 mm del dosel.",
            "Retorno por gravedad en PVC 40 mm hasta el pasamuros lateral del depósito.",
        ],
        "en": [
            "Channel slope 2 % (30 mm over 1500 mm): inlet on the right, outlet on the left.",
            "Flow 1–2 L/min per channel; 3–5 mm solution film. The pump runs in agent cycles.",
            "36 plants at 220 mm centres; one LED bar per level 150–180 mm above the canopy.",
            "Gravity return through 40 mm PVC to the tank side bulkhead.",
        ],
    },
    "tower": {
        "es": [
            'La bomba sube la solución por el tubo interior de ½" y cae por gravedad sobre los 24 bolsillos.',
            "Bolsillos a 45°, 4 por nivel, girados 45° entre niveles para no darse sombra.",
            "Tres barras LED verticales a 560 mm del eje iluminan la torre de forma pareja.",
            "Sustrato de coco en las canastillas: el sensor capacitivo va en un bolsillo del nivel medio.",
        ],
        "en": [
            'The pump lifts the solution up the ½" inner riser and it trickles down over the 24 pockets.',
            "Pockets at 45°, four per level, rotated 45° between levels so they do not shade each other.",
            "Three vertical LED bars 560 mm from the axis light the tower evenly.",
            "Coir in the net cups: the capacitive sensor sits in a mid-level pocket.",
        ],
    },
    "raft": {
        "es": [
            "Cultivo en aguas profundas: lámina de 200 mm aireada por dos difusores en el fondo.",
            "La bomba de aire usa el canal WATER_PUMP; en balsa el agente la ciclará para oxigenar.",
            "15 plantas a 180 × 170 mm; el panel LED a 450 mm de la balsa.",
            "Equipos en la repisa inferior, fuera del alcance de salpicaduras.",
        ],
        "en": [
            "Deep-water culture: 200 mm of solution aerated by two air stones on the bottom.",
            "The air pump uses the WATER_PUMP channel; on a raft the agent cycles it to oxygenate.",
            "15 plants at 180 × 170 mm; the LED panel 450 mm above the raft.",
            "Equipment sits on the lower shelf, away from splashes.",
        ],
    },
}

# Unidad de control: pines reales del prototipo físico (SmartPot-IoT, feature board-physical).
WIRING = [
    ("GPIO21 / GPIO22", "I²C0 SDA / SCL", "TCA9548A 0x70 → 3 × BME280 0x76 · BH1750 0x23"),
    ("GPIO17 / GPIO16", "I²C1 SDA / SCL", "LCD2004 + PCF8574 0x27"),
    ("GPIO34", "ADC1", "TDS"),
    ("GPIO35", "ADC1", "pH"),
    ("GPIO32", "ADC1", "Humedad de sustrato / Substrate moisture"),
    ("GPIO25", "Relé 1 / Relay 1", "WATER_PUMP"),
    ("GPIO26", "Relé 2 / Relay 2", "UV_LIGHT"),
    ("GPIO27", "Relé 3 / Relay 3", "FAN"),
    ("GPIO5", "Relé 4 / Relay 4", "HUMIDIFIER"),
]

CONTROL_BOM = [
    ("1", "Caja ABS IP65 con tapa transparente", "IP65 ABS enclosure", "200×150×75"),
    ("1", "ESP32-DevKitC (ESP32-WROOM-32E)", "ESP32-DevKitC (ESP32-WROOM-32E)", "3,3 V"),
    ("1", "Módulo de 4 relés con optoacoplador", "4-channel opto-isolated relay module", "5 V · 10 A"),
    ("1", "Multiplexor I²C TCA9548A", "TCA9548A I²C multiplexer", "0x70"),
    ("1", "Pantalla LCD2004 con PCF8574", "LCD2004 display with PCF8574", "0x27"),
    ("1", "Fuente 12 V 5 A + reductor 5 V 3 A", "12 V 5 A PSU + 5 V 3 A buck", "—"),
    ("4", "Prensaestopas PG9", "PG9 cable glands", "Ø4–8"),
    ("1", "Regleta de bornes", "Terminal strip", "12 vías / ways"),
]


# --- Comercial -------------------------------------------------------------------------

# Línea de tiempo del comercial en cuadros a 24 cps: unidad, armado, rayos X, encendido, cierre y fin.
# Comercial en siete actos a 24 cps: inicio de cada acto y cuadro final.
AD_ACTS = (1, 169, 385, 601, 769, 1033, 1177, 1296)
AD_FPS = 24

# Qué detecta el agente en cada sistema, cómo se ve en el LCD antes de actuar y qué relé conmuta primero.
AD_STORY = {
    "pot": {
        "roots": "pot",
        "water": "drip",
        "variable": "soilMoisture",
        "before": {"soilMoisture": 28},
        "states": (("-", "L", "-"), ("P", "L", "F")),
        "relays": (0, 1, 2),
    },
    "tower": {
        "roots": "tower",
        "water": "spray",
        "variable": "soilMoisture",
        "before": {"soilMoisture": 31},
        "states": (("-", "L", "-"), ("P", "L", "F")),
        "relays": (0, 1, 2),
    },
    "nft": {
        "roots": "nft",
        "water": "film",
        "variable": "temperature",
        "before": {"temperature": 29.6},
        "states": (("P", "L", "-"), ("P", "L", "F")),
        "relays": (2, 0, 1),
    },
    "raft": {
        "roots": "raft",
        "water": "bubbles",
        "variable": "brightness",
        "before": {"brightness": 160},
        "states": (("P", "-", "-"), ("P", "L", "F")),
        "relays": (1, 0, 2),
    },
}


def ad_captions(key):
    """Rótulos bilingües del comercial: [(inicio_s, fin_s, {"es": (título, subtítulo), "en": (...)})].

    Títulos cortos (≤ 22 caracteres) para que quepan en el formato vertical.
    """
    a1, a2, a3, a4, a5, a6, a7, end = AD_ACTS
    name = SYSTEMS[key]["name"]
    soil = key in ("pot", "tower")

    def secs(frame):
        return round((frame - 1) / AD_FPS, 2)

    sense = "pH, TDS, sustrato, luz y clima, en vivo" if soil else "pH, TDS, luz y clima, en vivo"
    sense_en = "pH, TDS, substrate, light and climate, live" if soil else "pH, TDS, light and climate, live"
    respond = {
        "pot": ("Sustrato seco: goteo directo a las raíces", "Dry substrate: drip straight to the roots"),
        "tower": ("Sustrato seco: riego desde la cima", "Dry substrate: watering from the top"),
        "nft": ("Calor: ventilador y película de agua", "Heat: fan on, water film flowing"),
        "raft": ("Poca luz: luz de cultivo y aire", "Low light: grow light and air on"),
    }[key]
    return [
        (secs(a1 + 12), secs(a2 - 8), {"es": ("SmartPot", name["es"]), "en": ("SmartPot", name["en"])}),
        (
            secs(a2 + 20),
            secs(a3 - 10),
            {"es": ("Siente cada variable", sense), "en": ("Senses every variable", sense_en)},
        ),
        (
            secs(a3 + 16),
            secs(a4 - 10),
            {
                "es": ("Un ESP32 en el centro", "Filtra cada lectura y la muestra en pantalla"),
                "en": ("An ESP32 at the core", "Filters every reading and shows it on screen"),
            },
        ),
        (
            secs(a4 + 14),
            secs(a5 - 8),
            {
                "es": ("Viaja cifrado", "MQTT sobre TLS 1.3 hasta el agente SmartPot"),
                "en": ("Encrypted in transit", "MQTT over TLS 1.3 to the SmartPot agent"),
            },
        ),
        (
            secs(a5 + 20),
            secs(a6 - 10),
            {"es": ("Actúa por sí solo", respond[0]), "en": ("Acts on its own", respond[1])},
        ),
        (
            secs(a6 + 12),
            secs(a7 - 8),
            {
                "es": ("Crece en su punto", "Agua, nutrientes y luz justo donde hacen falta"),
                "en": ("Grows right on point", "Water, nutrients and light right where needed"),
            },
        ),
        (secs(a7 + 30), secs(end), {"es": ("SmartPot", "smartpot.app"), "en": ("SmartPot", "smartpot.app")}, "end"),
    ]
