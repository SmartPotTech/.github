"""Builds bob/SHOT_BIBLE.md and bob/SCRIPT_ES_EN.md from shots.py, the shot cards and the system names.

Usage (from docs/hardware):
  python bob/tools/make_docs.py            write both documents
  python bob/tools/make_docs.py --check    exit 1 if a document is out of date or a card is missing; writes nothing
  python bob/tools/make_docs.py --sources  also check that every cited source still holds its claim
                                           (needs the sibling repositories next to .github)

Cards live in bob/cards/<id>.md: an `### EN` table and an `### ES` table, written by the artist of each shot.
"""

# Los dos documentos son derivados: se editan shots.py y las fichas, nunca el Markdown generado.

import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BOB = os.path.dirname(HERE)
ROOT = os.path.dirname(BOB)
REPOS = os.path.dirname(os.path.dirname(os.path.dirname(ROOT)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "blender"))

from smartpot_hw import spec  # noqa: E402

from shots import (  # noqa: E402
    ACT_NAMES,
    ACTS,
    ALL,
    CLOSING,
    DELIVERY,
    FADE,
    FPS,
    GROW,
    HERO_SECONDS,
    HEROES,
    SHOTS,
    film_seconds,
    macro_order,
    narration,
    sequence,
    timeline,
)

BIBLE = os.path.join(BOB, "SHOT_BIBLE.md")
SCRIPT = os.path.join(BOB, "SCRIPT_ES_EN.md")
CARDS = os.path.join(BOB, "cards")
LANGS = ("en", "es")
# Ritmo de locución cómodo: más palabras por segundo que esto suena apurado.
PACE = {"en": 2.6, "es": 2.8}

PALETTE = (
    ("leaf-950", "#06281C", "deep backgrounds, world horizon", "fondos profundos, horizonte"),
    ("leaf-900", "#0B3D2B", "world top, studio backdrop", "cielo del mundo, fondo de estudio"),
    ("leaf-700", "#067A52", "primary, caption bar", "primario, barra de rótulos"),
    ("leaf-500", "#00B074", "brand, signals, cations, exchange spots", "marca, señales, cationes, intercambio"),
    ("leaf-100", "#DDF5EA", "tints, air ribbons, caption body", "tintes, cintas de aire, texto de rótulos"),
    ("water-500", "#2D9CDB", "water, flow, anions", "agua, caudal, aniones"),
    ("water-700", "#1F6FA0", "deep water", "agua profunda"),
    ("sun-500", "#F2B632", "light, H+ ions, warnings", "luz, iones H+, avisos"),
    ("clay-500", "#D9734E", "pot, net cups, warm accent", "maceta, canastillas, acento cálido"),
    ("danger-500", "#D64545", "pH down solution, faults", "solución de pH−, fallos"),
    ("ink", "#17261F", "text on light", "texto sobre claro"),
    ("surface", "#F2F7F4", "caption title on dark", "título de rótulo sobre oscuro"),
)

