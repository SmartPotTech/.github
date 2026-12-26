"""Procedural backdrops and surface maps for the macro scenes (written to bob/textures).

Usage (from docs/hardware):  uv run --no-project --with numpy --with pillow python bob/tools/make_textures.py
"""

import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "textures")
SIZE = 1024
RNG = np.random.default_rng(7)
Y, X = np.mgrid[0:SIZE, 0:SIZE] / SIZE


def rgb(code):
    return np.array([int(code[i : i + 2], 16) / 255 for i in (1, 3, 5)])


def blob(cx, cy, r):
    return np.exp(-(((X - cx) ** 2 + (Y - cy) ** 2) / r**2))[..., None]


def noise(cells, blur, seed):
    """Ruido suave que se repite sin costura."""
    small = np.random.default_rng(seed).random((cells, cells))
    img = Image.fromarray((np.tile(small, (3, 3)) * 255).astype("uint8")).resize((SIZE * 3,) * 2, Image.BICUBIC)
    img = img.filter(ImageFilter.GaussianBlur(blur)).crop((SIZE, SIZE, SIZE * 2, SIZE * 2))
    a = np.asarray(img, float) / 255
    return (a - a.min()) / (a.max() - a.min())


def save(a, name, blur=0, centred=True):
    if blur:
        # Se desenfoca antes de desplazar, para que la costura quede en el borde y no en el centro.
        img = Image.fromarray((np.clip(a, 0, 1) * 255).astype("uint8")).filter(ImageFilter.GaussianBlur(blur))
        a = np.asarray(img, float) / 255
    if centred:
        # Bob repite la textura desde el origen del mundo: media vuelta deja su centro en (0, 0).
        a = np.roll(a, (SIZE // 2, SIZE // 2), (0, 1))
    # Un grano mínimo evita bandas en los degradados oscuros al codificar el video.
    a = a + RNG.normal(0, 0.004, a.shape)
    img = Image.fromarray((np.clip(a, 0, 1) * 255).astype("uint8"))
    os.makedirs(OUT, exist_ok=True)
    img.save(os.path.join(OUT, name), optimize=True)
    print("TEXTURE", name)


def water():
    """Fondo bajo el agua: degradado azul verdoso con haces de luz desde la superficie."""
    top = np.clip(1 - Y * 1.25, 0, 1)[..., None] ** 1.4
    a = rgb("#04150f") + top * rgb("#1F6FA0") * 0.75
    a = a + blob(0.62, 0.30, 0.34) * rgb("#2D9CDB") * 0.55 + blob(0.25, 0.62, 0.30) * rgb("#067A52") * 0.55
    angle = (X - 0.55) / (Y + 0.35)
    rays = sum(np.sin(angle * f + p) * w for f, p, w in ((13, 0.3, 1), (23, 1.7, 0.7), (41, 4, 0.45), (67, 2, 0.25)))
    a = a + (np.clip(rays / 2, 0, 1) * np.clip(1 - Y * 1.1, 0, 1))[..., None] * rgb("#8fdcff") * 0.28
    save(a * 0.8, "water.png", 3)


def bokeh(name, base, colours, count, seed, gain=0.5):
    """Follaje o taller desenfocado: discos suaves de varios tamaños sobre un degradado."""
    r = np.random.default_rng(seed)
    a = rgb(base) * (1.25 - 0.8 * Y)[..., None] * np.ones((SIZE, SIZE, 3))
    for k in range(count):
        cx, cy, rad = r.random(), r.random() ** 1.2, r.uniform(0.03, 0.10)
        d = np.sqrt((X - cx) ** 2 + (Y - cy) ** 2) / rad
        disc = np.clip((1 - d) * 9, 0, 1) * (0.65 + 0.35 * np.clip(d, 0, 1) ** 4)
        a = a + disc[..., None] * rgb(colours[k % len(colours)]) * r.uniform(0.08, gain)
    save(a, name, 7)


def studio():
    """Fondo oscuro de estudio con dos focos suaves de la marca."""
    a = rgb("#04110c") * np.ones((SIZE, SIZE, 3)) + blob(0.68, 0.36, 0.30) * rgb("#0B3D2B") * 0.95
    a = a + blob(0.22, 0.64, 0.26) * rgb("#1F6FA0") * 0.42
    save(a, "studio.png", 3)


def leaf():
    """Hoja: nervadura central en u = 0.5, nervios laterales y variación de verde. También su relieve."""
    img = Image.new("L", (SIZE, SIZE), 0)
    d = ImageDraw.Draw(img)
    d.line((SIZE // 2, 0, SIZE // 2, SIZE), fill=255, width=16)
    for side in (-1, 1):
        for k in range(-3, 13):
            pts = []
            for s in np.linspace(0, 1, 24):
                x = 0.5 + side * 0.5 * s
                y = (k + 0.5 * (side > 0)) / 11 + 0.02 + 0.20 * s - 0.07 * s**2
                pts.append((x * SIZE, SIZE - y * SIZE))
            d.line(pts, fill=205, width=7, joint="curve")
    veins = np.asarray(img.filter(ImageFilter.GaussianBlur(3)), float) / 255
    cells = noise(150, 2, 5)
    patches = noise(9, 40, 3)
    a = rgb("#2f7d32") * (0.75 + 0.5 * patches[..., None]) + rgb("#7fc25a") * (veins * 0.75)[..., None]
    a = a * (0.88 + 0.2 * cells[..., None])
    save(a, "leaf.png", 1, centred=False)
    bump = 0.55 + 0.25 * cells + 0.15 * patches - 0.5 * veins
    save(np.repeat(np.clip(bump, 0, 1)[..., None], 3, 2), "leaf_bump.png", 1, centred=False)


if __name__ == "__main__":
    water()
    studio()
    bokeh("foliage.png", "#0B3D2B", ("#067A52", "#00B074", "#7fc25a", "#F2B632", "#0B3D2B"), 70, 11, 0.35)
    bokeh("cabinet.png", "#071c15", ("#0B3D2B", "#1F6FA0", "#067A52", "#2D9CDB"), 34, 5, 0.22)
    leaf()
