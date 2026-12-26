"""Extended commercial of each system: opening, sensors, control unit, actuators, crop and closing card.

Usage (from docs/hardware):
  uv run -q --no-project --with pillow --with fonttools --with brotli python bob/tools/make_film.py pot nft
      [--format desktop|mobile|both] [--lang es|en|both] [--draft] [--list]

Needs ffmpeg in PATH, the frames of every shot (bobkit.py render) and the web fonts of SmartPot-Web, or any folder
with outfit.ttf and geist.ttf in SMARTPOT_FONTS. Writes videos/SmartPot_<code>_film_<format>_<lang>.mp4 and, next to
it, the WebVTT subtitles (.vtt) with the exact time of every caption. Captioned shots are kept in build/bob/film and
shared by the four systems, so only the first film pays for them.

Shots overlap by FADE seconds (shots.py) in a dissolve. Each caption is a lower third: a technical line in tracked
capitals (TELEMETRY · ph, ACTUATOR · WATER_PUMP, CONTROL UNIT), the title and the text, next to a leaf-500 bar. It
enters once the dissolve is over (the bar draws down, the lines slide in one after the other with the web's easing)
and leaves before the next one starts; the closing card stays to the end. The first shot of each act (I Sense,
II Decide, III Water and chemistry, IV Air and light) also carries a chapter mark at the top left for about 2 s.
The overlays are drawn here with Pillow and streamed to ffmpeg frame by frame. Before rendering, every caption is
measured with the real fonts: a title must fit in 2 lines and a text in 3 on mobile (2 on desktop), the caption, the
opening and the closing card must stay inside the areas the shots keep clear, or the run stops naming the shot.
Under every caption, act mark and card the picture is measured in a few frames of its window (the frames actually
used): when the body text (leaf-100) would fall under 4.5:1, a second soft veil in ink, with the same feathered shape
as the card's own shade, is added just strong enough to reach it. Dark shots stay untouched.

--draft writes a quarter-size cut to build/bob/drafts to check the edit; there, a shot without final frames uses its
latest preview (bobkit.py preview) as a held picture, or a dark card with its id when it has no preview yet.
--list prints the timeline (start, end and caption window of every shot) as JSON with the body-text contrast of every
cue (before and after the veil, and its strength) and checks the captions; it fails when a cue cannot reach 4.5:1
even with the strongest veil.
"""

import argparse
import functools
import glob
import hashlib
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from bobkit import BUILD, ROOT, duration, encode_video, frame_path, frames_dir, good_png  # noqa: E402
from shots import ACT_NAMES, ACTS, CLOSING, FADE, FPS, GROW, SHOTS, SIZES, act_of, film_seconds, sequence, timeline  # noqa: E402
from shots import narration as spoken  # noqa: E402

sys.path.insert(0, os.path.join(ROOT, "blender"))

from smartpot_hw import spec  # noqa: E402

FILM = os.path.join(BUILD, "film")
DRAFTS = os.path.join(BUILD, "drafts")
INK, PAPER, LEAF, MINT, WATER = "#06281C", "#F2F7F4", "#00B074", "#DDF5EA", "#2D9CDB"
CAPTION_OUT, CAPTION_GAP = 0.4, 0.05  # salida del rótulo y margen antes del siguiente fundido
ACT_SECONDS, ACT_OUT = 2.7, 0.45  # la marca de acto entra tras el fundido, se ve unos 2 s y se va
MAX_LINES = {"desktop": (2, 2), "mobile": (2, 3)}  # líneas de título y de texto que caben en la franja del rótulo
# Franjas que las tomas dejan libres del protagonista (x0, y0, x1, y1): el rótulo no sale de ellas.
CAPTION_ZONE = {"desktop": (80, 720, 1220, 1000), "mobile": (50, 1280, 1030, 1590)}
# Zonas que el artista de las tomas de sistema deja para la apertura y el cierre.
OPEN_ZONE = {"desktop": (112, 0, 880, 1080), "mobile": (50, 150, 1030, 560)}
CLOSE_ZONE = {"desktop": (1018, 0, 1808, 1080), "mobile": (50, 190, 1030, 720)}
ROMAN = ("I", "II", "III", "IV", "V", "VI")
# Palabra de la línea técnica según el tipo de toma; los ids del API van tal cual.
TAG_WORDS = {
    "sensor": {"es": "Telemetría", "en": "Telemetry"},
    "actuator": {"es": "Actuador", "en": "Actuator"},
    "controller": {"es": "Unidad de control", "en": "Control unit"},
    "system": {"es": "Sistema", "en": "System"},
    "act": {"es": "Acto", "en": "Act"},
}
MOTION = "lower-third-2"  # cambia si cambia el movimiento: obliga a rehacer los tramos guardados
# Sombra adaptativa: el texto de cuerpo (leaf-100) debe llegar a 4,5:1 sobre el fondo real de cada rótulo.
SHADE = "#17261F"  # ink de la paleta: color de la sombra adaptativa
CONTRAST = 4.5
VEIL_MAX, VEIL_STEP = 232, 4  # fuerza máxima (0–255) y paso: más fuerte ya taparía la toma
SAMPLES = 5  # cuadros por rótulo en que se mide el fondo
SHARE = 0.95  # se mide el píxel claro del 95 %: un brillo suelto no oscurece todo el rótulo


def bezier(x1, y1, x2, y2):
    """Curva de tiempo cubic-bezier como en CSS; se resuelve por bisección (x crece siempre)."""

    def axis(t, a, b):
        return 3 * a * t * (1 - t) ** 2 + 3 * b * t * t * (1 - t) + t**3

    def ease(p):
        if p <= 0:
            return 0.0
        if p >= 1:
            return 1.0
        lo, hi = 0.0, 1.0
        for _ in range(30):
            mid = (lo + hi) / 2
            if axis(mid, x1, x2) < p:
                lo = mid
            else:
                hi = mid
        return axis((lo + hi) / 2, y1, y2)

    return ease


# La misma curva de entrada que la web (DESIGN.md, Movimiento); la salida acelera al irse.
EASE_IN_PLACE, EASE_AWAY = bezier(0.2, 0.8, 0.2, 1.0), bezier(0.4, 0.0, 1.0, 1.0)


def font(family, size, weight):
    """Outfit para títulos y Geist para textos, las mismas fuentes de la web."""
    folder = os.environ.get("SMARTPOT_FONTS") or os.path.join(BUILD, "fonts")
    path = os.path.join(folder, family + ".ttf")
    if not os.path.exists(path):
        from fontTools.ttLib import TTFont

        web = os.path.join(ROOT, "..", "..", "..", "SmartPot-Web", "node_modules", "@fontsource-variable", family)
        found = glob.glob(os.path.join(web, "files", family + "-latin-wght-normal.woff2"))
        if not found:
            raise SystemExit("missing font {}: install SmartPot-Web or set SMARTPOT_FONTS".format(family))
        os.makedirs(folder, exist_ok=True)
        data = TTFont(found[0])
        data.flavor = None
        data.save(path)
    out = ImageFont.truetype(path, size)
    out.set_variation_by_axes([weight])
    return out