RULES = {
    "en": (
        ("Scale", "1 unit = 10 mm in macro shots; system scenes use the meshes exported from the Blender models"),
        ("Formats", "desktop 1920×1080 and mobile 1080×1920, 24 fps; stills 2560×1440 and 1440×2560 at 96 spp"),
        ("Samples", "each shot's `spp` in `shots.py` (16 by default), denoised; never lowered for the final render"),
        ("Camera", "one eased move per shot (zero speed at both ends), fov 24–35° desktop and 36–45° mobile"),
        (
            "Light",
            "wet parts: `common/underwater.pipe`; dry parts: `common/studio.pipe`; real lamps are area "
            "lights (emissive geometry only for glow)",
        ),
        ("Edit", "every shot overlaps the previous one by {:.1f} s (crossfade); no hard cuts".format(FADE)),
        (
            "Caption zone",
            "desktop x 80–1220, y 720–1000; mobile x 50–1030, y 1280–1600 with the bottom 330 px "
            "clear; only water, backdrop or soft bokeh behind the text",
        ),
        (
            "Opening and closing cards",
            "opening: desktop left x 112–880, mobile top y 150–560; closing: desktop "
            "right half from x 1018, mobile top y 190–720",
        ),
        (
            "Protagonist",
            "the part named by `# @hero` is visible at the start, the climax and the end in both "
            "formats (`bobkit.py check`)",
        ),
        (
            "Colour meaning",
            "amber: H+ ion, light or warning; green: brand, signal, cations; blue: water, anions; "
            "red: pH down solution",
        ),
        (
            "Facts",
            "every number on screen or in the voice comes from the firmware, the API or the design "
            "specification (see the sources in `SCRIPT_ES_EN.md`)",
        ),
    ),
    "es": (
        (
            "Escala",
            "1 unidad = 10 mm en las macros; las escenas de sistema usan las mallas exportadas de los "
            "modelos de Blender",
        ),
        ("Formatos", "escritorio 1920×1080 y móvil 1080×1920, 24 fps; fotos 2560×1440 y 1440×2560 a 96 spp"),
        (
            "Muestras",
            "el `spp` de cada toma en `shots.py` (16 por defecto), con eliminación de ruido; nunca se "
            "baja en el render final",
        ),
        (
            "Cámara",
            "un solo movimiento suavizado por toma (velocidad cero en los extremos), fov 24–35° en "
            "escritorio y 36–45° en móvil",
        ),
        (
            "Luz",
            "piezas mojadas: `common/underwater.pipe`; secas: `common/studio.pipe`; las lámparas reales son "
            "luces de área (la geometría emisiva solo da el brillo)",
        ),
        (
            "Montaje",
            "cada toma pisa {:.1f} s a la anterior (fundido encadenado); sin cortes secos".format(FADE).replace(
                ".", ",", 1
            ),
        ),
        (
            "Zona de rótulos",
            "escritorio x 80–1220, y 720–1000; móvil x 50–1030, y 1280–1600 con los 330 px "
            "inferiores libres; detrás del texto solo agua, fondo o bokeh suave",
        ),
        (
            "Tarjetas de apertura y cierre",
            "apertura: escritorio a la izquierda x 112–880, móvil arriba y "
            "150–560; cierre: escritorio mitad derecha desde x 1018, móvil arriba y 190–720",
        ),
        (
            "Protagonista",
            "la pieza que nombra `# @hero` se ve al inicio, en el clímax y al final en los dos "
            "formatos (`bobkit.py check`)",
        ),
        (
            "Significado del color",
            "ámbar: ion H+, luz o aviso; verde: marca, señal, cationes; azul: agua, aniones; rojo: solución de pH−",
        ),
        (
            "Datos",
            "cada número en pantalla o en la voz sale del firmware, de la API o de la especificación de "
            "diseño (ver las fuentes en `SCRIPT_ES_EN.md`)",
        ),
    ),
}

