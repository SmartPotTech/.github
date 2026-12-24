"""Single source of truth for the macro shots: ids, durations, systems, captions and catalog metadata."""

# Fuente única de las tomas: la usan el render, el montaje, el catálogo y los documentos.
# Cada dato numérico sale del firmware o de la API (ver SCRIPT_ES_EN.md, tabla de fuentes).

FPS = 24
SIZES = {"desktop": (1920, 1080), "mobile": (1080, 1920)}

ALL = ("pot", "nft", "tower", "raft")
FORMATS = ("desktop", "mobile")
LANGS = ("es", "en")
SOIL = ("pot", "tower")


def _shot(kind, seconds, title, text, systems=ALL, part=None, channel=None, spp=16, poster=0.6, narration=None):
    # narration es opcional: {"es": "...", "en": "..."}; si existe, los subtítulos del comercial la añaden al rótulo.
    return {
        "kind": kind,
        "seconds": seconds,
        "title": {"es": title[0], "en": title[1]},
        "text": {"es": text[0], "en": text[1]},
        "systems": systems,
        "part": part,
        "channel": channel,
        "spp": spp,
        "poster": poster,
        "narration": narration,
    }


SHOTS = {
    # --- Sensores
    "ph": _shot(
        "sensor",
        8,
        ("Sensor de pH", "pH sensor"),
        ("El vidrio del bulbo capta los iones de hidrógeno", "The glass bulb picks up hydrogen ions"),
        channel="ph",
    ),
    "tds": _shot(
        "sensor",
        8,
        ("Sensor TDS", "TDS sensor"),
        ("Dos electrodos miden los nutrientes disueltos", "Two electrodes measure dissolved nutrients"),
        channel="tds",
    ),
    "soil": _shot(
        "sensor",
        8,
        ("Humedad del sustrato", "Substrate moisture"),
        ("Un campo eléctrico siente el agua entre las raíces", "An electric field senses water among the roots"),
        systems=SOIL,
        channel="soilMoisture",
    ),
    "light": _shot(
        "sensor",
        7,
        ("Sensor de luz", "Light sensor"),
        ("Un fotodiodo mide la luz que recibe la planta", "A photodiode measures the light the plant gets"),
        channel="brightness",
    ),
    "climate": _shot(
        "sensor",
        8,
        ("Temperatura, humedad y presión", "Temperature, humidity, pressure"),
        ("Un chip bajo el abrigo ventilado", "One chip inside the ventilated shield"),
        channel="temperature",
    ),
    # --- Unidad de control
    "board": _shot(
        "controller",
        9,
        ("Dentro de la unidad", "Inside the control unit"),
        ("El ESP32 reúne y envía lecturas cada 30 s", "The ESP32 gathers and sends readings every 30 s"),
    ),
    "lcd": _shot(
        "controller",
        6,
        ("Todo a la vista", "Everything in view"),
        ("P, L, F y H: los actuadores encendidos", "P, L, F and H: the actuators that are on"),
    ),
    "relay": _shot(
        "controller",
        7,
        ("El relé cierra", "The relay closes"),
        ("Las órdenes con tiempo duran de 1 a 3600 s", "Timed commands run from 1 to 3600 s"),
    ),
    # --- Actuadores
    "pump": _shot(
        "actuator",
        8,
        ("Bomba de agua", "Water pump"),
        ("El rodete empuja la solución nutritiva", "The impeller drives the nutrient solution"),
        systems=("pot", "nft", "tower"),
        channel="WATER_PUMP",
    ),
    "valve": _shot(
        "actuator",
        9,
        ("La válvula se abre", "The valve opens"),
        ("El agua entra a presión por el conducto", "Water rushes in through the conduit"),
        systems=("pot", "nft", "tower"),
        channel="WATER_PUMP",
    ),
    "drip": _shot(
        "actuator",
        8,
        ("Gota a gota", "Drop by drop"),
        ("Cuatro goteros de 2 L/h sobre las raíces", "Four 2 L/h drippers over the roots"),
        systems=("pot",),
        channel="WATER_PUMP",
    ),
    "film": _shot(
        "actuator",
        8,
        ("Película de agua", "Water film"),
        ("De 3 a 5 mm de solución bajo las raíces", "3 to 5 mm of solution under the roots"),
        systems=("nft",),
        channel="WATER_PUMP",
    ),
    "cascade": _shot(
        "actuator",
        8,
        ("Cascada interior", "Inner cascade"),
        ("El agua cae por la torre y riega 24 plantas", "Water falls down the tower to 24 plants"),
        systems=("tower",),
        channel="WATER_PUMP",
    ),
    "bubbles": _shot(
        "actuator",
        8,
        ("Oxígeno a las raíces", "Oxygen for the roots"),
        ("El difusor libera columnas de burbujas", "The air stone releases columns of bubbles"),
        systems=("raft",),
        channel="WATER_PUMP",
    ),
    "growlight": _shot(
        "actuator",
        8,
        ("Luz de cultivo", "Grow light"),
        ("Diodos y lentes que iluminan cada hoja", "Diodes and lenses that light every leaf"),
        channel="UV_LIGHT",
    ),
    "fan": _shot(
        "actuator",
        7,
        ("Ventilador", "Fan"),
        ("El aire renueva el follaje y disipa el calor", "Moving air refreshes the canopy and sheds heat"),
        channel="FAN",
        spp=24,
    ),
    "humidifier": _shot(
        "actuator",
        9,
        ("Humidificador", "Humidifier"),
        ("Un disco ultrasónico convierte agua en niebla", "An ultrasonic disc turns water into mist"),
        channel="HUMIDIFIER",
    ),
    "phdoser": _shot(
        "actuator",
        9,
        ("Dosificador de pH", "pH doser"),
        ("Opcional: los rodillos empujan cada dosis", "Optional: the rollers push each dose"),
        channel="PH_DOSER",
    ),
    "nutrient": _shot(
        "actuator",
        9,
        ("Dosificador de nutrientes", "Nutrient doser"),
        ("Opcional: máximo 3 dosis automáticas al día", "Optional: at most 3 automatic doses a day"),
        channel="NUTRIENT_DOSER",
    ),
}

