"""Leaf maps and Bob fragments for the exported systems.

Usage (from docs/hardware, after export_systems.py):
  uv run --no-project --with pillow python bob/tools/make_hero_parts.py

Writes bob/scenes/hero/_systems/<key>.pipe (one load() and mat() per material plus the grow lamps), the leaf
textures and the roughness map of the stage floor in build/bob/systems/tex.
"""

import json
import math
import os
import random

from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
BOB_DIR = os.path.dirname(HERE)
BUILD = os.path.join(os.path.dirname(BOB_DIR), "build", "bob", "systems")
OUT = os.path.join(BOB_DIR, "scenes", "hero", "_systems")

# Color joven, color maduro, nervadura, número de nervios laterales, rugosidad y brillo encerado.
LEAVES = {
    "leaf_lettuce": ("#b4d860", "#4f9428", "#e3f0b4", 7, 0.36, 0.2),
    "leaf_tomato": ("#5c9c34", "#2c5e22", "#93c46c", 10, 0.5, 0.0),
    "leaf_strawberry": ("#5a9a30", "#285a1a", "#8cbc64", 12, 0.42, 0.2),
}
# Lechuga de cerca: el moteado grueso común se leía como manchas de acuarela y la hoja, como cartón. Aquí el limbo
# va casi liso, más claro hacia el nervio central y la base (el corazón pálido de la lechuga), y el material deja
# pasar más luz y suma un brillo rasante suave para que el contraluz la atraviese.
LEAF_STYLE = {
    "leaf_lettuce": {"mottle": 0.07, "heart": 0.45, "mat": "subsurface=0.5, sss_radius=0.08, sheen=0.2"},
}

