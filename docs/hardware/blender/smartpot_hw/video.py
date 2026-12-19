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
    """Degradado negro en el tercio inferior, como en los anuncios de producto, para asentar los rótulos."""
    alpha = "if(lt(Y,H*0.56),0,165*pow((Y-H*0.56)/(H*0.44),1.35))"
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


def caption_filter(workdir, captions, lang, style, height):
    """captions: [(inicio_s, fin_s, {"es": (título, subtítulo), "en": (...)})]."""
    bold, regular = _font("bold", workdir), _font("regular", workdir)
    chain = []
    for k, (a, b, texts) in enumerate(captions):
        title, sub = texts[lang]
        if style == "ad":
            ts, ss = int(height * 0.066), int(height * 0.034)
            ty = "h*0.76"
            line = max(1, height // 540)
            chain.append(
                _drawtext(workdir, "c{}t".format(k), title, bold, ts, "white", "(w-text_w)/2", ty, a, b, outline=line)
            )
            if sub:
                chain.append(
                    _drawtext(
                        workdir,
                        "c{}s".format(k),
                        sub,
                        regular,
                        ss,
                        "0xDDF5EA",
                        "(w-text_w)/2",
                        "h*0.76+{}".format(int(ts * 1.32)),
                        a + 0.15,
                        b,
                        outline=line,
                    )
                )
        else:
            ts, ss = int(height * 0.042), int(height * 0.026)
            chain.append(
                _drawtext(
                    workdir,
                    "c{}t".format(k),
                    title,
                    bold,
                    ts,
                    "0x0B3D2B",
                    "54",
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
                        "54",
                        "h-{}".format(int(ss * 1.9)),
                        a,
                        b,
                    )
                )
    return ",".join(chain)


def encode(frames_dir, mp4, webp=None, fps=24, captions=None, lang="es", style="tech", height=720, webp_width=560):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        print("WARNING ffmpeg not found; frames kept in", frames_dir)
        return
    os.makedirs(os.path.dirname(mp4), exist_ok=True)
    cmd = [ffmpeg, "-y", "-loglevel", "error", "-framerate", str(fps), "-i", "f_%04d.png"]
    if captions and style == "ad":
        width, full = png_size(os.path.join(frames_dir, "f_0001.png"))
        cmd += ["-loop", "1", "-i", _scrim(ffmpeg, frames_dir, width, full)]
        text = caption_filter(frames_dir, captions, lang, style, height)
        cmd += ["-filter_complex", "[0:v][1:v]overlay=0:0:shortest=1,{}".format(text)]
    elif captions:
        cmd += ["-vf", caption_filter(frames_dir, captions, lang, style, height)]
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
                "fps=12,scale={}:-2:flags=lanczos".format(webp_width),
                "-c:v",
                "libwebp",
                "-loop",
                "0",
                "-q:v",
                "60",
                "-compression_level",
                "6",
                os.path.abspath(webp),
            ],
            check=True,
            cwd=frames_dir,
        )
    print("ENCODED", mp4, webp or "")


def poster(frames_dir, frame, out_jpg, width=1280):
    """Extrae un cuadro como imagen de portada."""
    ffmpeg = shutil.which("ffmpeg")
    src = os.path.join(frames_dir, "f_{:04d}.png".format(frame))
    os.makedirs(os.path.dirname(out_jpg), exist_ok=True)
    subprocess.run(
        [ffmpeg, "-y", "-loglevel", "error", "-i", src, "-vf", "scale={}:-2".format(width), "-q:v", "3", out_jpg],
        check=True,
    )
