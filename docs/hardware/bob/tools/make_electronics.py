"""LCD2004 dot matrix, backlight and printed circuit artwork of the control unit.

Writes bob/textures/{controller,lcd_a}.png and the generated fragment bob/parts/controller/_lcd_dots.pipe.

Usage (from docs/hardware):  uv run --no-project --with numpy --with pillow python bob/tools/make_electronics.py
"""

import os
import random

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

BOB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(BOB, "textures")
DOTS = os.path.join(BOB, "parts", "controller", "_lcd_dots.pipe")
FONTS = os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts")

# --- LCD2004 -------------------------------------------------------------------
# Matriz 5×8 de la ROM A00 del HD44780 para los caracteres que usa display_layout.rs (7 filas en hexadecimal;
# la octava es la línea del cursor y queda apagada).
GLYPHS = {
    " ": "00000000000000",
    "0": "0e11131519110e",
    "1": "040c040404040e",
    "2": "0e11010204081f",
    "3": "1f02040201110e",
    "4": "02060a121f0202",
    "5": "1f101e0101110e",
    "6": "0608101e11110e",
    "7": "1f010204080808",
    "8": "0e11110e11110e",
    "9": "0e11110f01020c",
    "%": "18190204081303",
    ".": "00000000000c0c",
    "-": "0000001f000000",
    "[": "0e08080808080e",
    "]": "0e02020202020e",
    "C": "0e11101010110e",
    "D": "1c12111111121c",
    "F": "1f10101e101010",
    "H": "1111111f111111",
    "L": "1010101010101f",
    "P": "1e11111e101010",
    "S": "0f10100e01011e",
    "T": "1f040404040404",
    "g": "000f110f01010e",
    "h": "10101619111111",
    "i": "04000c0404040e",
    "l": "0c04040404040e",
    "m": "00001a15151111",
    "o": "00000e1111110e",
    "p": "00001e111e1010",
    "t": "08081c08080906",
    "u": "0000111111130d",
    "x": "0000110a040a11",
}
# Iconos de la CGRAM, idénticos a ICONS de display_layout.rs (8 filas): 0 = antena (broker en línea), 1 = equis.
ONLINE, OFFLINE = "\x00", "\x01"
CGRAM = {
    ONLINE: (0b00000, 0b01110, 0b10001, 0b00100, 0b01010, 0b00000, 0b00100, 0b00000),
    OFFLINE: (0b00000, 0b10001, 0b01010, 0b00100, 0b01010, 0b10001, 0b00000, 0b00000),
}
# Geometría real del LCD2004 en unidades de escena (1 u = 10 mm): punto de 0,55 mm cada 0,60 mm,
# carácter cada 3,55 × 5,35 mm, área activa de 70,4 × 20,8 mm centrada en el origen (X a la derecha, Z arriba).
DOT, PITCH, CELL_W, CELL_H = 0.055, 0.060, 0.355, 0.535
X0, Z0 = -3.52, 1.04


def glyph(char):
    if char in CGRAM:
        return list(CGRAM[char])
    code = GLYPHS[char]
    return [int(code[i : i + 2], 16) & 31 for i in range(0, 14, 2)] + [0]


def _number(value, width, decimals):
    """Número alineado a la derecha como `{:>width$.decimals$}` de Rust, o `--` sin lectura."""
    if value is None:
        return " " * (width - 2) + "--"
    return "{:>{w}.{d}f}".format(value, w=width, d=decimals)


def _fit(text, columns=20):
    return (text + " " * columns)[:columns]


def lcd_rows(r, actuators, online=True):
    """Las cuatro filas de display_layout.rs::render: bomba, luz UV, ventilador y humidificador en [PLFH]."""
    header = "T {}C H {}%".format(_number(r["temperature"], 4, 1), _number(r["humidity"], 3, 0))
    flags = "".join(f if on else "-" for f, on in zip("PLFH", actuators))
    return [
        _fit(header, 19) + (ONLINE if online else OFFLINE),
        _fit("Light {} lux".format(_number(r["brightness"], 5, 0))),
        _fit("Soil {}% pH {}".format(_number(r["soilMoisture"], 3, 0), _number(r["ph"], 4, 1))),
        _fit("TDS {}ppm [{}]".format(_number(r["tds"], 4, 0), flags)),
    ]


def dots(rows):
    """Puntos encendidos de una pantalla: {(x, z)} en el centro de cada punto."""
    on = set()
    for r, row in enumerate(rows):
        assert len(row) == 20, row
        for c, char in enumerate(row):
            for j, bits in enumerate(glyph(char)):
                for i in range(5):
                    if bits >> (4 - i) & 1:
                        on.add(_dot(c, r, i, j))
    return on


def _dot(c, r, i, j):
    return (round(X0 + c * CELL_W + i * PITCH + DOT / 2, 4), round(Z0 - r * CELL_H - j * PITCH - DOT / 2, 4))


ALL_DOTS = {_dot(c, r, i, j) for c in range(20) for r in range(4) for i in range(5) for j in range(8)}