# Argumentos de mat() por material; lo que no esté aquí usa el color exportado.
LOOKS = {
    "abs_grey": 'color="#c9cfcb", roughness=0.42, rough_var=0.15',
    "air_stone": 'color="#7c8a93", roughness=0.95, shader="noise", color2="#5d6970", scale=30, bump=1',
    "alu_black": 'color="#4a5256", metallic=0.9, roughness=0.34, aniso=0.6',
    "alu_raw": 'color="#cdd2d4", metallic=1, roughness=0.3, aniso=0.85',
    "bottle_hdpe": 'color="#e4e5dd", roughness=0.35, subsurface=0.4, sss_radius=0.05, rough_var=0.2',
    "brand_leaf700": 'color="#067A52", roughness=0.35, clearcoat=0.3',
    "calyx_green": 'color="#4c8a2c", roughness=0.5, subsurface=0.3, sss_radius=0.03',
    "cap_blue": 'color="#2D9CDB", roughness=0.3',
    "cap_red": 'color="#c0352b", roughness=0.32',
    "chip_black": 'color="#17191a", roughness=0.28',
    "clay_pebbles": 'color="#8a4a2a", roughness=0.8, shader="noise", color2="#4f2614", scale=9, bump=2',
    "coco_perlite": 'color="#3a2317", roughness=0.95, shader="voronoi", color2="#9a8a74", scale=14, bump=2',
    "fan_black": 'color="#1d2021", roughness=0.4',
    "flower_center": 'color="#e2b81c", roughness=0.6',
    "foam_white": 'color="#d9dbd4", roughness=0.9, shader="noise", color2="#c6c9c1", scale=16, bump=0.6',
    # Aquenios en color con relieve leve: con bump 1,2 cada celda de Voronoi era una faceta con su brillo y la fresa
    # se veía como una gema tallada en el primer plano.
    "fruit_strawberry": 'color="#b8101c", roughness=0.22, clearcoat=0.7, subsurface=0.35, sss_radius=0.05, '
    'shader="voronoi", color2="#c8721c", scale=22, bump=0.35',
    "fruit_strawberry_unripe": 'color="#dfe3b4", roughness=0.3, clearcoat=0.4, subsurface=0.4, sss_radius=0.04',
    # Piel de tomate brillante pero no de espejo: con capa lisa al máximo cada caja de luz se veía como un cuadrado
    # duro en el primer plano; algo de rugosidad irregular las funde en brillos suaves.
    "fruit_tomato_green": 'color="#7dae3c", roughness=0.18, clearcoat=0.55, subsurface=0.3, sss_radius=0.06, '
    "rough_var=0.25",
    "fruit_tomato_orange": 'color="#e0701e", roughness=0.18, clearcoat=0.55, subsurface=0.35, sss_radius=0.06, '
    "rough_var=0.25",
    "fruit_tomato_red": 'color="#c11f13", roughness=0.16, clearcoat=0.6, subsurface=0.35, sss_radius=0.06, '
    "rough_var=0.25",
    "hdpe_black": 'color="#1f2826", roughness=0.32, clearcoat=0.35, rough_var=0.2, wear=0.1',
    "hdpe_lid": 'color="#1e2523", roughness=0.36, clearcoat=0.25, rough_var=0.2, wear=0.1',
    "ink_black": 'color="#121413", roughness=0.5',
    "ink_white": 'color="#e8ece9", roughness=0.5, emissive="#ffffff", emission=0.15',
    "label_paper": 'color="#d8d9d2", roughness=0.6',
    "lamp_housing": 'color="#2b3236", metallic=0.85, roughness=0.32, aniso=0.5',
    "lcd_backlight": 'color="#10306a", emissive="#1E5FD0", emission=1.1',
    "lcd_text": 'color="#ffffff", emissive="#eaf4ff", emission=2.5',
    # Cara emisora de las barras: su brillo sigue a LAMP, igual que la luz que proyectan.
    "led_strip": 'color="#fff4e6", emissive="#ffeeda", emission=5*LAMP',
    "netcup_black": 'color="#161a19", roughness=0.4',
    "pcb_black": 'color="#141718", roughness=0.3, clearcoat=0.3',
    "pcb_blue": 'color="#1d4c9c", roughness=0.3, clearcoat=0.3',
    "pcb_green": 'color="#1f5e3a", roughness=0.3, clearcoat=0.3',
    "pe_hose": 'color="#151918", roughness=0.28, clearcoat=0.3',
    "petal_white": 'color="#eeeee6", roughness=0.45, subsurface=0.4, sss_radius=0.03',
    "petal_yellow": 'color="#f4d21e", roughness=0.45, subsurface=0.4, sss_radius=0.03',
    "phenolic_ply": 'color="#3c2a22", roughness=0.3, clearcoat=0.3, shader="wood", color2="#2a1c16", scale=1.5',
    "probe_epoxy": 'color="#202325", roughness=0.25',
    "probe_glass": 'color="#e8f0ee", roughness=0.04, transmission=0.95, ior=1.5',
    "pvc_grey": 'color="#858d8c", roughness=0.34, rough_var=0.15',
    "pvc_white": 'color="#d5d8d2", roughness=0.28, clearcoat=0.15, rough_var=0.15',
    "rubber_black": 'color="#131514", roughness=0.55',
    # Manguera de aire de silicona algo esmerilada: brilla en los bordes sin verse como un tubo de neón.
    "silicone_clear": 'color="#d6e2dc", roughness=0.3, transmission=0.6, ior=1.41',
    "status_amber": 'color="#F2B632", emissive="#F2B632", emission=4',
    "status_green": 'color="#00B074", emissive="#00B074", emission=4',
    # Alambre galvanizado satinado: con rugosidad 0,3 los anillos finos del tutor centelleaban y se
    # escalonaban de cerca.
    "steel_galv": 'color="#b4b9bc", metallic=1, roughness=0.45, rough_var=0.2',
    "stem_green": 'color="#5e8c3a", roughness=0.5, subsurface=0.25, sss_radius=0.03',
    "stem_pale": 'color="#b9cc8c", roughness=0.45, subsurface=0.35, sss_radius=0.03',
    "terracotta_pp": 'color="#c9673f", roughness=0.55, shader="noise", color2="#b55a36", scale=5, bump=0.5',
    "water": 'color="#bfe4d8", depth=0.6, roughness=0.02',
    "white_plastic": 'color="#d4d7d2", roughness=0.34, rough_var=0.15',
}
SOFT = ("fruit_", "calyx", "stem", "petal", "flower", "leaf_", "pe_hose", "rubber", "clay", "netcup")