# (dato en, dato es, [(ruta, texto que debe contener)], alcance en, alcance es)
# Las rutas de los repositorios son relativas a la carpeta que los contiene; "blender/" a docs/hardware.
SOURCES = (
    (
        "Readings every 30 s",
        "Lecturas cada 30 s",
        [
            ("SmartPot-IoT/config.example.json", '"interval_seconds": 30'),
            ("SmartPot-IoT-Python/fs/config.example.json", '"interval_seconds": 30'),
        ],
        "configurable with `interval_seconds`",
        "configurable con `interval_seconds`",
    ),
    (
        "MQTT over TLS 1.3",
        "MQTT sobre TLS 1.3",
        [("SmartPot-IoT/src/tasks/mqtt.rs", "TLS 1.3")],
        "main firmware (Rust); the MicroPython firmware uses TLS without pinning a version",
        "firmware principal (Rust); el de MicroPython usa TLS sin fijar versión",
    ),
    (
        "10 min between automatic actions",
        "10 min entre acciones automáticas",
        [("SmartPot-API/internal/config/config.go", '"AI_AUTOMATION_COOLDOWN", "PT10M"')],
        "assistant actions, per actuator and action; configurable",
        "acciones del asistente, por actuador y acción; configurable",
    ),
    (
        "At most 3 automatic chemical doses in 24 h",
        "Máximo 3 dosis químicas automáticas en 24 h",
        [
            ("SmartPot-API/internal/ai/agent.go", "dailyChemicalLimit  = 3"),
            ("SmartPot-API/internal/ai/agent.go", "dailyChemicalWindow = 24 * time.Hour"),
        ],
        "automatic dosing, per crop and doser",
        "dosificación automática, por cultivo y dosificador",
    ),
    (
        "Pump off after 300 s without the broker",
        "Bomba apagada a los 300 s sin broker",
        [
            ("SmartPot-IoT/src/safety.rs", "None => 300"),
            ("SmartPot-IoT-Python/fs/actuators.py", "OFFLINE_CUTOFF_SECONDS = 300"),
        ],
        "pump and humidifier",
        "bomba y humidificador",
    ),
    (
        "Commands of 1 to 3600 s",
        "Órdenes de 1 a 3600 s",
        [
            ("SmartPot-API/internal/commands/model.go", "*seconds > 3600"),
            ("SmartPot-IoT/src/safety.rs", "MAX_DURATION_SECONDS: u32 = 3600"),
            ("SmartPot-IoT-Python/fs/actuators.py", "MAX_DURATION_SECONDS = 3600"),
        ],
        "the duration is optional; the API and both firmwares cap it at 3600 s",
        "la duración es opcional; la API y los dos firmwares la limitan a 3600 s",
    ),
    (
        "Every command is acknowledged",
        "Cada orden se confirma",
        [
            ("SmartPot-IoT/src/tasks/command.rs", '"EXECUTED"'),
            ("SmartPot-IoT-Python/fs/smartpot_client.py", '"EXECUTED" if executed else "FAILED"'),
        ],
        "`EXECUTED` or `FAILED` on `commands/ack`",
        "`EXECUTED` o `FAILED` en `commands/ack`",
    ),
    (
        "P, L, F and H on the display",
        "P, L, F y H en la pantalla",
        [
            ("SmartPot-IoT/src/display_layout.rs", "['P', 'L', 'F', 'H']"),
            ("SmartPot-IoT-Python/fs/display.py", 'pump = "P"'),
        ],
        "H only on the physical prototype",
        "la H solo en el prototipo físico",
    ),
    (
        "Four 2 L/h drippers",
        "Cuatro goteros de 2 L/h",
        [("blender/smartpot_hw/spec.py", '"drippers": 4, "dripper_flow": 2')],
        "design specification, not measured",
        "especificación de diseño, sin medición",
    ),
    (
        "3–5 mm water film",
        "Película de 3–5 mm",
        [("blender/smartpot_hw/spec.py", "3–5 mm solution film")],
        "design specification",
        "especificación de diseño",
    ),
    (
        "24 plants on the tower",
        "24 plantas en la torre",
        [("blender/smartpot_hw/spec.py", '"per_tier": 4')],
        "6 tiers × 4 pockets",
        "6 niveles × 4 bolsillos",
    ),
    (
        "Dosers are a planned design",
        "Los dosificadores son un diseño previsto",
        [("SmartPot-IoT/src/protocol/command.rs", "This device does not have PH_DOSER")],
        'current boards answer `FAILED`; both doser shots say "planned design"',
        'las placas actuales responden `FAILED`; las dos tomas lo dicen ("diseño previsto")',
    ),
    (
        "Humidifier on the physical prototype",
        "Humidificador en el prototipo físico",
        [("SmartPot-IoT/src/board.rs", "HUMIDIFIER_GPIO: Option<u8> = None")],
        "the default board has no humidifier",
        "la placa por defecto no lo tiene",
    ),
)