def greedy(draw, text, face, width):
    lines, line = [], ""
    for word in text.split():
        probe = (line + " " + word).strip()
        if line and draw.textlength(probe, font=face) > width:
            lines.append(line)
            line = word
        else:
            line = probe
    return [*lines, line]


def wrap(draw, text, face, width):
    """Corta en líneas equilibradas: el mismo número de líneas que el corte voraz, pero con el ancho más estrecho
    posible, para que ninguna línea quede con una palabra suelta («cada 30 / s»)."""
    lines = greedy(draw, text, face, width)
    if len(lines) < 2:
        return lines
    lo, hi = 0, int(width)
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if len(greedy(draw, text, face, mid)) <= len(lines):
            hi = mid
        else:
            lo = mid
    return greedy(draw, text, face, hi)


def cap(face):
    """Altura de las mayúsculas sobre la línea base, para medir los espacios entre líneas como en un diseño."""
    return -face.getbbox("H", anchor="ls")[1]


def spaced(draw, text, face, track):
    """Ancho de un texto con espacio extra entre letras (la línea técnica va en mayúsculas espaciadas)."""
    if not track:
        return draw.textlength(text, font=face)
    return sum(draw.textlength(c, font=face) for c in text) + track * (len(text) - 1)


def put(draw, xy, text, face, fill, track):
    """Escribe un texto apoyado en su línea base, letra por letra si lleva espaciado."""
    x, base = xy
    if not track:
        draw.text((x, base), text, font=face, fill=fill, anchor="ls")
        return
    for c in text:
        draw.text((x, base), c, font=face, fill=fill, anchor="ls")
        x += draw.textlength(c, font=face) + track


def rgba(color, alpha=1.0):
    return (*ImageColor.getrgb(color)[:3], round(255 * alpha))


class Element:
    """Una capa de un rótulo y su movimiento: retraso y duración de entrada, desplazamiento y forma de aparecer."""

    def __init__(self, img, x, y, delay=0.0, dur=0.4, dx=0, dy=0, reveal=None, away=(0, 0), role=None, veil=None):
        self.img, self.x, self.y = img, x, y
        self.delay, self.dur, self.dx, self.dy = delay, dur, dx, dy
        self.reveal = reveal  # None, "down" (barra que se dibuja), "right" o "center" (filete)
        self.away = away  # deriva al salir
        self.role = role  # "veil" (sombra) o "text" (letras): lo usa la medida de contraste
        self.veil = veil  # forma de una sombra (caja, difuminado), para repetirla con otra fuerza


class Card:
    """Conjunto de capas con su ventana: empieza a entrar en start y termina de salir en end (None: se queda)."""

    def __init__(self, start, end, out, elements, kind="caption"):
        self.start, self.end, self.out, self.elements = start, end, out, elements
        self.kind = kind  # caption, act, opening o closing