def mix(a, b, k):
    pa, pb = (tuple(int(c[i : i + 2], 16) for i in (1, 3, 5)) for c in (a, b))
    return tuple(round(x + (y - x) * k) for x, y in zip(pa, pb))


def leaf_map(path, base, vein, laterals, seed, mottle=0.22, heart=0.0):
    """Limbo con nervio central, nervios laterales oblicuos y moteado (u a lo ancho, v de base a punta).

    mottle es la fuerza del moteado; heart aclara el limbo hacia el nervio central y la base.
    """
    w, h = 384, 512
    rng = random.Random(seed)
    grid = (24, 32) if heart == 0 else (48, 64)
    spots = Image.new("L", grid)
    spots.putdata([rng.randint(0, 255) for _ in range(grid[0] * grid[1])])
    spots = spots.resize((w, h), Image.BICUBIC).filter(ImageFilter.GaussianBlur(6 if heart == 0 else 2))
    light, dark = (Image.new("RGB", (w, h), mix(base, tint, mottle)) for tint in ("#d8e878", "#0c2a0c"))
    img = Image.composite(light, dark, spots)
    if heart > 0:
        cols, rows = 24, 32
        pale = Image.new("L", (cols, rows))
        pale.putdata(
            [
                round(255 * heart * (1 - abs(2 * x / (cols - 1) - 1)) ** 2 * (0.45 + 0.55 * y / (rows - 1)))
                for y in range(rows)
                for x in range(cols)
            ]
        )
        img = Image.composite(Image.new("RGB", (w, h), mix(vein, base, 0.35)), img, pale.resize((w, h), Image.BICUBIC))
    veins = Image.new("L", (w, h), 0)
    draw = ImageDraw.Draw(veins)
    for k in range(laterals):
        y = h * (0.94 - 0.86 * k / laterals)
        for side in (-1, 1):
            pts = [(w / 2 + side * w * 0.5 * t, y - h * (0.17 * t + 0.1 * t * t)) for t in (i / 10 for i in range(11))]
            for i in range(10):
                draw.line(pts[i : i + 2], fill=200 - i * 14, width=max(1, 5 - i // 2))
            for i in (2, 4, 6):
                x0, y0 = pts[i]
                draw.line([(x0, y0), (x0 + side * w * 0.04, y0 - h * 0.075)], fill=95, width=2)
    for i in range(20):
        t0, t1 = i / 20, (i + 1) / 20
        draw.line([(w / 2, h * (1 - t0)), (w / 2, h * (1 - t1))], fill=255, width=max(2, round(15 * (1 - t0))))
    veins = veins.filter(ImageFilter.GaussianBlur(1.2))
    img = Image.composite(Image.new("RGB", (w, h), mix(vein, vein, 0)), img, veins.point(lambda v: int(v * 0.85)))
    img.save(path, optimize=True)


def dots_map(path):
    """Un diodo por celda de la placa de LED; el fondo gris apenas emite."""
    img = Image.new("RGB", (64, 64), (38, 38, 36))
    ImageDraw.Draw(img).ellipse((19, 19, 45, 45), fill=(255, 232, 204))
    img.save(path)


def floor_map(path, tile=80.0, size=256):
    """Rugosidad del suelo del estudio de los sistemas: brillante junto al producto y mate a partir de 9–22 unidades.

    Se aplica en coordenadas de mundo con tscale igual al lado de la baldosa, así que el centro del estudio cae en una
    esquina; la distancia se mide a la esquina más cercana. En el suelo brillante las barras de LED, que miran hacia
    abajo, se reflejaban como una mancha clara lejos del sistema (abajo del cuadro en móvil); así el reflejo del
    producto sigue nítido en su base y lo lejano se funde.
    """
    img = Image.new("L", (size, size))
    data = []
    for y in range(size):
        for x in range(size):
            u, v = x / (size - 1) * tile, y / (size - 1) * tile
            k = min(max((math.hypot(min(u, tile - u), min(v, tile - v)) - 9) / 13, 0.0), 1.0)
            data.append(round(255 * (0.16 + 0.54 * k * k * (3 - 2 * k))))
    img.putdata(data)
    img.save(path)


def leaf_args(name, textures):
    stem, tone = name.rsplit("_", 1)
    young, old, vein, laterals, rough, coat = LEAVES[stem]
    style = LEAF_STYLE.get(stem, {})
    k = {"young": 0.12, "mid": 0.55, "old": 0.95}[tone]
    base = "#{:02x}{:02x}{:02x}".format(*mix(young, old, k))
    if name not in textures:
        path = os.path.join(BUILD, "tex", name + ".png")
        leaf_map(
            path, base, vein, laterals, len(name) * 13 + laterals, style.get("mottle", 0.22), style.get("heart", 0.0)
        )
        textures.add(name)
    return 'color="#ffffff", texture="@build/systems/tex/{}.png", roughness={}, clearcoat={}, {}'.format(
        name, rough, coat, style.get("mat", "subsurface=0.3, sss_radius=0.04")
    )


def lamp_lines(lamps):
    """Una luz de área por barra o placa: hacia abajo, o hacia el eje si la barra es vertical (torre)."""
    lines = []
    for lo, hi in lamps:
        c = [(a + b) / 2 for a, b in zip(lo, hi)]
        d = [b - a for a, b in zip(lo, hi)]
        if d[2] > max(d[0], d[1]):
            inward = math.hypot(c[0], c[1]) or 1.0
            at = (c[0] * (1 - 0.3 / inward), c[1] * (1 - 0.3 / inward), c[2])
            lines.append(
                'light("area", at=({:.2f},{:.2f},{:.2f}), look=(0,0,{:.2f}), power=200*LAMP, size=(0.3,{:.2f}), '
                'color="#ffe6c4")'.format(*at, c[2], d[2])
            )
        else:
            size = (max(d[0], 0.3), max(d[1], 0.3))
            power = 520 if size[1] < 1 else 560
            lines.append(
                'light("area", at=({0:.2f},{1:.2f},{2:.2f}), look=({0:.2f},{1:.2f},0), power={3}*LAMP, '
                'size=({4:.2f},{5:.2f}), color="#ffe6c4")'.format(c[0], c[1], lo[2] - 0.08, power, *size)
            )
    return lines


def write_pipe(key, info, textures):
    lines = [
        "# Generado por bob/tools/make_hero_parts.py: no editar a mano.",
        "# Sistema {} con {}: {} triángulos.".format(key, info["crop"], info["triangles"]),
        "LAMP = 1  # @param",
    ]
    for name, entry in info["materials"].items():
        if name.startswith("leaf_"):
            args = leaf_args(name, textures)
        elif name == "led_board":
            args = 'color="#ffffff", texture="@build/systems/tex/led_dots.png", tscale=0.14, '
            args += 'emissive="#ffffff", emission=4*LAMP'
        elif name in LOOKS:
            args = LOOKS[name]
        else:
            args = 'color="{}", roughness={}, metallic={}'.format(entry["color"], entry["rough"], entry["metal"])
        angle = 80 if name.startswith(SOFT) else 35
        lines.append(
            'sys_{0} = load("@build/systems/{1}/{0}.obj") | smooth(angle={2}) | mat("sys_{0}", {3})'.format(
                name, key, angle, args
            )
        )
    lines += lamp_lines(info["lamps"])
    with open(os.path.join(OUT, key + ".pipe"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")
    print("PIPE", key, len(info["materials"]), "materials", info["triangles"], "triangles")


def main():
    os.makedirs(os.path.join(BUILD, "tex"), exist_ok=True)
    os.makedirs(OUT, exist_ok=True)
    dots_map(os.path.join(BUILD, "tex", "led_dots.png"))
    floor_map(os.path.join(BUILD, "tex", "floor_rough.png"))
    textures = set()
    for key in ("pot", "nft", "tower", "raft"):
        path = os.path.join(BUILD, key, "system.json")
        if not os.path.exists(path):
            raise SystemExit("missing export for {}: run bob/tools/export_systems.py with Blender first".format(key))
        with open(path, encoding="utf-8") as fh:
            write_pipe(key, json.load(fh), textures)


if __name__ == "__main__":
    main()