TEXT = {
    "en": {
        "lang_head": "English",
        "bible_title": "SmartPot · Shot bible / Biblia de planos",
        "script_title": "SmartPot · Film script / Guion de las películas",
        "generated": "Generated by `python bob/tools/make_docs.py` from [`tools/shots.py`](tools/shots.py) (ids, "
        "durations, captions, narration, order) and the shot cards in [`cards/`](cards/). Edit those, then run "
        "the generator; do not edit this file by hand.",
        "rules": "Common rules",
        "topic": "Topic",
        "rule": "Rule",
        "palette": "Palette",
        "token": "Token",
        "use": "Use on screen",
        "structure": "Structure of the films",
        "act": "Act",
        "shots": "Shots",
        "index": "Shot index",
        "id": "Id",
        "seconds": "Seconds",
        "frames": "Frames",
        "systems": "Systems",
        "title": "Title",
        "cards": "Shot cards",
        "heroes": "System shots (opening, growth, closing)",
        "missing": "Card pending.",
        "caption": "Caption",
        "voice": "Narration",
        "time": "Time",
        "shot": "Shot",
        "length": "Length",
        "film": "Film",
        "delivery": "delivery shot of each system: "
        + ", ".join("{} `{}`".format(spec.SYSTEMS[k]["code"], DELIVERY[k]) for k in ALL),
        "script_intro": "Captions and narration of the four extended films, in edit order. Each shot starts {:.1f} s "
        "before the previous one ends (crossfade), so the voice of a shot starts about {:.1f} s after the shot "
        "itself. `make_film.py` writes the same captions and narration as WebVTT subtitles next to each video.".format(
            FADE, FADE
        ),
        "totals": "Lengths",
        "voice_note": "Narration is optional voice-over: the films are complete without it, and the subtitles "
        "carry the same text.",
        "sources": "Verified sources",
        "sources_note": "Repository paths are relative to the folder that holds the repositories; `blender/` is "
        "relative to `docs/hardware`. `python bob/tools/make_docs.py --sources` checks each one.",
        "claim": "Claim",
        "source": "Source",
        "scope": "Scope",
        "meta": "{seconds:g} s · {frames} frames · {systems} · act: {act} · {spp} spp",
        "hero_meta": "{seconds:g} s · {frames} frames per system · act: {act}",
    },
    "es": {
        "lang_head": "Español",
        "generated": "Lo genera `python bob/tools/make_docs.py` a partir de [`tools/shots.py`](tools/shots.py) "
        "(ids, duraciones, rótulos, narración y orden) y de las fichas de [`cards/`](cards/). Se editan esos "
        "archivos y luego se ejecuta el generador; este archivo no se edita a mano.",
        "rules": "Normas comunes",
        "topic": "Tema",
        "rule": "Norma",
        "palette": "Paleta",
        "token": "Token",
        "use": "Uso en pantalla",
        "structure": "Estructura de las películas",
        "act": "Acto",
        "shots": "Tomas",
        "index": "Índice de tomas",
        "id": "Id",
        "seconds": "Segundos",
        "frames": "Cuadros",
        "systems": "Sistemas",
        "title": "Título",
        "cards": "Fichas de las tomas",
        "heroes": "Tomas de sistema (apertura, crecimiento y cierre)",
        "missing": "Ficha pendiente.",
        "caption": "Rótulo",
        "voice": "Narración",
        "time": "Tiempo",
        "shot": "Toma",
        "length": "Duración",
        "film": "Película",
        "delivery": "toma de riego de cada sistema: "
        + ", ".join("{} `{}`".format(spec.SYSTEMS[k]["code"], DELIVERY[k]) for k in ALL),
        "script_intro": "Rótulos y narración de las cuatro películas extendidas, en orden de montaje. Cada toma "
        "empieza {0} s antes de que termine la anterior (fundido encadenado), así que la voz de una toma entra "
        "unos {0} s después que la imagen. `make_film.py` escribe los mismos rótulos y la narración como "
        "subtítulos WebVTT junto a cada video.".format("{:.1f}".format(FADE).replace(".", ",")),
        "totals": "Duraciones",
        "voice_note": "La narración es una locución opcional: las películas están completas sin ella y los "
        "subtítulos llevan el mismo texto.",
        "sources": "Fuentes verificadas",
        "sources_note": "Las rutas de los repositorios son relativas a la carpeta que los contiene; `blender/` es "
        "relativa a `docs/hardware`. `python bob/tools/make_docs.py --sources` comprueba cada una.",
        "claim": "Dato",
        "source": "Fuente",
        "scope": "Alcance",
        "meta": "{seconds:g} s · {frames} cuadros · {systems} · acto: {act} · {spp} spp",
        "hero_meta": "{seconds:g} s · {frames} cuadros por sistema · acto: {act}",
    },
}


def num(value, lang, digits=1):
    """Número con la coma decimal del español."""
    text = "{:.{}f}".format(value, digits)
    return text.replace(".", ",") if lang == "es" else text


def stamp(seconds, lang):
    minutes, rest = divmod(seconds, 60)
    return "{:02d}:{}".format(int(minutes), num(rest, lang).zfill(4))


def act_of(shot):
    kind = shot.split("_")[0]
    if kind in HEROES:
        return kind
    for act, members in ACTS:
        if shot in members or (shot in DELIVERY.values() and "delivery" in members):
            return act
    raise KeyError(shot)


def act_name(act, lang):
    return ACT_NAMES[act][lang]


def codes(systems):
    return ", ".join(spec.SYSTEMS[k]["code"] for k in systems)


def caption(shot, lang):
    """Título y texto en pantalla, como los dibuja make_film.py."""
    kind, _, key = shot.partition("_")
    if kind == "open":
        crops = " · ".join(spec.CROPS[c][lang] for c in spec.SYSTEMS[key]["crops"])
        return "SmartPot · " + spec.SYSTEMS[key]["name"][lang], crops
    if kind == "grow":
        return GROW[lang]
    if kind == "close":
        return CLOSING[lang]
    return SHOTS[shot]["title"][lang], SHOTS[shot]["text"][lang]


