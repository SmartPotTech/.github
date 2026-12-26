"""Single source of truth for the macro shots: ids, durations, systems, captions and catalog metadata."""

# Fuente única de las tomas: la usan el render, el montaje, el catálogo y los documentos.
# Cada dato numérico sale del firmware o de la API (ver SCRIPT_ES_EN.md, tabla de fuentes).

FPS = 24
SIZES = {"desktop": (1920, 1080), "mobile": (1080, 1920)}

ALL = ("pot", "nft", "tower", "raft")
FORMATS = ("desktop", "mobile")
LANGS = ("es", "en")
SOIL = ("pot", "tower")


def _shot(
    kind, seconds, title, text, systems=ALL, part=None, channel=None, fields=None, spp=16, poster=0.6, narration=None
):
    # narration es opcional: {"es": "...", "en": "..."}; si existe, los subtítulos del comercial la añaden al rótulo.
    # fields: campos de telemetría que muestra la línea técnica del rótulo; por defecto, solo channel.
    return {
        "kind": kind,
        "seconds": seconds,
        "title": {"es": title[0], "en": title[1]},
        "text": {"es": text[0], "en": text[1]},
        "systems": systems,
        "part": part,
        "channel": channel,
        "fields": fields or ((channel,) if channel else ()),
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
        narration={
            "es": "El bulbo de vidrio intercambia iones de hidrógeno con la solución: así se mide la acidez.",
            "en": "The glass bulb trades hydrogen ions with the solution: that is how acidity is measured.",
        },
    ),
    "tds": _shot(
        "sensor",
        8,
        ("Sensor TDS", "TDS sensor"),
        ("Dos electrodos miden los nutrientes disueltos", "Two electrodes measure dissolved nutrients"),
        channel="tds",
        narration={
            "es": "Entre dos electrodos, los iones disueltos conducen la corriente: más nutrientes, más conductividad.",
            "en": "Between two electrodes, dissolved ions carry the current: more nutrients, more conductivity.",
        },
    ),
    "soil": _shot(
        "sensor",
        8,
        ("Humedad del sustrato", "Substrate moisture"),
        ("Un campo eléctrico siente el agua entre las raíces", "An electric field senses water among the roots"),
        systems=SOIL,
        channel="soilMoisture",
        narration={
            "es": "Sin tocar el agua, un campo eléctrico nota cuánta humedad queda entre las raíces.",
            "en": "Without touching the water, an electric field senses how much moisture is left among the roots.",
        },
    ),
    "light": _shot(
        "sensor",
        7,
        ("Sensor de luz", "Light sensor"),
        ("Un fotodiodo mide la luz que recibe la planta", "A photodiode measures the light the plant gets"),
        channel="brightness",
        narration={
            "es": "Un fotodiodo cuenta la luz que llega a las hojas, en lux.",
            "en": "A photodiode counts the light reaching the leaves, in lux.",
        },
    ),
    "climate": _shot(
        "sensor",
        8,
        ("Temperatura, humedad y presión", "Temperature, humidity, pressure"),
        ("Un chip bajo el abrigo ventilado", "One chip inside the ventilated shield"),
        channel="temperature",
        fields=("temperature", "humidity", "atmosphere"),
        # 24 spp: el techo del abrigo, iluminado solo por fugas, se ve manchado a 16 spp
        spp=24,
        narration={
            "es": "Dentro del abrigo ventilado, un solo chip lee temperatura, humedad y presión.",
            "en": "Inside the vented shield, a single chip reads temperature, humidity and pressure.",
        },
    ),
    # --- Unidad de control
    "board": _shot(
        "controller",
        9,
        ("Dentro de la unidad", "Inside the control unit"),
        ("El ESP32 reúne y envía lecturas cada 30 s", "The ESP32 gathers and sends readings every 30 s"),
        narration={
            "es": "El ESP32 reúne las lecturas cada 30 segundos y las envía cifradas con TLS 1.3.",
            "en": "The ESP32 gathers the readings every 30 seconds and sends them encrypted over TLS 1.3.",
        },
    ),
    "lcd": _shot(
        "controller",
        6,
        ("Todo a la vista", "Everything in view"),
        ("P, L, F y H: los actuadores encendidos", "P, L, F and H: the actuators that are on"),
        narration={
            "es": "En la pantalla, la P avisa que la bomba está encendida.",
            "en": "On the display, the P shows that the pump is on.",
        },
    ),
    "relay": _shot(
        "controller",
        7,
        ("El relé cierra", "The relay closes"),
        ("Órdenes de 1 a 3600 s, cada una confirmada", "Commands of 1 to 3600 s, each one confirmed"),
        narration={
            "es": "Llega una orden: el relé cierra y el equipo confirma que la ejecutó.",
            "en": "A command arrives: the relay closes and the device confirms it ran.",
        },
    ),
    # --- Actuadores
    "pump": _shot(
        "actuator",
        8,
        ("Bomba de agua", "Water pump"),
        ("El rodete empuja la solución nutritiva", "The impeller drives the nutrient solution"),
        systems=("pot", "nft", "tower"),
        channel="WATER_PUMP",
        narration={
            "es": "El rodete arranca y empuja la solución. Sin conexión, se apaga sola a los 300 segundos.",
            "en": "The impeller spins up and drives the solution. Offline, it stops by itself after 300 seconds.",
        },
    ),
    "valve": _shot(
        "actuator",
        9,
        ("La válvula se abre", "The valve opens"),
        ("El agua entra a presión por el conducto", "Water rushes in through the conduit"),
        systems=("pot", "nft", "tower"),
        channel="WATER_PUMP",
        narration={
            "es": "La válvula se abre y el agua corre a presión hacia el cultivo.",
            "en": "The valve opens and the water rushes on toward the crop.",
        },
    ),
    "drip": _shot(
        "actuator",
        8,
        ("Gota a gota", "Drop by drop"),
        ("Cuatro goteros de 2 L/h sobre las raíces", "Four 2 L/h drippers over the roots"),
        systems=("pot",),
        channel="WATER_PUMP",
        narration={
            "es": "Cuatro goteros de dos litros por hora entregan el agua junto al tallo, gota a gota.",
            "en": "Four drippers of two litres an hour deliver the water by the stem, drop by drop.",
        },
    ),
    "film": _shot(
        "actuator",
        8,
        ("Película de agua", "Water film"),
        ("De 3 a 5 mm de solución bajo las raíces", "3 to 5 mm of solution under the roots"),
        systems=("nft",),
        channel="WATER_PUMP",
        narration={
            "es": "Una lámina de tres a cinco milímetros corre bajo las raíces: beben abajo y respiran arriba.",
            "en": "A three-to-five-millimetre film runs under the roots: they drink below, breathe above.",
        },
    ),
    "cascade": _shot(
        "actuator",
        8,
        ("Cascada interior", "Inner cascade"),
        ("El agua cae por la torre y riega 24 plantas", "Water falls down the tower to 24 plants"),
        systems=("tower",),
        channel="WATER_PUMP",
        narration={
            "es": "El agua sube por el centro y baja en cascada por las veinticuatro plantas.",
            "en": "Water climbs the core of the tower and cascades down through its twenty-four plants.",
        },
    ),
    "bubbles": _shot(
        "actuator",
        8,
        ("Oxígeno a las raíces", "Oxygen for the roots"),
        ("El difusor libera columnas de burbujas", "The air stone releases columns of bubbles"),
        systems=("raft",),
        channel="WATER_PUMP",
        narration={
            "es": "En la balsa, el difusor llena el agua de oxígeno para las raíces.",
            "en": "On the raft, the air stone fills the water with oxygen for the roots.",
        },
    ),
    "growlight": _shot(
        "actuator",
        8,
        ("Luz de cultivo", "Grow light"),
        ("Diodos y lentes que iluminan cada hoja", "Diodes and lenses that light every leaf"),
        channel="UV_LIGHT",
        narration={
            "es": "La luz de cultivo enciende sus diodos y las lentes reparten la luz sobre cada hoja.",
            "en": "The grow light switches on its diodes and the lenses spread the light over every leaf.",
        },
    ),
    "fan": _shot(
        "actuator",
        7,
        ("Ventilador", "Fan"),
        ("El aire renueva el follaje y disipa el calor", "Moving air refreshes the canopy and sheds heat"),
        channel="FAN",
        spp=24,
        narration={
            "es": "El ventilador renueva el aire; el asistente deja diez minutos entre acciones automáticas.",
            "en": "The fan refreshes the air; the assistant leaves ten minutes between automatic actions.",
        },
    ),
    "humidifier": _shot(
        "actuator",
        9,
        ("Humidificador", "Humidifier"),
        ("Un disco ultrasónico convierte agua en niebla", "An ultrasonic disc turns water into mist"),
        channel="HUMIDIFIER",
        # 24 spp: la niebla de baja opacidad sigue granulada a 16 spp
        spp=24,
        narration={
            "es": "En el prototipo físico, un disco ultrasónico convierte el agua en niebla, con apagado de seguridad.",
            "en": "On the physical prototype, an ultrasonic disc turns water into mist, with a safety cut-off.",
        },
    ),
    "phdoser": _shot(
        "actuator",
        9,
        ("Dosificador de pH", "pH doser"),
        ("Diseño previsto: los rodillos empujan cada dosis", "Planned design: the rollers push each dose"),
        channel="PH_DOSER",
        narration={
            "es": "Diseño previsto: unos rodillos empujan una dosis medida para corregir el pH.",
            "en": "Planned design: rollers push a measured dose to correct the pH.",
        },
    ),
    "nutrient": _shot(
        "actuator",
        9,
        ("Dosificador de nutrientes", "Nutrient doser"),
        ("Diseño previsto: máximo 3 dosis automáticas al día", "Planned design: at most 3 automatic doses a day"),
        channel="NUTRIENT_DOSER",
        narration={
            "es": "También previsto: nutrientes en dosis, como máximo tres automáticas al día.",
            "en": "Also planned: nutrient doses, at most three automatic ones a day.",
        },
    ),
}

