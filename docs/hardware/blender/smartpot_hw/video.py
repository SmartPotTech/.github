"""Video encoding (MP4 + animated WebP) with bilingual caption overlays drawn by ffmpeg."""

import os
import shutil
import subprocess

from . import spec

FONTS = {
    "bold": ("segoeuib.ttf", "DejaVuSans-Bold.ttf"),
    "regular": ("segoeui.ttf", "DejaVuSans.ttf"),
}
FONT_DIRS = (os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts"), "/usr/share/fonts/truetype/dejavu")


def _font(kind, workdir):
    """Copia la fuente junto a los cuadros para nombrarla sin rutas (ffmpeg no escapa bien 'C:')."""
    for name in FONTS[kind]:
        for d in FONT_DIRS:
            src = os.path.join(d, name)
            if os.path.exists(src):
                dst = os.path.join(workdir, kind + ".ttf")
                if not os.path.exists(dst):
                    shutil.copyfile(src, dst)
                return kind + ".ttf"
    raise FileNotFoundError("No font for " + kind)


def _alpha(a, b, fade=0.35):
    return "'if(lt(t,{a}),0,if(lt(t,{a}+{f}),(t-{a})/{f},if(lt(t,{b}-{f}),1,if(lt(t,{b}),({b}-t)/{f},0))))'".format(
        a=a, b=b, f=fade
    )


def _drawtext(workdir, key, text, font, size, colour, x, y, a, b, box=None, outline=0):
    path = "{}.txt".format(key)
    with open(os.path.join(workdir, path), "w", encoding="utf-8") as fh:
        fh.write(text)
    parts = [
        "drawtext=textfile={}".format(path),
        "fontfile={}".format(font),
        "fontsize={}".format(size),
        "fontcolor={}".format(colour),
        "x={}".format(x),
        "y={}".format(y),
        "alpha={}".format(_alpha(a, b)),
        "enable='between(t,{},{})'".format(a, b),
    ]
    if box:
        parts += ["box=1", "boxcolor={}".format(box), "boxborderw=18"]
    if outline:
        # Contorno y sombra tenues: el texto se lee aunque pase sobre piezas claras o iluminadas.
        parts += [
            "borderw={}".format(outline),
            "bordercolor=black@0.45",
            "shadowcolor=black@0.55",
            "shadowx=0",
            "shadowy={}".format(outline + 1),
        ]
    return ":".join(parts)


def png_size(path):
    """Ancho y alto de un PNG leyendo su cabecera IHDR."""
    with open(path, "rb") as fh:
        head = fh.read(24)
    return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")


def _scrim(ffmpeg, workdir, width, height):
    """Degradado negro en la franja inferior, solo mientras hay rótulo, para asentarlo sin tapar la imagen."""
    alpha = "if(lt(Y,H*0.62),0,140*pow((Y-H*0.62)/(H*0.38),1.5))"
    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=black:s={}x{}".format(width, height),
            "-vf",
            "format=rgba,geq=r=0:g=0:b=0:a='{}'".format(alpha),
            "-frames:v",
            "1",
            "scrim.png",
        ],
        check=True,
        cwd=workdir,
    )
    return "scrim.png"


