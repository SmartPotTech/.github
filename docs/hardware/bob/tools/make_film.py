"""Extended commercial of each system: opening, sensors, control unit, actuators, crop and closing card.

Usage (from docs/hardware):
  uv run -q --no-project --with pillow --with fonttools --with brotli python bob/tools/make_film.py pot nft
      [--format desktop|mobile|both] [--lang es|en|both] [--draft] [--list]

Needs ffmpeg in PATH, the frames of every shot (bobkit.py render) and the web fonts of SmartPot-Web, or any folder
with outfit.ttf and geist.ttf in SMARTPOT_FONTS. Writes videos/SmartPot_<code>_film_<format>_<lang>.mp4 and, next to
it, the WebVTT subtitles (.vtt) with the exact time of every caption. Captioned shots are kept in build/bob/film and
shared by the four systems, so only the first film pays for them.

Shots overlap by FADE seconds (shots.py) in a dissolve; each caption fades in once the dissolve is over and fades out
before the next one starts, and the closing card stays to the end. Before rendering, every caption is measured with
the real fonts: a title must fit in 2 lines and a text in 3 on mobile (2 on desktop), or the run stops naming the shot.

--draft writes a quarter-size cut to build/bob/drafts to check the edit; there, a shot without final frames uses its
latest preview (bobkit.py preview) as a held picture, or a dark card with its id when it has no preview yet.
--list prints the timeline (start, end and caption window of every shot) as JSON and checks the captions.
"""

import argparse
import glob
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from bobkit import BUILD, ROOT, duration, encode_video, frame_path, frames_dir, good_png  # noqa: E402
from shots import CLOSING, FADE, FPS, GROW, SHOTS, SIZES, film_seconds, sequence, timeline  # noqa: E402
from shots import narration as spoken  # noqa: E402

sys.path.insert(0, os.path.join(ROOT, "blender"))

from smartpot_hw import spec  # noqa: E402

FILM = os.path.join(BUILD, "film")
DRAFTS = os.path.join(BUILD, "drafts")
INK, PAPER, LEAF, MINT, WATER = "#06281C", "#F2F7F4", "#00B074", "#DDF5EA", "#2D9CDB"
CAPTION_IN, CAPTION_OUT, CAPTION_GAP = 0.5, 0.4, 0.05  # entrada, salida y margen antes del siguiente fundido
CLOSE_IN = 0.5  # el cierre entra tras el fundido y se queda
MAX_LINES = {"desktop": (2, 2), "mobile": (2, 3)}  # líneas de título y de texto que caben en la franja del rótulo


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


def wrap(draw, text, face, width):
    lines, line = [], ""
    for word in text.split():
        probe = (line + " " + word).strip()
        if line and draw.textlength(probe, font=face) > width:
            lines.append(line)
            line = word
        else:
            line = probe
    return [*lines, line]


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


def scrim(img, box, strength):
    """Sombra suave bajo el texto: legible sobre agua clara sin tapar la imagen."""
    shade = Image.new("L", img.size, 0)
    ImageDraw.Draw(shade).rectangle(box, fill=strength)
    shade = shade.filter(ImageFilter.GaussianBlur(img.size[1] * 0.07 if img.size[0] > img.size[1] else 90))
    img.paste(Image.new("RGBA", img.size, INK), (0, 0), shade)


def caption_layout(title, text, fmt, draw):
    """Fuentes, ancho útil y líneas de un rótulo; lo comparten el dibujo y la validación."""
    wide = fmt == "desktop"
    big, small = font("outfit", 62 if wide else 70, 640), font("geist", 33 if wide else 40, 440)
    x, room = (112, 1060) if wide else (76, SIZES[fmt][0] - 152)
    return big, small, x, wrap(draw, title, big, room), wrap(draw, text, small, room)