def _points(name, pts):
    body = ",".join("({:g},{:g})".format(x, z) for x, z in sorted(pts, key=lambda p: (-p[1], p[0])))
    return "{} = [{}]".format(name, body)


def write_dots(states):
    """Fragmento con los conjuntos de puntos de cada cambio de pantalla: fijos, que entran, que salen y apagados."""
    lines = [
        "# Generado por bob/tools/make_electronics.py a partir de display_layout.rs: no editar a mano.",
        "# Cada cambio k de la pantalla: LCD_S (siguen encendidos), LCD_I (se encienden), LCD_O (se apagan),",
        "# LCD_F (apagados en los dos estados). Coordenadas (x, z) del centro de cada punto, en unidades de escena.",
    ]
    for k in range(1, len(states)):
        a, b = dots(states[k - 1]), dots(states[k])
        lines.append("# Cambio {}: {} → {}".format(k, " | ".join(states[k - 1]), " | ".join(states[k])))
        lines.append(_points("LCD_S{}".format(k), a & b))
        lines.append(_points("LCD_I{}".format(k), b - a))
        lines.append(_points("LCD_O{}".format(k), a - b))
        lines.append(_points("LCD_F{}".format(k), ALL_DOTS - a - b))
    text = "\n".join(lines).replace("\x00", "⌁").replace("\x01", "x") + "\n"
    with open(DOTS, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    print("FRAGMENT", os.path.relpath(DOTS, BOB))


def backlight(name):
    """Difusor del LCD2004 (tile de 80 mm centrado): azul con los LED de borde a izquierda y derecha y grano fino."""
    size, mm = 1024, 1024 / 80
    yy, xx = (np.mgrid[0:size, 0:size] + 0.5) / mm - 40
    edge = np.exp(-((np.abs(xx) - 39) ** 2) / 90.0)
    centre = 1 - 0.10 * (xx / 38) ** 2 - 0.16 * (yy / 13) ** 2
    rng = np.random.default_rng(7)
    grain = np.asarray(
        Image.fromarray((rng.random((size, size)) * 255).astype("uint8")).filter(ImageFilter.GaussianBlur(1.2)), float
    )
    lum = np.clip(0.92 * centre + 0.18 * edge + (grain / 255 - 0.5) * 0.035, 0.6, 1.2)
    base = np.array([0x10, 0x3A, 0xC4], float) / 255
    a = np.clip(base[None, None, :] * lum[..., None], 0, 1)
    a = np.roll(a, (size // 2, size // 2), (0, 1))
    Image.fromarray((a * 255).astype("uint8")).save(os.path.join(OUT, name), optimize=True)
    print("TEXTURE", name)


# Lecturas de la toma lcd: tomate en maceta con el sustrato seco; la orden enciende la bomba (P) y luego llega una
# lectura nueva (cada 30 s). Valores dentro de los rangos de SmartPot-AI salvo la humedad del sustrato.
LCD_READING = {"temperature": 24.3, "humidity": 68, "brightness": 1420, "soilMoisture": 31, "ph": 6.0, "tds": 2050}
LCD_NEXT = dict(LCD_READING, temperature=24.4, humidity=67, brightness=1416, tds=2046)
LCD_STATES = (
    lcd_rows(LCD_READING, (False, True, False, False)),
    lcd_rows(LCD_READING, (True, True, False, False)),
    lcd_rows(LCD_NEXT, (True, True, False, False)),
)


# --- Placas -----------------------------------------------------------------------
class Board:
    """Lámina de 200×200 mm vista desde arriba; coordenadas en mm con el centro en (0, 0) y Y hacia arriba."""

    def __init__(self, size=4096):
        self.size, self.k = size, size / 200
        self.img = Image.new("RGB", (size, size), "#8b9490")
        self.d = ImageDraw.Draw(self.img)
        self.rng = random.Random(4)

    def p(self, x, y):
        return ((x + 100) * self.k, (100 - y) * self.k)

    def rect(self, x, y, w, h, fill, outline=None, width=0.0):
        a, b = self.p(x - w / 2, y + h / 2), self.p(x + w / 2, y - h / 2)
        self.d.rectangle((*a, *b), fill=fill, outline=outline, width=max(1, round(width * self.k)))

    def line(self, pts, colour, w):
        self.d.line([self.p(*q) for q in pts], fill=colour, width=max(1, round(w * self.k)), joint="curve")

    def disc(self, x, y, r, fill):
        cx, cy = self.p(x, y)
        r *= self.k
        self.d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=fill)

    def text(self, x, y, text, mm, fill="#e9efe9", bold=True, anchor="mm"):
        font = ImageFont.truetype(
            os.path.join(FONTS, "consolab.ttf" if bold else "consola.ttf"), round(mm * self.k * 1.35)
        )
        self.d.text(self.p(x, y), text, font=font, fill=fill, anchor=anchor)

    def pcb(self, x, y, w, h, mask, trace, buses, seed):
        """Máscara de soldadura con buses de pistas paralelas que doblan a 45°, vías y un borde de masa."""
        r = random.Random(seed)
        self.rect(x, y, w, h, trace)
        self.rect(x, y, w - 1.0, h - 1.0, mask)
        for _ in range(buses):
            lanes, pitch = r.randrange(2, 7), 0.62
            wide = r.random() < w / (w + h)
            along, across = (w, h) if wide else (h, w)
            a0 = r.uniform(-along / 2 + 2, along / 2 - 9)
            a1 = min(along / 2 - 2, a0 + r.uniform(7, along * 0.6))
            c0 = r.uniform(-across / 2 + 2, across / 2 - 2 - lanes * pitch)
            jog = r.choice((-1, 1)) * r.uniform(1.5, 5)
            if not -across / 2 + 1.5 < c0 + jog < across / 2 - 1.5 - lanes * pitch:
                jog = 0
            bend = r.uniform(a0 + 1, max(a0 + 1.1, a1 - abs(jog) - 1))
            for k in range(lanes):
                c = c0 + k * pitch
                # El codo se corre carril a carril para que las pistas conserven su separación.
                m = bend - (k * pitch * 0.41 if jog > 0 else -k * pitch * 0.41)
                end = a1 - r.uniform(0, 2.5)
                pts = [(a0 + r.uniform(0, 1.5), c), (m, c), (m + abs(jog), c + jog), (max(end, m + abs(jog)), c + jog)]
                pts = [(x + u, y + v) if wide else (x + v, y + u) for u, v in pts]
                self.line(pts, trace, 0.26)
                for q in (pts[0], pts[-1]):
                    self.disc(*q, 0.40, trace)
                    self.disc(*q, 0.18, "#05100c")

    def pads(self, x, y, n, dx, dy, r=0.85):
        for k in range(n):
            q = (x + dx * (k - (n - 1) / 2), y + dy * (k - (n - 1) / 2))
            self.disc(*q, r, "#d8b45a")

    def save(self, name):
        a = np.roll(np.asarray(self.img), (self.size // 2, self.size // 2), (0, 1))
        Image.fromarray(a).quantize(200, dither=Image.Dither.NONE).save(os.path.join(OUT, name), optimize=True)
        print("TEXTURE", name)


def controller():
    """Placas de la unidad con las posiciones de control_internals(): x igual, y = altura en la caja."""
    b = Board()
    b.pcb(-62, 14, 28, 55, "#0c1512", "#1d3029", 34, 1)
    for side in (-1, 1):
        b.pads(-62 + side * 11.5, 12, 19, 0, 2.54)
    left = ("3V3", "EN", "VP", "VN", "34", "35", "32", "33", "25", "26", "27", "14", "12", "GND", "13", "D2", "D3")
    left += ("CMD", "5V")
    right = ("GND", "23", "22", "TX", "RX", "21", "GND", "19", "18", "5", "17", "16", "4", "0", "2", "15", "D1")
    right += ("D0", "CLK")
    for k in range(19):
        y = 12 + 2.54 * (9 - k)
        b.text(-62 - 8.9, y, left[k], 1.0)
        b.text(-62 + 8.9, y, right[k], 1.0)
    b.text(-62, -9.4, "BOOT      EN", 1.0)
    b.pcb(20, 18, 75, 55, "#0f3f86", "#1b57ad", 46, 2)
    for k, name in enumerate(("WATER_PUMP", "UV_LIGHT", "FAN", "HUMIDIFIER")):
        x = -5 + 17.5 * k
        b.text(x, 14.2, name, 1.15)
        b.text(x, 42.8, "IN{}".format(k + 1), 1.5)
        b.text(x, -7.4, "NO COM NC", 1.0)
    b.pads(20, 44.6, 6, 2.54, 0)
    b.pcb(-62, -40, 21, 30, "#0f3f86", "#1b57ad", 14, 3)
    b.text(-62, -46.6, "TCA9548A", 1.1)
    b.pads(-62 - 9, -40, 12, 0, 2.3)
    b.pads(-62 + 9, -40, 12, 0, 2.3)
    # Bus principal a la izquierda y canales SDn/SCn a la derecha, de arriba abajo como en el módulo.
    left = ("VIN", "GND", "SDA", "SCL", "RST", "A0", "A1", "A2", "SD0", "SC0", "SD1", "SC1")
    right = ("SD2", "SC2", "SD3", "SC3", "SD4", "SC4", "SD5", "SC5", "SD6", "SC6", "SD7", "SC7")
    for k in range(12):
        y = -40 + 2.3 * (5.5 - k)
        b.text(-62 - 6.9, y, left[k], 0.9, anchor="lm")
        b.text(-62 + 6.9, y, right[k], 0.9, anchor="rm")
    b.pcb(-15, -44, 43, 21, "#0f3f86", "#1b57ad", 14, 4)
    b.text(6, -36.4, "OUT 5V", 1.4, anchor="rm")
    b.text(-35, -36.4, "IN 12V", 1.4, anchor="lm")
    b.save("controller.png")


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for state in LCD_STATES:
        print("LCD", " | ".join(row.replace(ONLINE, "*") for row in state))
    write_dots(LCD_STATES)
    backlight("lcd_a.png")
    controller()