def ink(parts, blur, shadow=0.5):
    """Capa de texto con sombra suave; parts = [(x, base, texto, fuente, color, alfa, espaciado)] del cuadro.

    Cada color se pinta como cobertura sobre un relleno plano: así los bordes de las letras no se oscurecen al
    componer sobre el video.
    """
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    boxes = []
    for x, base, text, face, _fill, _alpha, track in parts:
        left, top, right, bottom = face.getbbox(text, anchor="ls")
        boxes.append((x + min(left, 0), base + top, x + max(right, spaced(probe, text, face, track)), base + bottom))
    pad = int(blur * 3) + 4
    x0, y0 = int(min(b[0] for b in boxes)) - pad, int(min(b[1] for b in boxes)) - pad
    x1, y1 = int(max(b[2] for b in boxes)) + pad, int(max(b[3] for b in boxes)) + pad
    size = (x1 - x0, y1 - y0)
    shade = Image.new("L", size, 0)
    for x, base, text, face, _fill, _alpha, track in parts:
        put(ImageDraw.Draw(shade), (x - x0, base - y0 + max(1, blur // 4)), text, face, 255, track)
    out = Image.new("RGBA", size, rgba(INK, 0))
    out.putalpha(shade.filter(ImageFilter.GaussianBlur(blur)).point(lambda v: round(v * shadow)))
    for x, base, text, face, fill, alpha, track in parts:
        mask = Image.new("L", size, 0)
        put(ImageDraw.Draw(mask), (x - x0, base - y0), text, face, 255, track)
        layer = Image.new("RGBA", size, rgba(fill, 0))
        layer.putalpha(mask.point(lambda v, a=alpha: round(v * a)))
        out.alpha_composite(layer)
    return out, x0, y0


def solid(box, color, radius=0):
    """Barra o filete de un color, con bordes suavizados (se dibuja al cuádruple y se reduce)."""
    x0, y0, x1, y1 = box
    w, h = max(1, round(x1 - x0)), max(1, round(y1 - y0))
    mask = Image.new("L", (w * 4, h * 4), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w * 4 - 1, h * 4 - 1), radius * 4, fill=255)
    out = Image.new("RGBA", (w, h), rgba(color, 0))
    out.putalpha(mask.resize((w, h), Image.LANCZOS))
    return out, round(x0), round(y0)


def quarter_veil(size, box, strength, blur):
    """Alfa de una sombra a un cuarto de tamaño: rectángulo difuminado, sin bordes duros."""
    w, h = size
    shade = Image.new("L", (w // 4, h // 4), 0)
    ImageDraw.Draw(shade).rectangle([v / 4 for v in box], fill=strength)
    return shade.filter(ImageFilter.GaussianBlur(blur / 4))


def scrim(size, box, strength, blur, color=INK):
    """Sombra suave bajo el texto: legible sobre agua clara sin tapar la imagen; se difumina a un cuarto de tamaño."""
    shade = quarter_veil(size, box, strength, blur).resize(size, Image.BILINEAR)
    left, top, right, bottom = shade.getbbox() or (0, 0, 1, 1)
    out = Image.new("RGBA", (right - left, bottom - top), rgba(color, 0))
    out.putalpha(shade.crop((left, top, right, bottom)))
    return out, left, top


def veil(size, box, strength, blur, color=INK, **motion):
    """Capa de sombra que recuerda su forma: la sombra adaptativa repite la misma con la fuerza que haga falta."""
    return Element(*scrim(size, box, strength, blur, color), role="veil", veil=(box, blur), **motion)


def logo(size):
    """Icono de la marca dibujado con las medidas de favicon.svg (512 unidades)."""
    k = 4 * size / 512
    img = Image.new("RGBA", (4 * size, 4 * size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    def box(*v):
        return [x * k for x in v]

    def curve(p0, *segments):
        pts, at = [p0], p0
        for c1, c2, end in segments:
            for n in range(1, 25):
                t = n / 24
                a, b, c, e = (1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t**3
                pts.append(tuple(a * at[j] + b * c1[j] + c * c2[j] + e * end[j] for j in (0, 1)))
            at = end
        return [(x * k, y * k) for x, y in pts]

    d.rounded_rectangle(box(0, 0, 511, 511), 112 * k, fill="#0B3D2B")
    d.arc(box(244, 102, 410, 268), 270, 360, fill=WATER, width=round(20 * k))
    d.arc(box(202, 60, 452, 310), 270, 360, fill="#1F6FA0", width=round(20 * k))
    d.line(box(256, 322, 256, 214), fill=LEAF, width=round(20 * k))
    d.polygon(curve((254, 254), ((244, 196), (198, 162), (134, 168)), ((138, 230), (182, 266), (254, 254))), fill=LEAF)
    leaf = curve((258, 224), ((268, 160), (318, 124), (386, 130)), ((380, 198), (332, 234), (258, 224)))
    d.polygon(leaf, fill="#7FDBB0")
    d.polygon([(x * k, y * k) for x, y in ((150, 324), (362, 324), (334, 469), (178, 469))], fill="#D9734E")
    d.rounded_rectangle(box(132, 300, 380, 344), 16 * k, fill="#B85A38")
    return img.resize((size, size), Image.LANCZOS)


def tag_parts(tag, x, base, face, track):
    """Piezas de la línea técnica: palabra en mayúsculas espaciadas, punto y el id del API tal cual.

    Va en tonos claros: sobre carcasas verdes o placas el leaf-500 se pierde; el color de marca queda en la barra.
    """
    if not tag:
        return []
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    word, ident = tag
    word = word.upper()
    parts = [(x, base, word, face, MINT, 0.8, track)]
    if ident:
        at = x + spaced(probe, word, face, track) + track * 2.5
        parts.append((at, base, "·", face, PAPER, 0.5, 0))
        at += probe.textlength("·", font=face) + track * 2.5
        parts.append((at, base, ident, face, PAPER, 0.96, round(track * 0.3)))
    return parts


def ink_width(parts):
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    return max(p[0] + spaced(probe, p[2], p[3], p[6]) for p in parts)


def caption_layout(title, text, fmt, draw, tag=None):
    """Fuentes, líneas y líneas base de un rótulo; lo comparten el dibujo y la validación."""
    wide = fmt == "desktop"
    w, h = SIZES[fmt]
    big, small = font("outfit", 58 if wide else 68, 620), font("geist", 32 if wide else 40, 430)
    label = font("geist", 21 if wide else 25, 600)
    x, room = (112, 1060) if wide else (88, w - 160)
    head, body = wrap(draw, title, big, room), wrap(draw, text, small, room)
    lead_big, lead_small = (66, 44) if wide else (76, 52)
    # Se arma de abajo arriba: la última línea del texto apoya sobre la franja libre (en vertical, sobre la de
    # los controles de las redes).
    last = h - (106 if wide else 348)
    body_base = [last - lead_small * (len(body) - 1 - n) for n in range(len(body))]
    head_last = body_base[0] - (54 if wide else 62)
    head_base = [head_last - lead_big * (len(head) - 1 - n) for n in range(len(head))]
    tag_base = head_base[0] - cap(big) - (20 if wide else 22)
    track = round(label.size * 0.16)
    parts = tag_parts(tag, x, tag_base, label, track)
    top = (tag_base - cap(label)) if parts else head_base[0] - cap(big)
    widths = [draw.textlength(t, font=big) for t in head] + [draw.textlength(t, font=small) for t in body]
    right = max([x + v for v in widths] + ([ink_width(parts)] if parts else []))
    bottom = last + small.getmetrics()[1] * 0.5
    return {
        "big": big,
        "small": small,
        "x": x,
        "head": head,
        "body": body,
        "head_base": head_base,
        "body_base": body_base,
        "tag": parts,
        "box": (x, top, right, bottom),
        "wide": wide,
    }


def caption_card(title, text, fmt, tag):
    """Rótulo inferior izquierdo: línea técnica, título y texto junto a la barra leaf-500."""
    size = SIZES[fmt]
    lay = caption_layout(title, text, fmt, ImageDraw.Draw(Image.new("RGB", (8, 8))), tag)
    wide, x = lay["wide"], lay["x"]
    left, top, right, bottom = lay["box"]
    h = size[1]
    # En vertical la sombra no baja a la franja de los controles: allí la imagen queda tal cual.
    shade = veil(size, (0, top - 46, right + 70, h if wide else bottom + 26), 182, 80 if wide else 90, dur=0.45)
    bar = solid((x - 32, top + 2, x - 32 + (4 if wide else 5), bottom - 4), LEAF, 2)
    head = [(x, b, t, lay["big"], PAPER, 1.0, 0) for t, b in zip(lay["head"], lay["head_base"])]
    body = [(x, b, t, lay["small"], MINT, 1.0, 0) for t, b in zip(lay["body"], lay["body_base"])]
    out = [shade, Element(*bar, dur=0.42, reveal="down")]
    if lay["tag"]:
        out.append(Element(*ink(lay["tag"], 5), delay=0.06, dur=0.38, dx=-14, away=(-8, 0), role="text"))
    out.append(Element(*ink(head, 9 if wide else 10), delay=0.12, dur=0.42, dx=-20, away=(-10, 0), role="text"))
    out.append(Element(*ink(body, 6), delay=0.2, dur=0.42, dx=-20, away=(-10, 0), role="text"))
    return out


def caption_text(shot, lang):
    """Título y texto de una toma tal como se leen en pantalla (también para los subtítulos)."""
    kind, _, system = shot.partition("_")
    if kind == "open" and system in spec.SYSTEMS:
        crops = " · ".join(spec.CROPS[c][lang] for c in spec.SYSTEMS[system]["crops"])
        return "SmartPot · " + spec.SYSTEMS[system]["name"][lang], crops
    if kind == "grow" and system in spec.SYSTEMS:
        return GROW[lang]
    if kind == "close" and system in spec.SYSTEMS:
        return CLOSING[lang]
    return SHOTS[shot]["title"][lang], SHOTS[shot]["text"][lang]


def caption_tag(shot, lang):
    """Línea técnica sobre el título: (palabra en el idioma, id del API o código del sistema), o None."""
    kind, _, system = shot.partition("_")
    if kind in ("open", "grow") and system in spec.SYSTEMS:
        return TAG_WORDS["system"][lang], spec.SYSTEMS[system]["code"]
    if kind == "close":
        return None
    data = SHOTS[shot]
    ids = " · ".join(data["fields"]) or data["channel"]
    return TAG_WORDS[data["kind"]][lang], ids


@functools.cache
def act_openers():
    """Primera toma de cada acto (I a IV): {toma: acto}. La toma debe abrir su acto en todo sistema donde aparece,
    porque su tramo con rótulo se comparte entre los cuatro comerciales."""
    numbered = {act for act, _ in ACTS}
    first, later = {}, set()
    for key in spec.SYSTEMS:
        seen = set()
        for shot in sequence(key):
            act = act_of(shot)
            if act not in numbered:
                continue
            if act in seen:
                later.add(shot)
            else:
                first[shot] = act
            seen.add(act)
    mixed = sorted(set(first) & later)
    if mixed:
        raise SystemExit("shots that open an act in one system but not in another: " + ", ".join(mixed))
    return first


def act_layout(act, lang, fmt):
    """Marca de capítulo: «ACTO III», filete leaf-500 y nombre del acto; en vertical el nombre baja a una segunda
    línea para no invadir el centro del cuadro, donde va el protagonista."""
    wide = fmt == "desktop"
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    label, name = font("geist", 21 if wide else 25, 600), font("outfit", 32 if wide else 40, 500)
    track = round(label.size * 0.16)
    word = "{} {}".format(TAG_WORDS["act"][lang], ROMAN[[a for a, _ in ACTS].index(act)]).upper()
    text = ACT_NAMES[act][lang]
    x, top = (112, 96) if wide else (88, 150)
    rule_x = x + spaced(probe, word, label, track) + 16
    rule_w = 40
    if wide:
        base = top + cap(name)
        name_x, name_base = rule_x + rule_w + 16, base
    else:
        base = top + cap(label)
        name_x, name_base = x, base + 18 + cap(name)
    right = max(rule_x + rule_w, name_x + probe.textlength(text, font=name))
    return {
        "label": (x, base, word, label, MINT, 0.8, track),
        "rule": (rule_x, base - cap(label) / 2 - 1, rule_x + rule_w, base - cap(label) / 2 + 1),
        "name": (name_x, name_base, text, name, PAPER, 1.0, 0),
        "box": (x, top, right, name_base + name.getmetrics()[1] * 0.5),
    }


def act_card(act, lang, fmt):
    """Marca de capítulo arriba a la izquierda, unos 2 s tras el fundido que abre el acto."""
    lay = act_layout(act, lang, fmt)
    left, top, right, bottom = lay["box"]
    return [
        veil(SIZES[fmt], (0, top - 60, right + 90, bottom + 50), 130, 64, dur=0.4),
        Element(*ink([lay["label"]], 5), dur=0.38, dx=-10, away=(-8, 0), role="text"),
        Element(*solid(lay["rule"], LEAF, 1), delay=0.08, dur=0.36, reveal="right"),
        Element(*ink([lay["name"]], 7), delay=0.14, dur=0.4, dx=-14, away=(-8, 0), role="text"),
    ]


def opening_layout(key, lang, fmt):
    """Apertura: marca, línea técnica con el código, nombre del sistema y cultivos."""
    system = spec.SYSTEMS[key]
    wide = fmt == "desktop"
    w, h = SIZES[fmt]
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    brand = font("outfit", 40 if wide else 44, 600)
    big = font("outfit", 84 if wide else 80, 680)
    label = font("geist", 21 if wide else 25, 600)
    small = font("geist", 32 if wide else 38, 440)
    x, room = (112, 880 - 112) if wide else (88, w - 160)
    mark = 64
    lines = wrap(probe, system["name"][lang], big, room)
    lead = 92 if wide else 88
    tag_base = mark + (70 if wide else 64)
    name_base = [tag_base + (22 if wide else 20) + cap(big) + lead * n for n in range(len(lines))]
    rule_y = name_base[-1] + (36 if wide else 32)
    crops_base = rule_y + 3 + (24 if wide else 22) + cap(small)
    tall = crops_base + small.getmetrics()[1]
    y0 = (h - tall) // 2 if wide else 150
    crops = " · ".join(spec.CROPS[c][lang] for c in system["crops"])
    track = round(label.size * 0.16)
    tag = tag_parts((TAG_WORDS["system"][lang], system["code"]), x, y0 + tag_base, label, track)
    right = max(
        [x + probe.textlength(t, font=big) for t in lines]
        + [x + probe.textlength(crops, font=small), ink_width(tag)]
        + [x + mark + 20 + probe.textlength("SmartPot", font=brand)]
    )
    return {
        "x": x,
        "y0": y0,
        "mark": mark,
        "brand": brand,
        "big": big,
        "small": small,
        "lines": lines,
        "name_base": [y0 + b for b in name_base],
        "rule_y": y0 + rule_y,
        "crops": crops,
        "crops_base": y0 + crops_base,
        "tag": tag,
        "box": (x, y0, right, y0 + tall),
        "wide": wide,
    }


def opening_card(key, lang, fmt):
    """Cartela de apertura: a la izquierda en escritorio y arriba en vertical."""
    size = SIZES[fmt]
    lay = opening_layout(key, lang, fmt)
    x, y0, mark = lay["x"], lay["y0"], lay["mark"]
    left, top, right, bottom = lay["box"]
    brand = ink([(x + mark + 20, y0 + mark // 2 + cap(lay["brand"]) // 2, "SmartPot", lay["brand"], PAPER, 1.0, 0)], 6)
    name = ink([(x, b, t, lay["big"], PAPER, 1.0, 0) for t, b in zip(lay["lines"], lay["name_base"])], 12)
    rule = solid((x, lay["rule_y"], x + 56, lay["rule_y"] + 3), LEAF, 1)
    crops = ink([(x, lay["crops_base"], lay["crops"], lay["small"], MINT, 1.0, 0)], 6)
    return [
        veil(size, (0, top - 70, right + 90, bottom + 60), 150, 90, dur=0.6),
        Element(logo(mark), x, y0, dur=0.5, dy=10),
        Element(*brand, delay=0.06, dur=0.5, dx=-12, away=(-8, 0), role="text"),
        Element(*ink(lay["tag"], 5), delay=0.2, dur=0.4, dx=-14, away=(-8, 0), role="text"),
        Element(*name, delay=0.26, dur=0.5, dx=-20, away=(-10, 0), role="text"),
        Element(*rule, delay=0.4, dur=0.4, reveal="right"),
        Element(*crops, delay=0.46, dur=0.45, dx=-14, away=(-8, 0), role="text"),
    ]


def closing_layout(lang, fmt):
    """Cierre: marca, lema y dirección; en escritorio en la mitad derecha, en vertical arriba y centrado."""
    wide = fmt == "desktop"
    w, h = SIZES[fmt]
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    brand = font("outfit", 104 if wide else 116, 700)
    line = font("outfit", 48 if wide else 52, 500)
    url = font("geist", 34 if wide else 42, 560)
    track = round(url.size * 0.04)
    mark = 112 if wide else 124
    tagline, address = CLOSING[lang]
    brand_w = probe.textlength("SmartPot", font=brand)
    if wide:
        x = 1096
        line_base = mark + 44 + cap(line)
        rule_y = line_base + 34
        url_base = rule_y + 3 + 24 + cap(url)
        tall = url_base + url.getmetrics()[1]
        y0 = (h - tall) // 2
        right = max(x + mark + 28 + brand_w, x + probe.textlength(tagline, font=line))
        return {
            "x": x,
            "y0": y0,
            "mark": mark,
            "brand": brand,
            "brand_xy": (x + mark + 28, y0 + mark // 2 + cap(brand) // 2),
            "line": line,
            "line_xy": (x, y0 + line_base),
            "rule": (x, y0 + rule_y, x + 56, y0 + rule_y + 3),
            "url": url,
            "url_xy": (x, y0 + url_base),
            "track": track,
            "box": (x, y0, right, y0 + tall),
            "wide": wide,
        }
    y0, cx = 190, w // 2
    brand_base = mark + 40 + cap(brand)
    line_base = brand_base + 56 + cap(line)
    rule_y = line_base + 36
    url_base = rule_y + 3 + 26 + cap(url)
    tall = url_base + url.getmetrics()[1]
    widest = max(brand_w, probe.textlength(tagline, font=line), spaced(probe, address, url, track))
    return {
        "x": cx - mark // 2,
        "y0": y0,
        "mark": mark,
        "brand": brand,
        "brand_xy": (cx - brand_w / 2, y0 + brand_base),
        "line": line,
        "line_xy": (cx - probe.textlength(tagline, font=line) / 2, y0 + line_base),
        "rule": (cx - 28, y0 + rule_y, cx + 28, y0 + rule_y + 3),
        "url": url,
        "url_xy": (cx - spaced(probe, address, url, track) / 2, y0 + url_base),
        "track": track,
        "box": (cx - widest / 2, y0, cx + widest / 2, y0 + tall),
        "wide": wide,
    }


def closing_card(lang, fmt):
    size = SIZES[fmt]
    lay = closing_layout(lang, fmt)
    wide, mark = lay["wide"], lay["mark"]
    left, top, right, bottom = lay["box"]
    tagline, address = CLOSING[lang]
    brand = ink([(*lay["brand_xy"], "SmartPot", lay["brand"], PAPER, 1.0, 0)], 12)
    line = ink([(*lay["line_xy"], tagline, lay["line"], PAPER, 1.0, 0)], 8)
    url = ink([(*lay["url_xy"], address, lay["url"], LEAF, 1.0, lay["track"])], 6)
    slide = {"dx": -16} if wide else {"dy": 14}
    return [
        veil(size, (left - 80, top - 60, right + 80, bottom + 60), 110, 90, dur=0.6),
        Element(logo(mark), lay["x"], lay["y0"], dur=0.55, dy=14),
        Element(*brand, delay=0.08, dur=0.55, role="text", **slide),
        Element(*line, delay=0.24, dur=0.5, dy=12, role="text"),
        Element(*solid(lay["rule"], LEAF, 1), delay=0.38, dur=0.4, reveal="right" if wide else "center"),
        Element(*url, delay=0.46, dur=0.45, dy=10, role="text"),
    ]


def check_captions(keys, formats, langs):
    """Cada rótulo cabe en su franja: lista de problemas, con la toma, el formato y el idioma."""
    draw = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    problems = []

    def outside(name, box, zone, fmt, lang):
        x0, y0, x1, y1 = zone
        left, top, right, bottom = box
        if left < x0 or top < y0 or right > x1 or bottom > y1:
            problems.append(
                "{} ({}, {}): spans x {:.0f}–{:.0f}, y {:.0f}–{:.0f}; the clear area is x {}–{}, y {}–{}".format(
                    name, fmt, lang, left, right, top, bottom, x0, x1, y0, y1
                )
            )

    for fmt in formats:
        most_head, most_body = MAX_LINES[fmt]
        for lang in langs:
            for shot in dict.fromkeys(s for k in keys for s in sequence(k)):
                kind, _, key = shot.partition("_")
                if kind == "open":
                    outside(shot, opening_layout(key, lang, fmt)["box"], OPEN_ZONE[fmt], fmt, lang)
                    continue
                if kind == "close":
                    outside(shot, closing_layout(lang, fmt)["box"], CLOSE_ZONE[fmt], fmt, lang)
                    continue
                title, text = caption_text(shot, lang)
                lay = caption_layout(title, text, fmt, draw, caption_tag(shot, lang))
                head, body = lay["head"], lay["body"]
                if len(head) > most_head:
                    problems.append(
                        "{} ({}, {}): title takes {} lines, at most {}: {!r}".format(
                            shot, fmt, lang, len(head), most_head, title
                        )
                    )
                if len(body) > most_body:
                    problems.append(
                        "{} ({}, {}): text takes {} lines, at most {}: {!r}".format(
                            shot, fmt, lang, len(body), most_body, text
                        )
                    )
                outside(shot, lay["box"], CAPTION_ZONE[fmt], fmt, lang)
                if shot in act_openers():
                    mark = act_layout(act_openers()[shot], lang, fmt)["box"]
                    outside(shot + " act mark", mark, (0, 0, *SIZES[fmt]), fmt, lang)
    return problems


def cards(shot, lang, fmt, seconds):
    """Capas animadas de una toma: su rótulo (o la apertura o el cierre) y, si abre un acto, la marca del acto."""
    start, end = caption_window(shot, seconds)
    kind, _, key = shot.partition("_")
    if kind == "open":
        main, name = opening_card(key, lang, fmt), "opening"
    elif kind == "close":
        main, name = closing_card(lang, fmt), "closing"
    else:
        main, name = caption_card(*caption_text(shot, lang), fmt, caption_tag(shot, lang)), "caption"
    out = [Card(start, end, CAPTION_OUT, main, name)]
    if shot in act_openers():
        out.append(Card(FADE, FADE + ACT_SECONDS, ACT_OUT, act_card(act_openers()[shot], lang, fmt), "act"))
    return out


def linear(v):
    """Valor sRGB (0–1) a luz lineal."""
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def luminance(color):
    """Luminancia relativa de un color, como la define WCAG."""
    r, g, b = (linear(c / 255) for c in ImageColor.getrgb(color)[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


LINEAR = [round(255 * linear(v / 255)) for v in range(256)]
BODY = luminance(MINT)  # el texto de cuerpo, el más pequeño de cada rótulo


def ratio(level):
    """Contraste del texto de cuerpo sobre un fondo de nivel 0–255; se toma el borde claro del nivel (prudente)."""
    return (BODY + 0.05) / ((level + 0.5) / 255 + 0.05)


BRIGHTEST = max(v for v in range(256) if ratio(v) >= CONTRAST)  # nivel de fondo más claro que aún cumple


def coverage(elements, fmt):
    """Alfa conjunto, a un cuarto de tamaño, de unas capas en reposo compuestas una sobre otra."""
    w, h = SIZES[fmt]
    out = Image.new("L", (w // 4, h // 4), 0)
    for e in elements:
        layer = Image.new("L", out.size, 0)
        layer.paste(e.img.getchannel("A").reduce(4), (e.x // 4, e.y // 4))
        out = ImageChops.invert(ImageChops.multiply(ImageChops.invert(out), ImageChops.invert(layer)))
    return out


def level(back, base, extra, strength, under):
    """Nivel de luminancia (0–255) del fondo bajo el texto con las sombras puestas, en el percentil SHARE."""
    # Las sombras se componen en sRGB y en el mismo orden que el overlay de ffmpeg (la del rótulo y encima la
    # adaptativa); la luminancia se mide en luz lineal.
    mixed = Image.composite(Image.new("RGB", back.size, INK), back, base)
    if strength:
        more = extra.point(lambda v: v * strength // 255)
        mixed = Image.composite(Image.new("RGB", back.size, SHADE), mixed, more)
    lit = Image.merge("RGB", [c.point(LINEAR) for c in mixed.split()]).convert("L", (0.2126, 0.7152, 0.0722, 0))
    hist = lit.histogram(under)
    total, seen = sum(hist), 0
    for v, n in enumerate(hist):
        seen += n
        if seen >= total * SHARE:
            return v
    return 0


@functools.lru_cache(maxsize=48)
def thumb(path, fmt):
    """Fondo a un cuarto de tamaño para medirlo (un preview se escala al cuadro final, como en el montaje)."""
    w, h = SIZES[fmt]
    return Image.open(path).convert("RGB").resize((w // 4, h // 4), Image.BOX)


def strongest(probe, steps):
    """Paso de sombra más bajo con el que un trozo de fondo cumple (el último si ni el máximo basta)."""
    lo, hi = 0, len(steps) - 1
    while lo < hi:
        mid = (lo + hi) // 2
        if level(*probe[:3], steps[mid], probe[3]) <= BRIGHTEST:
            hi = mid
        else:
            lo = mid + 1
    return steps[lo]


def adapt(deck, fmt, seconds, frames):
    """Sombra adaptativa: mide el fondo bajo cada línea de texto de cada rótulo (línea técnica, título y texto) en
    unos cuadros de su ventana y, si el texto de cuerpo no llegara a 4,5:1, repite la sombra del rótulo en ink con la
    fuerza justa para llegar (misma forma difuminada, sin caja visible). Sobre fondos oscuros no añade nada.
    Devuelve [(rótulo, contraste antes, contraste después, fuerza)], con el peor contraste de sus líneas.
    """
    size = SIZES[fmt]
    steps = list(range(0, VEIL_MAX + 1, VEIL_STEP))
    report = []
    for card in deck:
        veils = [e for e in card.elements if e.role == "veil"]
        texts = [e for e in card.elements if e.role == "text"]
        if not veils or not texts:
            continue
        shape, blur = veils[0].veil
        base, extra = coverage(veils, fmt), quarter_veil(size, shape, 255, blur)
        end = card.end - card.out if card.end is not None else seconds
        start = min(card.start + 0.5, end)
        picks = {min(len(frames) - 1, round((start + (end - start) * n / (SAMPLES - 1)) * FPS)) for n in range(SAMPLES)}
        backs = [thumb(frames[k], fmt) for k in sorted(picks)]
        # Cada capa de texto se mide aparte: una línea pequeña sobre un brillo no se esconde tras el título.
        probes = []
        for text in texts:
            under = coverage([text], fmt).point(lambda v: 255 if v > 40 else 0)
            box = under.getbbox()
            if box:
                probes += [(b.crop(box), base.crop(box), extra.crop(box), under.crop(box)) for b in backs]
        if not probes:
            continue
        need = max(strongest(p, steps) for p in probes)
        before = min(ratio(level(*p[:3], 0, p[3])) for p in probes)
        after = min(ratio(level(*p[:3], need, p[3])) for p in probes)
        if need:
            at = max(n for n, e in enumerate(card.elements) if e.role == "veil") + 1
            card.elements.insert(at, veil(size, shape, need, blur, SHADE, delay=veils[0].delay, dur=veils[0].dur))
        report.append((card.kind, before, after, need))
    return report


def state(element, card, t):
    """Opacidad (0–255), desplazamiento y parte visible de una capa en el instante t, o None si no se ve."""
    if t < card.start + element.delay or (card.end is not None and t >= card.end):
        return None
    p = EASE_IN_PLACE(min(1.0, (t - card.start - element.delay) / element.dur))
    q = EASE_AWAY(max(0.0, (t - card.end + card.out) / card.out)) if card.end is not None else 0.0
    alpha = round(255 * p * (1 - q))
    if alpha <= 0:
        return None
    dx = round(element.dx * (1 - p) + element.away[0] * q)
    dy = round(element.dy * (1 - p) + element.away[1] * q)
    span = element.img.height if element.reveal == "down" else element.img.width
    return alpha, dx, dy, round(span * p) if element.reveal else None


def place(canvas, img, x, y):
    """Compone una capa recortando lo que quede fuera del lienzo."""
    left, top = max(0, -x), max(0, -y)
    right, bottom = min(img.width, canvas.width - x), min(img.height, canvas.height - y)
    if right > left and bottom > top:
        canvas.alpha_composite(img, (x + left, y + top), (left, top, right, bottom))


def compose(deck, states, box):
    """Cuadro de las capas en su caja (x0, y0, x1, y1) del cuadro completo."""
    bx, by, bx1, by1 = box
    canvas = Image.new("RGBA", (bx1 - bx, by1 - by), (0, 0, 0, 0))
    layers = [e for c in deck for e in c.elements]
    for element, now in zip(layers, states):
        if now is None:
            continue
        alpha, dx, dy, span = now
        img, x, y = element.img, element.x + dx, element.y + dy
        if element.reveal == "down":
            img = img.crop((0, 0, img.width, span))
        elif element.reveal == "right":
            img = img.crop((0, 0, span, img.height))
        elif element.reveal == "center":
            cut = (img.width - span) // 2
            img, x = img.crop((cut, 0, cut + span, img.height)), x + cut
        if img.width == 0 or img.height == 0:
            continue
        if alpha < 255:
            img = img.copy()
            img.putalpha(img.getchannel("A").point(lambda v, a=alpha: v * a // 255))
        place(canvas, img, x - bx, y - by)
    return canvas


def still(deck, fmt):
    """Todas las capas en su sitio, sin movimiento: la vista del rótulo completo."""
    full = [(255, 0, 0, (e.img.height if e.reveal == "down" else e.img.width)) for c in deck for e in c.elements]
    return compose(deck, full, (0, 0, *SIZES[fmt]))


def track_box(deck, fmt):
    """Caja mínima que contiene todas las capas en cualquier momento de su movimiento (pares, para ffmpeg)."""
    w, h = SIZES[fmt]
    x0 = y0 = 10**6
    x1 = y1 = -(10**6)
    for card in deck:
        for e in card.elements:
            x0 = min(x0, e.x + min(0, e.dx, e.away[0]))
            y0 = min(y0, e.y + min(0, e.dy, e.away[1]))
            x1 = max(x1, e.x + e.img.width + max(0, e.dx, e.away[0]))
            y1 = max(y1, e.y + e.img.height + max(0, e.dy, e.away[1]))
    x0, y0 = max(0, x0) // 2 * 2, max(0, y0) // 2 * 2
    x1, y1 = min(w, x1 + x1 % 2), min(h, y1 + y1 % 2)
    return x0, y0, x1, y1


def signature(deck, seconds):
    """Huella de las capas y sus tiempos: si no cambia, el tramo guardado sirve."""
    digest = hashlib.sha1("{}|{}|{}".format(MOTION, FPS, seconds).encode())
    for card in deck:
        digest.update("{}|{}|{}".format(card.start, card.end, card.out).encode())
        for e in card.elements:
            motion = (e.x, e.y, e.delay, e.dur, e.dx, e.dy, e.reveal, e.away)
            digest.update(repr(motion).encode())
            digest.update(e.img.tobytes())
    return digest.hexdigest()


def caption_window(shot, seconds):
    """Segundos (desde el inicio de la toma) en que el rótulo empieza a entrar y termina de salir."""
    if shot.startswith("close_"):
        return FADE, None
    return FADE, seconds - FADE - CAPTION_GAP


def preview_of(shot, fmt):
    """Último preview de una toma, para el montaje de borrador."""
    found = sorted(glob.glob(os.path.join(BUILD, "previews", "{}_{}_[0-9].png".format(shot, fmt))))
    return found[len(found) // 2] if found else None


def placeholder(shot, fmt):
    """Tarjeta oscura con el id de la toma: el borrador se arma completo aunque falte su preview."""
    w, h = SIZES[fmt]
    out = os.path.join(DRAFTS, "placeholders", "{}_{}.png".format(shot, fmt))
    img = Image.new("RGB", (w, h), "#0B3D2B")
    glow = Image.new("L", (w, h), 0)
    ImageDraw.Draw(glow).ellipse((w * 0.2, h * 0.15, w * 0.8, h * 0.75), fill=110)
    # Centro algo más claro que los bordes, como el fondo de marca de las tomas.
    edge = Image.eval(glow.filter(ImageFilter.GaussianBlur(160)), lambda v: 255 - v)
    img.paste(Image.new("RGB", (w, h), "#06281C"), (0, 0), edge)
    draw = ImageDraw.Draw(img)
    # Arriba en escritorio y al centro en vertical: lejos de la marca de apertura, del cierre y del rótulo.
    y = 130 if w > h else h // 2
    draw.text((w // 2, y), shot, font=font("outfit", 96, 700), fill=MINT, anchor="mm")
    draw.text((w // 2, y + 90), "no preview yet", font=font("geist", 40, 440), fill="#7FDBB0", anchor="mm")
    # Solo se reescribe si cambió: así no obliga a rehacer los tramos del borrador.
    if not os.path.exists(out) or Image.open(out).tobytes() != img.tobytes():
        os.makedirs(os.path.dirname(out), exist_ok=True)
        img.save(out)
    return out


def backdrop(shot, fmt, draft=True):
    """Cuadros de fondo de una toma: ("frames", finales) si están completos; si no, en borrador, ("preview", [su
    último preview]) o ("placeholder", [tarjeta oscura])."""
    frames = [frame_path(shot, fmt, k + 1) for k in range(round(duration(shot) * FPS))]
    missing = [p for p in frames if not good_png(p)]
    if not missing:
        return "frames", frames
    if not draft:
        raise SystemExit("{} {}: {} of {} frames missing".format(shot, fmt, len(missing), len(frames)))
    preview = preview_of(shot, fmt)
    return ("preview", [preview]) if preview else ("placeholder", [placeholder(shot, fmt)])


def segment(shot, lang, fmt, draft=False):
    """Toma con su rótulo, casi sin pérdida; se rehace solo si cambió algún cuadro, el rótulo o su movimiento."""
    stem = os.path.join(FILM, "{}_{}_{}{}".format(shot, fmt, lang, "_draft" if draft else ""))
    seconds = duration(shot)
    count = round(seconds * FPS)
    source, frames = backdrop(shot, fmt, draft)
    held = frames[0] if source != "frames" else None
    deck = cards(shot, lang, fmt, seconds)
    # La sombra adaptativa sale de los cuadros que se usan de verdad y entra en la huella de las capas.
    for kind, _before, after, _strength in adapt(deck, fmt, seconds, frames):
        if after < CONTRAST:
            print(
                "CONTRAST {} {} {} {}: {:.2f}:1 with the strongest veil".format(shot, fmt, lang, kind, after),
                file=sys.stderr,
                flush=True,
            )
    mark = signature(deck, seconds)
    png, out, sig = stem + ".png", stem + ".mp4", stem + ".sig"
    if os.path.exists(out) and os.path.exists(sig):
        with open(sig, encoding="utf-8") as fh:
            same = fh.read().strip() == mark
        if same and os.path.getmtime(out) >= max(os.path.getmtime(p) for p in frames):
            return out
    still(deck, fmt).save(png)
    w, h = SIZES[fmt]
    box = track_box(deck, fmt)
    # Las capas llegan por la entrada estándar, un cuadro RGBA por cada cuadro de la toma, solo en su caja.
    graph = "[0:v]scale={}:{}[b];[1:v]format=rgba[t];[b][t]overlay={}:{}:format=gbrp".format(w, h, box[0], box[1])
    graph += "{},format=yuv444p[v]".format(",scale={}:{}".format(w // 4, h // 4) if draft else "")
    if held:
        source = ["-loop", 1, "-framerate", FPS, "-t", seconds, "-i", held]
    else:
        source = ["-framerate", FPS, "-i", os.path.join(frames_dir(shot, fmt), "f_%04d.png")]
    tmp = stem + ".tmp.mp4"
    layers = ["-f", "rawvideo", "-pix_fmt", "rgba", "-s", "{}x{}".format(box[2] - box[0], box[3] - box[1])]
    layers += ["-framerate", FPS, "-i", "pipe:0"]
    args = source + layers + ["-filter_complex", graph, "-map", "[v]", "-frames:v", count]
    args += ["-c:v", "libx264", "-preset", "veryfast", "-crf", 8, tmp]
    proc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", *[str(a) for a in args]], stdin=subprocess.PIPE)
    last, data = None, b""
    try:
        for k in range(count):
            now = tuple(state(e, c, k / FPS) for c in deck for e in c.elements)
            # Mientras nada se mueve se repite el mismo cuadro sin volver a componerlo.
            if now != last:
                last, data = now, compose(deck, now, box).tobytes()
            proc.stdin.write(data)
    except (BrokenPipeError, OSError):
        pass
    finally:
        proc.stdin.close()
    if proc.wait():
        raise SystemExit("{} {} {}: ffmpeg could not write the segment".format(shot, fmt, lang))
    os.replace(tmp, out)
    with open(sig, "w", encoding="utf-8") as fh:
        fh.write(mark + "\n")
    print("SEGMENT", os.path.basename(out), flush=True)
    return out


def ffmpeg(args):
    subprocess.run(["ffmpeg", "-y", "-v", "error", *[str(a) for a in args]], check=True)


def stamp(t):
    """Tiempo WebVTT hh:mm:ss.mmm."""
    ms = round(t * 1000)
    return "{:02d}:{:02d}:{:02d}.{:03d}".format(ms // 3600000, ms // 60000 % 60, ms // 1000 % 60, ms % 1000)


def cues(key, lang):
    """Entradas de subtítulos con los tiempos exactos del montaje: [(toma, inicio, fin, líneas)]."""
    total = film_seconds(key)
    out = []
    for shot, start, end in timeline(key):
        a, b = caption_window(shot, end - start)
        lines = list(caption_text(shot, lang))
        narration = spoken(shot, lang)
        if narration:
            lines.append(narration)
        out.append((shot, start + a, total if b is None else start + b, lines))
    return out


def write_vtt(key, lang, path):
    """Subtítulos WebVTT junto al video, con el título y el texto de cada rótulo (y la narración si existe)."""
    escape = str.maketrans({"&": "&amp;", "<": "&lt;", ">": "&gt;"})
    blocks = ["WEBVTT"]
    for shot, a, b, lines in cues(key, lang):
        blocks.append(
            "{}\n{} --> {}\n{}".format(shot, stamp(a), stamp(b), "\n".join(t.translate(escape) for t in lines))
        )
    tmp = path + ".partial"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n\n".join(blocks) + "\n")
    os.replace(tmp, path)


def film(key, lang, fmt, draft=False):
    problems = check_captions([key], [fmt], [lang])
    if problems:
        raise SystemExit("captions too long:\n  " + "\n  ".join(problems))
    os.makedirs(FILM, exist_ok=True)
    shots = timeline(key)
    with ThreadPoolExecutor(3) as pool:
        parts = list(pool.map(lambda s: segment(s[0], lang, fmt, draft), shots))
    graph, last = ["[0:v]settb=AVTB[p0]"], "p0"
    for n, (_shot, start, _end) in enumerate(shots[1:], 1):
        name = "x{}".format(n)
        graph.append("[{}:v]settb=AVTB[p{}]".format(n, n))
        graph.append("[{}][p{}]xfade=transition=fade:duration={}:offset={:.4f}[{}]".format(last, n, FADE, start, name))
        last = name
    total = film_seconds(key)
    graph.append("[{}]fade=t=in:st=0:d=0.5,fade=t=out:st={:.2f}:d=0.6,format=yuv420p[v]".format(last, total - 0.6))
    folder = DRAFTS if draft else os.path.join(ROOT, "videos")
    os.makedirs(folder, exist_ok=True)
    out = os.path.join(folder, "SmartPot_{}_film_{}_{}.mp4".format(spec.SYSTEMS[key]["code"], fmt, lang))
    inputs = [a for p in parts for a in ("-i", p)]
    inputs += ["-filter_complex", ";".join(graph), "-map", "[v]", "-r", FPS, "-frames:v", round(total * FPS)]
    title = "SmartPot " + spec.SYSTEMS[key]["name"][lang]
    if draft:
        ffmpeg([*inputs, "-c:v", "libx264", "-preset", "veryfast", "-crf", 23, "-metadata", "title=" + title, out])
    else:
        encode_video(inputs, out, title, maxrate="9M")
    write_vtt(key, lang, out[:-4] + ".vtt")
    print("FILM", out, "{:.2f}s {:.1f} MB".format(total, os.path.getsize(out) / 1e6), flush=True)


def legibility(keys):
    """Contraste del texto de cuerpo de cada rótulo, por toma, formato e idioma, sobre los cuadros que usaría el
    borrador: {toma: {formato: {"source", idioma: {rótulo: [antes, después, fuerza de la sombra]}}}}, y la lista de
    los que no llegan a 4,5:1 ni con la sombra más fuerte."""
    data, problems = {}, []
    for fmt in ("desktop", "mobile"):
        for shot in dict.fromkeys(s for k in keys for s in sequence(k)):
            seconds = duration(shot)
            source, frames = backdrop(shot, fmt)
            entry = data.setdefault(shot, {}).setdefault(fmt, {"source": source})
            for lang in ("es", "en"):
                found = adapt(cards(shot, lang, fmt, seconds), fmt, seconds, frames)
                entry[lang] = {kind: [round(a, 2), round(b, 2), s] for kind, a, b, s in found}
                problems += [
                    "{} {} ({}, {}): {:.2f}:1 even with the strongest veil".format(shot, kind, fmt, lang, b)
                    for kind, _a, b, _s in found
                    if b < CONTRAST
                ]
    return data, problems


def listing(keys, contrast=None):
    data = {}
    for key in keys:
        shots = []
        for shot, start, end in timeline(key):
            a, b = caption_window(shot, end - start)
            window = [round(start + a, 3), round(film_seconds(key) if b is None else start + b, 3)]
            shots.append({"shot": shot, "start": start, "end": end, "caption": window})
            if contrast:
                shots[-1]["contrast"] = contrast.get(shot, {})
        data[key] = {"seconds": film_seconds(key), "fade": FADE, "shots": shots}
    return data


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("systems", nargs="*", default=[], help="pot nft tower raft; none means all of them")
    ap.add_argument("--format", choices=("desktop", "mobile", "both"), default="desktop")
    ap.add_argument("--lang", choices=("es", "en", "both"), default="both")
    ap.add_argument("--draft", action="store_true", help="Quarter-size cut in build/bob/drafts, previews allowed")
    ap.add_argument("--list", action="store_true", help="Print the timeline as JSON, check the captions and exit")
    args = ap.parse_args()
    keys = args.systems or list(spec.SYSTEMS)
    formats = ("desktop", "mobile") if args.format == "both" else (args.format,)
    langs = ("es", "en") if args.lang == "both" else (args.lang,)
    if args.list:
        contrast, dim = legibility(keys)
        print(json.dumps(listing(keys, contrast), indent=1))
        problems = check_captions(keys, ("desktop", "mobile"), ("es", "en"))
        for p in problems:
            print("CAPTION", p, file=sys.stderr)
        for p in dim:
            print("CONTRAST", p, file=sys.stderr)
        raise SystemExit(1 if problems or dim else 0)
    for fmt in formats:
        for lang in langs:
            for key in keys:
                film(key, lang, fmt, args.draft)


if __name__ == "__main__":
    main()