def caption(title, text, fmt):
    """Rótulo inferior izquierdo de una toma."""
    w, h = SIZES[fmt]
    wide = fmt == "desktop"
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    big, small, x, head, body = caption_layout(title, text, fmt, draw)
    lead_big, lead_small = (70, 44) if wide else (78, 52)
    tall = len(head) * lead_big + 18 + len(body) * lead_small
    # En vertical se respeta la franja inferior que tapan los controles de las redes.
    y = h - (92 if wide else 330) - tall
    right = x + max(draw.textlength(t, font=f) for t, f in [(t, big) for t in head] + [(t, small) for t in body])
    scrim(img, (0, y - 20, right + 40, h if wide else y + tall + 30), 200)
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((x - 30, y + 10, x - 24, y + tall - 6), 3, fill=LEAF)
    for line in head:
        draw.text((x, y), line, font=big, fill=PAPER)
        y += lead_big
    y += 18
    for line in body:
        draw.text((x, y), line, font=small, fill=MINT)
        y += lead_small
    return img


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


def check_captions(keys, formats, langs):
    """Cada rótulo cabe en su franja: lista de problemas, con la toma, el formato y el idioma."""
    draw = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    problems = []
    for fmt in formats:
        most_head, most_body = MAX_LINES[fmt]
        for lang in langs:
            for shot in dict.fromkeys(s for k in keys for s in sequence(k)):
                if shot.startswith(("open_", "close_")):
                    continue
                title, text = caption_text(shot, lang)
                _, _, _, head, body = caption_layout(title, text, fmt, draw)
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
    return problems


def opening(key, lang, fmt):
    """Marca y nombre del sistema."""
    system = spec.SYSTEMS[key]
    w, h = SIZES[fmt]
    wide = fmt == "desktop"
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    brand, big = font("outfit", 40 if wide else 46, 600), font("outfit", 84 if wide else 88, 680)
    small = font("geist", 32 if wide else 38, 440)
    x, room = (112, 760) if wide else (76, w - 152)
    lines = wrap(draw, system["name"][lang], big, room)
    lead = 92 if wide else 96
    tall = 110 + len(lines) * lead + 60
    y = (h - tall) // 2 if wide else 150
    scrim(img, (0, y - 40, room if wide else w, y + tall + 20), 150)
    draw = ImageDraw.Draw(img)
    img.alpha_composite(logo(66), (x, y))
    draw.text((x + 84, y + 33), "SmartPot", font=brand, fill=PAPER, anchor="lm")
    y += 110
    for line in lines:
        draw.text((x, y), line, font=big, fill=PAPER)
        y += lead
    crops = " · ".join(spec.CROPS[c][lang] for c in system["crops"])
    draw.text((x, y + 18), crops, font=small, fill=MINT)
    return img