def caption_filter(workdir, captions, lang, style, width, height):
    """captions: [(inicio_s, fin_s, {"es": (título, subtítulo), "en": (...)}[, lugar])].

    Los tamaños salen del lado corto: el rótulo mide lo mismo en escritorio (16:9) y en móvil (9:16). Con lugar "end",
    en escritorio el rótulo va a la derecha (el producto queda a la izquierda) y en móvil abajo, como los demás.
    """
    bold, regular = _font("bold", workdir), _font("regular", workdir)
    short = min(width, height)
    portrait = height > width
    chain = []
    for k, (a, b, texts, *place) in enumerate(captions):
        title, sub = texts[lang]
        if style == "ad":
            ts, ss = int(short * (0.062 if portrait else 0.066)), int(short * (0.033 if portrait else 0.034))
            ty = "h*0.79" if portrait else "h*0.76"
            x = "(w-text_w)/2"
            if place and place[0] == "end" and not portrait:
                ts, ss = int(ts * 1.35), int(ss * 1.2)
                x, ty = "w*0.55", "h*0.40"
            line = max(1, short // 540)
            chain.append(_drawtext(workdir, "c{}t".format(k), title, bold, ts, "white", x, ty, a, b, outline=line))
            if sub:
                chain.append(
                    _drawtext(
                        workdir,
                        "c{}s".format(k),
                        sub,
                        regular,
                        ss,
                        "0xDDF5EA",
                        x,
                        "{}+{}".format(ty, int(ts * 1.32)),
                        a + 0.15,
                        b,
                        outline=line,
                    )
                )
        else:
            ts, ss = int(short * 0.042), int(short * 0.026)
            left = str(int(short * 0.05))
            chain.append(
                _drawtext(
                    workdir,
                    "c{}t".format(k),
                    title,
                    bold,
                    ts,
                    "0x0B3D2B",
                    left,
                    "h-{}".format(int(ts * 2.9)),
                    a,
                    b,
                    box="white@0.86",
                )
            )
            if sub:
                chain.append(
                    _drawtext(
                        workdir,
                        "c{}s".format(k),
                        sub,
                        regular,
                        ss,
                        "0x5B6B63",
                        left,
                        "h-{}".format(int(ss * 1.9)),
                        a,
                        b,
                    )
                )
    return ",".join(chain)


def encode(frames_dir, mp4, webp=None, fps=24, captions=None, lang="es", style="tech", preview=960):
    """MP4 con rótulos y, si se pide, vista previa WebP cuyo lado largo mide preview píxeles."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        print("WARNING ffmpeg not found; frames kept in", frames_dir)
        return
    os.makedirs(os.path.dirname(mp4), exist_ok=True)
    width, height = png_size(os.path.join(frames_dir, "f_0001.png"))
    cmd = [ffmpeg, "-y", "-loglevel", "error", "-framerate", str(fps), "-i", "f_%04d.png"]
    if captions and style == "ad":
        cmd += ["-loop", "1", "-i", _scrim(ffmpeg, frames_dir, width, height)]
        text = caption_filter(frames_dir, captions, lang, style, width, height)
        side = width > height
        spans = [(c[0], c[1]) for c in captions if not (side and len(c) > 3 and c[3] == "end")]
        on = "+".join("between(t,{},{})".format(a, b) for a, b in spans) or "0"
        cmd += ["-filter_complex", "[0:v][1:v]overlay=0:0:shortest=1:enable='{}',{}".format(on, text)]
    elif captions:
        cmd += ["-vf", caption_filter(frames_dir, captions, lang, style, width, height)]
    cmd += [
        "-c:v",
        "libx264",
        "-preset",
        "slow",
        "-crf",
        "19",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        "-metadata",
        "title=SmartPot",
        "-metadata",
        "artist=" + spec.DRAWN_BY,
        "-metadata",
        "copyright=" + spec.COMPANY,
        os.path.abspath(mp4),
    ]
    subprocess.run(cmd, check=True, cwd=frames_dir)
    if webp:
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-loglevel",
                "error",
                "-framerate",
                str(fps),
                "-i",
                "f_%04d.png",
                "-vf",
                "fps=12,scale={}:flags=lanczos".format(
                    "{}:-2".format(preview) if width >= height else "-2:{}".format(preview)
                ),
                "-c:v",
                "libwebp",
                "-loop",
                "0",
                "-q:v",
                "70",
                "-compression_level",
                "6",
                os.path.abspath(webp),
            ],
            check=True,
            cwd=frames_dir,
        )
    print("ENCODED", mp4, webp or "")


def poster(frames_dir, frame, out_jpg, size=1600):
    """Extrae un cuadro como imagen de portada (lado largo de hasta size píxeles)."""
    ffmpeg = shutil.which("ffmpeg")
    src = os.path.join(frames_dir, "f_{:04d}.png".format(frame))
    width, height = png_size(src)
    scale = "{}:-2".format(min(size, width)) if width >= height else "-2:{}".format(min(size, height))
    os.makedirs(os.path.dirname(out_jpg), exist_ok=True)
    subprocess.run(
        [ffmpeg, "-y", "-loglevel", "error", "-i", src, "-vf", "scale=" + scale, "-q:v", "3", out_jpg],
        check=True,
    )