# --- Comercial extendido
FADE = 0.6  # segundos de fundido encadenado entre tomas
HEROES = ("open", "grow", "close")
# Duración de las tomas de sistema completo; bobkit la pasa a cada escena como DUR.
HERO_SECONDS = {"open": 7, "grow": 6, "close": 6}
# Muestras por píxel de las tomas de sistema que no usan 16. grow_nft: el fondo muy desenfocado (apertura 0,2)
# deja manchas del eliminador de ruido a 16 spp.
HERO_SPP = {"grow_nft": 24}
# Escenas que bob-gpu no reproduce igual que la CPU (bob/GPU_EVALUATION.md): solo las renderiza la CPU.
CPU_ONLY = frozenset()
DELIVERY = {"pot": "drip", "nft": "film", "tower": "cascade", "raft": "bubbles"}
GROW = {
    "es": ("Crece en su punto", "Agua, nutrientes y luz cuando hacen falta"),
    "en": ("Growing just right", "Water, nutrients and light when needed"),
}
CLOSING = {
    "es": ("Tu cultivo, a la vista", "smartpot.app"),
    "en": ("Your crop, in view", "smartpot.app"),
}
# Locución de las tomas de sistema completo (las macro la llevan en SHOTS).
HERO_NARRATION = {
    "open": {
        "es": "Esto es SmartPot: un cultivo conectado que mide, decide y actúa. Entremos.",
        "en": "This is SmartPot: a connected crop that measures, decides and acts. Let's go inside.",
    },
    "grow": {
        "es": "Agua, nutrientes y luz, justo cuando hacen falta.",
        "en": "Water, nutrients and light, right when they are needed.",
    },
    "close": {
        "es": "SmartPot. Tu cultivo, a la vista en smartpot.app.",
        "en": "SmartPot. Your crop, in view at smartpot.app.",
    },
}