def card(shot, lang):
    """Tabla de la ficha en un idioma, o None si la ficha no existe o no tiene ese idioma."""
    path = os.path.join(CARDS, shot + ".md")
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        text = f.read()
    head = "### " + lang.upper()
    if head not in text:
        return None
    body = text.split(head, 1)[1]
    other = "### " + ("ES" if lang == "en" else "EN")
    return body.split(other, 1)[0].strip()


def cell(text):
    return text.replace("|", "\\|").replace("\n", " ")


def table(head, rows):
    lines = ["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"]
    lines += ["| " + " | ".join(cell(str(c)) for c in row) + " |" for row in rows]
    return "\n".join(lines)


def anchor_links():
    return "[English](#english) | [Español](#español)"


def bible_lang(lang):
    t = TEXT[lang]
    out = ['<a id="{}"></a>'.format("english" if lang == "en" else "español"), "", "# " + t["lang_head"], ""]
    out += [t["generated"], "", "## " + t["rules"], "", table((t["topic"], t["rule"]), RULES[lang]), ""]
    out += ["### " + t["palette"], ""]
    out += [
        table(
            (t["token"], "Hex", t["use"]),
            [("`{}`".format(n), "`{}`".format(h), en if lang == "en" else es) for n, h, en, es in PALETTE],
        )
    ]
    out += ["", "## " + t["structure"], ""]
    acts = [("open", ["`open_<system>`"])]
    for act, members in ACTS:
        acts.append((act, ["`{}`".format(m) if m != "delivery" else t["delivery"] for m in members]))
    acts += [("grow", ["`grow_<system>`"]), ("close", ["`close_<system>`"])]
    out += [table((t["act"], t["shots"]), [(act_name(a, lang), ", ".join(m)) for a, m in acts]), ""]
    rows = []
    for n, shot in enumerate(macro_order(), 1):
        data = SHOTS[shot]
        rows.append(
            (
                n,
                "[`{0}`](#{0}-{1})".format(shot, lang),
                act_name(act_of(shot), lang),
                data["seconds"],
                round(data["seconds"] * FPS),
                codes(data["systems"]),
                data["title"][lang],
            )
        )
    for kind in HEROES:
        rows.append(
            (
                "",
                "[`{0}_<system>`](#{0}-{1})".format(kind, lang),
                act_name(kind, lang),
                HERO_SECONDS[kind],
                round(HERO_SECONDS[kind] * FPS),
                codes(ALL),
                "",
            )
        )
    out += [
        "## " + t["index"],
        "",
        table(("#", t["id"], t["act"], t["seconds"], t["frames"], t["systems"], t["title"]), rows),
        "",
    ]
    out += ["## " + t["cards"], ""]
    for n, shot in enumerate(macro_order(), 1):
        data = SHOTS[shot]
        out += [
            '<a id="{}-{}"></a>'.format(shot, lang),
            "",
            "### {}. `{}` · {}".format(n, shot, data["title"][lang]),
            "",
        ]
        out += [
            t["meta"].format(
                seconds=data["seconds"],
                frames=round(data["seconds"] * FPS),
                systems=codes(data["systems"]),
                act=act_name(act_of(shot), lang),
                spp=data["spp"],
            ),
            "",
        ]
        out += ["> **{}** — {}".format(*caption(shot, lang))]
        voice = narration(shot, lang)
        if voice:
            out += [">", "> {}: *{}*".format(t["voice"], voice)]
        out += ["", card(shot, lang) or "_{}_".format(t["missing"]), ""]
    out += ["## " + t["heroes"], ""]
    for kind in HEROES:
        out += [
            '<a id="{}-{}"></a>'.format(kind, lang),
            "",
            "### `{}_<system>` · {}".format(kind, act_name(kind, lang)),
            "",
        ]
        out += [
            t["hero_meta"].format(
                seconds=HERO_SECONDS[kind], frames=round(HERO_SECONDS[kind] * FPS), act=act_name(kind, lang)
            ),
            "",
        ]
        out += [
            table(
                (t["film"], t["caption"], t["voice"]),
                [
                    (
                        spec.SYSTEMS[k]["code"],
                        " — ".join(caption(kind + "_" + k, lang)),
                        narration(kind + "_" + k, lang) or "",
                    )
                    for k in ALL
                ],
            ),
            "",
        ]
        out += [card(kind, lang) or "_{}_".format(t["missing"]), ""]
    return out