# --- Comercial extendido
FADE = 0.6  # segundos de fundido encadenado entre tomas
HEROES = ("open", "grow", "close")
# Duración de las tomas de sistema completo; bobkit la pasa a cada escena como DUR.
HERO_SECONDS = {"open": 7, "grow": 6, "close": 6}
DELIVERY = {"pot": "drip", "nft": "film", "tower": "cascade", "raft": "bubbles"}
GROW = {
    "es": ("Crece en su punto", "Agua, nutrientes y luz cuando hacen falta"),
    "en": ("Growing just right", "Water, nutrients and light when needed"),
}
CLOSING = {
    "es": ("Tu cultivo, a la vista", "smartpot.app"),
    "en": ("Your crop, in view", "smartpot.app"),
}


# Actos del comercial; "delivery" es la toma de riego propia de cada sistema (DELIVERY).
ACTS = (
    ("sense", ("ph", "tds", "soil", "light", "climate")),
    ("decide", ("board", "relay", "lcd")),
    ("water", ("pump", "valve", "delivery", "phdoser", "nutrient")),
    ("air", ("growlight", "fan", "humidifier")),
)


def act_of(shot):
    """Acto al que pertenece una toma: open, sense, decide, water, air, grow o close."""
    kind = shot.split("_")[0]
    if kind in HEROES:
        return kind
    for act, shots in ACTS:
        if shot in shots or (shot in DELIVERY.values() and "delivery" in shots):
            return act
    raise KeyError(shot)


def macro_order():
    """Todas las tomas macro en el orden del comercial; las de riego van juntas en su lugar."""
    out = []
    for _act, shots in ACTS:
        for shot in shots:
            out += [DELIVERY[key] for key in ALL] if shot == "delivery" else [shot]
    return out


def sequence(key):
    """Orden del comercial: del conjunto a cada sensor, de la orden al actuador, y de vuelta al cultivo."""
    # Cinco actos: sentir, decidir, agua y química, aire y luz, crecer.
    order = [DELIVERY[key] if s == "delivery" else s for _act, shots in ACTS for s in shots]
    return ["open_" + key, *[s for s in order if key in SHOTS[s]["systems"]], "grow_" + key, "close_" + key]


def seconds(shot):
    """Duración de una toma del comercial: macro (SHOTS) o de sistema completo (HERO_SECONDS)."""
    return SHOTS[shot]["seconds"] if shot in SHOTS else HERO_SECONDS[shot.split("_")[0]]


def timeline(key):
    """Tramos del comercial de un sistema: [(toma, inicio, fin)] en segundos; cada toma pisa FADE a la anterior."""
    out, at = [], 0.0
    for shot in sequence(key):
        out.append((shot, round(at, 4), round(at + seconds(shot), 4)))
        at += seconds(shot) - FADE
    return out


def film_seconds(key):
    """Duración exacta del comercial extendido de un sistema."""
    return timeline(key)[-1][2]