# Actos del comercial; "delivery" es la toma de riego propia de cada sistema (DELIVERY).
ACTS = (
    ("sense", ("ph", "tds", "soil", "light", "climate")),
    ("decide", ("board", "relay", "lcd")),
    ("water", ("pump", "valve", "delivery", "phdoser", "nutrient")),
    ("air", ("growlight", "fan", "humidifier")),
)
# Nombre de cada acto: lo usan la marca de capítulo del comercial (make_film.py) y los documentos (make_docs.py).
ACT_NAMES = {
    "open": {"es": "Apertura", "en": "Opening"},
    "sense": {"es": "Sentir", "en": "Sense"},
    "decide": {"es": "Decidir", "en": "Decide"},
    "water": {"es": "Agua y química", "en": "Water and chemistry"},
    "air": {"es": "Aire y luz", "en": "Air and light"},
    "grow": {"es": "Crecer", "en": "Grow"},
    "close": {"es": "Cierre", "en": "Closing"},
}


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


def gpu_ok(shot):
    """Si la tarjeta gráfica puede renderizar la toma: da la misma imagen que la CPU con la misma semilla."""
    return shot not in CPU_ONLY


def spp(shot):
    """Muestras por píxel del render final de una toma: las de SHOTS, HERO_SPP o 16."""
    return SHOTS[shot]["spp"] if shot in SHOTS else HERO_SPP.get(shot, 16)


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


def narration(shot, lang):
    """Locución de una toma en un idioma, o None si no tiene."""
    data = SHOTS[shot]["narration"] if shot in SHOTS else HERO_NARRATION.get(shot.split("_")[0])
    return (data or {}).get(lang)