def closing(lang, fmt):
    w, h = SIZES[fmt]
    wide = fmt == "desktop"
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    brand, line = font("outfit", 118 if wide else 128, 700), font("geist", 42 if wide else 48, 440)
    url = font("geist", 38 if wide else 46, 620)
    x, y = (w * 53 // 100, h // 2 - 170) if wide else (w // 2, 190)
    draw = ImageDraw.Draw(img)
    size = 128
    if wide:
        img.alpha_composite(logo(size), (x, y))
        draw.text((x + size + 34, y + size // 2), "SmartPot", font=brand, fill=PAPER, anchor="lm")
        draw.text((x, y + size + 62), CLOSING[lang][0], font=line, fill=MINT)
        draw.text((x, y + size + 134), CLOSING[lang][1], font=url, fill="#7FDBB0")
        return img
    img.alpha_composite(logo(size), (x - size // 2, y))
    draw.text((x, y + size + 84), "SmartPot", font=brand, fill=PAPER, anchor="mm")
    draw.text((x, y + size + 184), CLOSING[lang][0], font=line, fill=MINT, anchor="mm")
    draw.text((x, y + size + 254), CLOSING[lang][1], font=url, fill="#7FDBB0", anchor="mm")
    return img


def overlay(shot, lang, fmt):
    kind, _, key = shot.partition("_")
    if kind == "open":
        return opening(key, lang, fmt)
    if kind == "grow":
        return caption(*GROW[lang], fmt)
    if kind == "close":
        return closing(lang, fmt)
    return caption(SHOTS[shot]["title"][lang], SHOTS[shot]["text"][lang], fmt)


def caption_window(shot, seconds):
    """Segundos (desde el inicio de la toma) en que el rótulo empieza a entrar y termina de salir."""
    if shot.startswith("close_"):
        return FADE + CLOSE_IN - CAPTION_IN, None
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


def segment(shot, lang, fmt, draft=False):
    """Toma con su rótulo, casi sin pérdida; se rehace solo si cambió algún cuadro o el rótulo."""
    stem = os.path.join(FILM, "{}_{}_{}{}".format(shot, fmt, lang, "_draft" if draft else ""))
    seconds = duration(shot)
    frames = [frame_path(shot, fmt, k + 1) for k in range(round(seconds * FPS))]
    missing = [p for p in frames if not good_png(p)]
    held = (preview_of(shot, fmt) or placeholder(shot, fmt)) if draft and missing else None
    if missing and not held:
        raise SystemExit("{} {}: {} of {} frames missing".format(shot, fmt, len(missing), len(frames)))
    if held:
        frames = [held]
    img = overlay(shot, lang, fmt)
    png, out = stem + ".png", stem + ".mp4"
    if os.path.exists(out) and os.path.exists(png) and Image.open(png).tobytes() == img.tobytes():
        if os.path.getmtime(out) >= max(os.path.getmtime(p) for p in frames):
            return out
    img.save(png)
    start, end = caption_window(shot, seconds)
    # El rótulo entra tras el fundido y se va antes del siguiente; el del cierre se queda.
    fades = "fade=t=in:st={:.2f}:d={}:alpha=1".format(start, CAPTION_IN)
    if end is not None:
        fades += ",fade=t=out:st={:.2f}:d={}:alpha=1".format(end - CAPTION_OUT, CAPTION_OUT)
    w, h = SIZES[fmt]
    graph = "[0:v]scale={}:{}[b];[1:v]format=rgba,{}[t];[b][t]overlay=0:0:format=gbrp".format(w, h, fades)
    graph += "{},format=yuv444p[v]".format(",scale={}:{}".format(w // 4, h // 4) if draft else "")
    if held:
        source = ["-loop", 1, "-framerate", FPS, "-t", seconds, "-i", held]
    else:
        source = ["-framerate", FPS, "-i", os.path.join(frames_dir(shot, fmt), "f_%04d.png")]
    tmp = stem + ".tmp.mp4"
    ffmpeg(
        source
        + ["-loop", 1, "-framerate", FPS, "-t", seconds, "-i", png]
        + ["-filter_complex", graph, "-map", "[v]", "-frames:v", round(seconds * FPS)]
        + ["-c:v", "libx264", "-preset", "veryfast", "-crf", 8, tmp]
    )
    os.replace(tmp, out)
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


def listing(keys):
    data = {}
    for key in keys:
        shots = []
        for shot, start, end in timeline(key):
            a, b = caption_window(shot, end - start)
            window = [round(start + a, 3), round(film_seconds(key) if b is None else start + b, 3)]
            shots.append({"shot": shot, "start": start, "end": end, "caption": window})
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
        print(json.dumps(listing(keys), indent=1))
        problems = check_captions(keys, ("desktop", "mobile"), ("es", "en"))
        for p in problems:
            print("CAPTION", p, file=sys.stderr)
        raise SystemExit(1 if problems else 0)
    for fmt in formats:
        for lang in langs:
            for key in keys:
                film(key, lang, fmt, args.draft)


if __name__ == "__main__":
    main()