def script_lang(lang):
    t = TEXT[lang]
    out = ['<a id="{}"></a>'.format("english" if lang == "en" else "español"), "", "# " + t["lang_head"], ""]
    out += [t["generated"], "", t["script_intro"], "", t["voice_note"], "", "## " + t["totals"], ""]
    out += [
        table(
            (t["film"], t["shots"], t["length"]),
            [
                (
                    "{} · {}".format(spec.SYSTEMS[k]["code"], spec.SYSTEMS[k]["name"][lang]),
                    len(sequence(k)),
                    num(film_seconds(k), lang) + " s",
                )
                for k in ALL
            ],
        ),
        "",
    ]
    for key in ALL:
        system = spec.SYSTEMS[key]
        out += ["## `{}` · {} · {} s".format(system["code"], system["name"][lang], num(film_seconds(key), lang)), ""]
        rows = []
        for shot, start, end in timeline(key):
            rows.append(
                (
                    "{}–{}".format(stamp(start, lang), stamp(end, lang)),
                    act_name(act_of(shot), lang),
                    "`{}`".format(shot),
                    " — ".join(caption(shot, lang)),
                    narration(shot, lang) or "",
                )
            )
        out += [table((t["time"], t["act"], t["shot"], t["caption"], t["voice"]), rows), ""]
    out += ["## " + t["sources"], "", t["sources_note"], ""]
    rows = []
    for claim_en, claim_es, refs, scope_en, scope_es in SOURCES:
        files = "; ".join("`{}`".format(p) for p in dict.fromkeys(p for p, _ in refs))
        rows.append((claim_en if lang == "en" else claim_es, files, scope_en if lang == "en" else scope_es))
    out += [table((t["claim"], t["source"], t["scope"]), rows), ""]
    return out


def document(title, build):
    out = ["# " + title, "", anchor_links(), "", "---", ""]
    out += build("en") + ["---", ""] + build("es")
    return "\n".join(out).rstrip() + "\n"


def problems():
    """Fichas que faltan y narraciones demasiado rápidas para su toma."""
    found = []
    for shot in [*macro_order(), *HEROES]:
        for lang in LANGS:
            if card(shot, lang) is None:
                found.append("card {} has no {} table (bob/cards/{}.md)".format(shot, lang.upper(), shot))
    for shot in [*macro_order(), *("{}_{}".format(k, s) for k in HEROES for s in ALL)]:
        seconds = SHOTS[shot]["seconds"] if shot in SHOTS else HERO_SECONDS[shot.split("_")[0]]
        for lang in LANGS:
            voice = narration(shot, lang)
            if voice and len(voice.split()) / (seconds - FADE) > PACE[lang]:
                found.append(
                    "narration of {} ({}) needs {:.1f} words/s, at most {}".format(
                        shot, lang, len(voice.split()) / (seconds - FADE), PACE[lang]
                    )
                )
    return found


def check_sources():
    """Cada fuente citada sigue diciendo lo que el documento afirma."""
    found = []
    for claim, _, refs, _, _ in SOURCES:
        for path, needle in refs:
            full = os.path.join(ROOT, path) if path.startswith("blender/") else os.path.join(REPOS, path)
            if not os.path.exists(full):
                found.append("{}: {} not found".format(claim, path))
                continue
            with open(full, encoding="utf-8") as f:
                if needle not in f.read():
                    found.append("{}: {} no longer contains {!r}".format(claim, path, needle))
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="exit 1 if a document is out of date; write nothing")
    parser.add_argument("--sources", action="store_true", help="also check the cited sources")
    args = parser.parse_args()
    TEXT["es"]["bible_title"] = TEXT["en"]["bible_title"]
    TEXT["es"]["script_title"] = TEXT["en"]["script_title"]
    docs = {
        BIBLE: document(TEXT["en"]["bible_title"], bible_lang),
        SCRIPT: document(TEXT["en"]["script_title"], script_lang),
    }
    found = problems() + (check_sources() if args.sources else [])
    for path, text in docs.items():
        name = os.path.relpath(path, ROOT).replace(os.sep, "/")
        current = open(path, encoding="utf-8").read() if os.path.exists(path) else ""
        if current == text:
            print("ok  ", name)
        elif args.check:
            found.append("{} is out of date: run python bob/tools/make_docs.py".format(name))
        else:
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
            print("wrote", name)
    for line in found:
        print("FAIL", line)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
