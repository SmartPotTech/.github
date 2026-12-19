"""Compose the SmartPot hardware drawing sheets (A3, first-angle projection) with typst.

Runs with plain CPython after the Blender jobs (build.py --plan, --stills, --assembly)
have written build/plan, build/stills and build/steps:

    python blender/make_plans.py            # every sheet
    python blender/make_plans.py nft        # one system (pot, nft, tower, raft, control)

Each system sheet has two pages (general arrangement and assembly sequence) and is
exported to plans/<sheet>_<code>.pdf plus one PNG preview per page.
"""

import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from smartpot_hw import spec  # noqa: E402

BUILD = os.environ.get("SMARTPOT_BUILD", os.path.join(ROOT, "build"))
OUT = os.path.join(ROOT, "plans")
SHEETS = os.path.join(BUILD, "sheets")
# typst solo lee archivos bajo su raíz: la común a la salida y a los intermedios.
TYPST_ROOT = os.path.commonpath([ROOT, os.path.abspath(BUILD)])


def typst_path(path):
    return "/" + os.path.relpath(path, TYPST_ROOT).replace(os.sep, "/")

# Paleta SmartPot.
INK, MUTED, LINE, SURFACE = "#17261F", "#5B6B63", "#D5E3DC", "#F2F7F4"
LEAF_700, LEAF_900, LEAF_100, WATER_700 = "#067A52", "#0B3D2B", "#DDF5EA", "#1F6FA0"

# Hoja A3 horizontal con margen de encuadernación a la izquierda.
PAGE_W, PAGE_H = 420.0, 297.0
FRAME = (20.0, 10.0, 410.0, 287.0)
SPLIT = 275.0  # columna derecha: render, lista de materiales, notas y rótulo
TB_H = 56.0
VIEW_GAP = 16.0

VIEWS = {
    "front": lambda p: (p[0], p[2]),
    "top": lambda p: (p[0], p[1]),
    "left": lambda p: (-p[1], p[2]),
}
VIEW_TITLES = {
    "front": ("Vista frontal", "Front view"),
    "top": ("Planta", "Top view"),
    "left": ("Vista lateral izquierda", "Left side view"),
}

CONTROL = {
    "key": "control", "code": "SP-CTL", "sheet": "SP-HW-05",
    "name": {"es": "Unidad de control", "en": "Control unit"},
}


def s(text):
    """Cadena de typst (las reglas de escape coinciden con las de JSON)."""
    return json.dumps(str(text), ensure_ascii=False)


def mm(v):
    return "{:.2f}mm".format(v)


class Sheet:
    """Acumula el código typst de una página con coordenadas absolutas en mm."""

    def __init__(self):
        self.parts = []

    def add(self, code):
        self.parts.append(code)

    def place(self, x, y, body):
        self.add("#place(top + left, dx: {}, dy: {}, {})".format(mm(x), mm(y), body))

    def line(self, x1, y1, x2, y2, width=0.25, color=INK, dash=None):
        stroke = '(paint: rgb("{}"), thickness: {}pt{})'.format(
            color, width, ', dash: "{}"'.format(dash) if dash else "")
        self.add("#place(top + left, line(start: ({}, {}), end: ({}, {}), stroke: {}))".format(
            mm(x1), mm(y1), mm(x2), mm(y2), stroke))

    def rect(self, x, y, w, h, stroke=0.5, fill=None, color=INK):
        self.place(x, y, 'rect(width: {}, height: {}, stroke: {}, fill: {})'.format(
            mm(w), mm(h), '{}pt + rgb("{}")'.format(stroke, color) if stroke else "none",
            'rgb("{}")'.format(fill) if fill else "none"))

    def poly(self, pts, color=INK):
        self.add('#place(top + left, polygon(fill: rgb("{}"), stroke: none, {}))'.format(
            color, ", ".join("({}, {})".format(mm(x), mm(y)) for x, y in pts)))

    def text(self, x, y, w, h, body, align="center + horizon"):
        """Texto dentro de una caja fija para poder centrarlo sin conocer su ancho."""
        self.place(x, y, "box(width: {}, height: {}, align({}, {}))".format(mm(w), mm(h), align, body))

    def source(self):
        return "\n".join(self.parts)


def label(text, size=6, color=INK, weight="regular", font="Segoe UI"):
    return 'text(font: "{}", size: {}pt, fill: rgb("{}"), weight: "{}", {})'.format(font, size, color, weight, s(text))


def bilingual(es, en, size=6, gap=0.6, weight="regular"):
    return 'stack(spacing: {}mm, {}, {})'.format(
        gap, label(es, size, INK, weight), label(en, size - 0.5, MUTED, "regular"))


# --- Cotas -------------------------------------------------------------------------

def fmt(value):
    value = round(value, 1)
    return "{:.0f}".format(value) if abs(value - round(value)) < 0.05 else "{:.1f}".format(value).replace(".", ",")


def arrow(sheet, x, y, dx, dy):
    """Punta de flecha rellena que apunta en (dx, dy) con el vértice en (x, y)."""
    size, half = 2.2, 0.65
    nx, ny = -dy, dx
    bx, by = x - dx * size, y - dy * size
    sheet.poly([(x, y), (bx + nx * half, by + ny * half), (bx - nx * half, by - ny * half)])


def dimension(sheet, view, dim):
    _view, kind, p1, p2, offset, text = dim
    u1, v1 = VIEWS[view["view"]](p1)
    u2, v2 = VIEWS[view["view"]](p2)
    x1, y1 = view["to_paper"](u1, v1)
    x2, y2 = view["to_paper"](u2, v2)
    gap, over = 1.0, 1.6
    if kind == "h":
        value = abs(u2 - u1)
        yl = min(y1, y2) - offset if offset >= 0 else max(y1, y2) - offset
        for x, y in ((x1, y1), (x2, y2)):
            sign = 1 if yl > y else -1
            sheet.line(x, y + sign * gap, x, yl + sign * over, 0.18)
        a, b = sorted((x1, x2))
        if b - a >= 8:
            sheet.line(a, yl, b, yl)
            arrow(sheet, a, yl, -1, 0)
            arrow(sheet, b, yl, 1, 0)
        else:
            sheet.line(a - 5, yl, b + 5, yl)
            arrow(sheet, a, yl, 1, 0)
            arrow(sheet, b, yl, -1, 0)
        sheet.text((a + b) / 2 - 20, yl - 3.6, 40, 3.2, label(text or fmt(value), 6.2), "center + bottom")
    else:
        value = abs(v2 - v1)
        xl = max(x1, x2) + offset if offset >= 0 else min(x1, x2) + offset
        for x, y in ((x1, y1), (x2, y2)):
            sign = 1 if xl > x else -1
            sheet.line(x + sign * gap, y, xl + sign * over, y, 0.18)
        a, b = sorted((y1, y2))
        if b - a >= 8:
            sheet.line(xl, a, xl, b)
            arrow(sheet, xl, a, 0, -1)
            arrow(sheet, xl, b, 0, 1)
        else:
            sheet.line(xl, a - 5, xl, b + 5)
            arrow(sheet, xl, a, 0, 1)
            arrow(sheet, xl, b, 0, -1)
        body = "rotate(-90deg, reflow: true, {})".format(label(text or fmt(value), 6.2))
        sheet.text(xl - 3.8, (a + b) / 2 - 20, 3.2, 40, body, "right + horizon")


# --- Vistas --------------------------------------------------------------------------

def layout_views(plan, area, valign="center"):
    """Coloca frontal, planta (debajo) y lateral izquierda (a la derecha): diédrico europeo."""
    views = {v["view"]: dict(v) for v in plan["views"]}
    for v in views.values():
        v["w"] = v["res"][0] / v["px_per_mm"]
        v["h"] = v["res"][1] / v["px_per_mm"]
    f, t, left = views["front"], views["top"], views["left"]
    total_w = f["w"] + VIEW_GAP + left["w"]
    total_h = f["h"] + VIEW_GAP + t["h"]
    ax, ay, aw, ah = area
    x0 = ax + (aw - total_w) / 2
    y0 = ay + ((ah - total_h) / 2 if valign == "center" else 6)
    f["x"], f["y"] = x0, y0
    left["x"], left["y"] = x0 + f["w"] + VIEW_GAP, y0 + (f["h"] - left["h"]) / 2
    t["x"], t["y"] = x0, y0 + f["h"] + VIEW_GAP
    for v in views.values():
        k = v["scale"]

        def to_paper(u, w, v=v, k=k):
            return v["x"] + (u - v["u0"]) / k, v["y"] + (v["v1"] - w) / k

        v["to_paper"] = to_paper
    return views, (x0, y0, total_w, total_h)


def draw_views(sheet, code, plan, dims, area, valign="center"):
    views, box = layout_views(plan, area, valign)
    for name, v in views.items():
        path = typst_path(os.path.join(BUILD, "plan", code, v["file"]))
        sheet.place(v["x"], v["y"], 'image("{}", width: {})'.format(path, mm(v["w"])))
        es, en = VIEW_TITLES[name]
        sheet.text(v["x"], v["y"] + v["h"] + 0.8, v["w"], 6,
                   'stack(spacing: 0.5mm, {}, {})'.format(label(es.upper(), 6, INK, "bold"), label(en, 5.5, MUTED)),
                   "center + top")
    for dim in dims:
        dimension(sheet, views[dim[0]], dim)
    return views, box


# --- Bloques de la columna derecha -----------------------------------------------------

def projection_symbol(sheet, x, y):
    """Símbolo de primer diedro (ISO 5456-2): círculos a la izquierda, cono a la derecha."""
    cy = y + 3.2
    for r in (3.0, 1.7):
        sheet.place(x + 3.2 - r, cy - r, 'circle(radius: {}, stroke: 0.35pt + rgb("{}"))'.format(mm(r), INK))
    tx = x + 9.0
    pts = [(tx, cy - 3.0), (tx + 8.0, cy - 1.7), (tx + 8.0, cy + 1.7), (tx, cy + 3.0)]
    for (ax, ay), (bx, by) in zip(pts, pts[1:] + pts[:1]):
        sheet.line(ax, ay, bx, by, 0.35)
    sheet.line(x - 0.8, cy, tx + 9.0, cy, 0.15, MUTED, "dash-dotted")


def title_block(sheet, info, page, pages, scale_text):
    x, y, w, h = SPLIT, FRAME[3] - TB_H, FRAME[2] - SPLIT, TB_H
    sheet.rect(x, y, w, h, 0.5)
    rows = [y, y + 14, y + 27, y + 37, y + 47, y + h]
    for r in rows[1:-1]:
        sheet.line(x, r, x + w, r, 0.3)
    # Fila 1: marca y proyección.
    sheet.text(x + 3, y + 1, 60, 12, 'stack(spacing: 0.8mm, text(font: "Bahnschrift", size: 15pt, weight: "bold", '
               'fill: rgb("{}"), "SmartPot"), {})'.format(LEAF_700, label(spec.COMPANY + " · Hardware", 6, MUTED)),
               "left + horizon")
    sheet.line(x + 95, y, x + 95, y + 14, 0.3)
    projection_symbol(sheet, x + 98, y + 1.6)
    sheet.text(x + 95, y + 9, w - 95, 5, label("Primer diedro / First angle", 5.2, MUTED), "center + horizon")
    # Fila 2: título.
    sheet.text(x + 3, y + 14, w - 6, 13, bilingual(info["title_es"], info["title_en"], 9.5, 0.8, "bold"),
               "left + horizon")
    # Filas 3 y 4: datos.
    cells = [
        [("Código", "Code", info["code"]), ("Lámina", "Sheet", info["sheet"]), ("Escala", "Scale", scale_text),
         ("Unidades", "Units", "mm")],
        [("Dibujó", "Drawn by", spec.DRAWN_BY), ("Fecha", "Date", spec.DATE), ("Rev.", "Rev.", spec.REVISION),
         ("Hoja", "Page", "{}/{}".format(page, pages))],
    ]
    widths = [(0, 47), (47, 75), (75, 100), (100, 135)]
    for row, top in zip(cells, (rows[2], rows[3])):
        for (a, b), (es, en, value) in zip(widths, row):
            if a:
                sheet.line(x + a, top, x + a, top + 10, 0.3)
            sheet.text(x + a + 1.5, top + 0.6, b - a - 3, 3.4, label("{} / {}".format(es, en), 4.6, MUTED),
                       "left + top")
            sheet.text(x + a + 1.5, top + 4.2, b - a - 3, 5.2, label(value, 7.2, INK, "bold"), "left + horizon")
    # Fila 5: cultivos o contenido y tolerancias.
    sheet.text(x + 3, rows[4] + 0.5, w - 6, 8.5, 'stack(spacing: 0.8mm, {}, {})'.format(
        label(info["footer_es"], 5.6), label(info["footer_en"], 5.3, MUTED)), "left + horizon")


def image_cell(sheet, x, y, w, h, path, caption_es=None, caption_en=None):
    """Imagen ajustada a una caja, con pie bilingüe opcional."""
    cap = 6.5 if caption_es else 0
    sheet.place(x, y, 'box(width: {}, height: {}, clip: true, align(center + horizon, image("{}", '
                'width: 100%, height: 100%, fit: "contain")))'.format(mm(w), mm(h - cap), path))
    if caption_es:
        sheet.text(x, y + h - cap + 0.3, w, cap, 'stack(spacing: 0.4mm, {}, {})'.format(
            label(caption_es, 5.6, INK, "bold"), label(caption_en, 5.2, MUTED)), "center + top")


def bom_table(rows, width, head=("Cant.", "Descripción / Description", "Especificación / Spec")):
    cells = []
    for title in head:
        cells.append('table.cell(fill: rgb("{}"), {})'.format(LEAF_700, label(title, 5.6, "#FFFFFF", "bold")))
    for n, (qty, es, en, spec_text) in enumerate(rows):
        fill = ', fill: rgb("{}")'.format(SURFACE) if n % 2 else ""
        cells.append('table.cell({}{})'.format(label(qty, 6, INK, "bold"), fill))
        cells.append('table.cell({}{})'.format(bilingual(es, en, 5.9, 0.35), fill))
        cells.append('table.cell({}{})'.format(label(spec_text, 5.6, INK), fill))
    return ('block(width: {}, table(columns: (9mm, 1fr, 34mm), inset: (x: 1.2mm, y: 0.9mm), align: left + horizon, '
            'stroke: 0.3pt + rgb("{}"), {}))').format(mm(width), LINE, ", ".join(cells))


def notes_block(notes_es, notes_en, width, extra=None):
    items = list(zip(notes_es, notes_en)) + (extra or [])
    lines = []
    for n, (es, en) in enumerate(items, start=1):
        lines.append('grid(columns: (3mm, 1fr), column-gutter: 0.8mm, {}, {})'.format(
            label("{}.".format(n), 5.8, LEAF_700, "bold"), bilingual(es, en, 5.8, 0.3)))
    return 'block(width: {}, stack(spacing: 1.6mm, {}, {}))'.format(
        mm(width), label("NOTAS / NOTES", 6.4, LEAF_700, "bold"), ", ".join(lines))


GENERAL_NOTES = [
    ("Cotas en mm. No medir sobre el plano. Tolerancias generales ISO 2768-m.",
     "Dimensions in mm. Do not scale the drawing. General tolerances ISO 2768-m."),
]


def frame(sheet):
    x0, y0, x1, y1 = FRAME
    sheet.rect(5, 5, PAGE_W - 10, PAGE_H - 10, 0.25, color=LINE)
    sheet.rect(x0, y0, x1 - x0, y1 - y0, 0.7)
    sheet.line(SPLIT, y0, SPLIT, y1, 0.5)
    # Marcas de centrado.
    for x, y, dx, dy in ((PAGE_W / 2, 5, 0, 5), (PAGE_W / 2, PAGE_H - 5, 0, -5), (5, PAGE_H / 2, 5, 0),
                         (PAGE_W - 5, PAGE_H / 2, -5, 0)):
        sheet.line(x, y, x + dx, y + dy, 0.5)


# --- Imágenes ----------------------------------------------------------------------------

def jpeg(src, width):
    """Copia JPEG reducida (los PNG de render pesarían decenas de MB dentro del PDF)."""
    if not os.path.exists(src):
        return None
    rel = os.path.relpath(src, BUILD).replace(os.sep, "_")
    dst = os.path.join(SHEETS, "img", os.path.splitext(rel)[0] + ".jpg")
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if not os.path.exists(dst) or os.path.getmtime(dst) < os.path.getmtime(src):
        subprocess.run(["magick", src, "-background", "white", "-alpha", "remove", "-resize", "{}x>".format(width),
                        "-quality", "88", dst], check=True)
    return typst_path(dst)


def plan_for(code):
    path = os.path.join(BUILD, "plan", code, "views.json")
    if not os.path.exists(path):
        raise SystemExit("Missing {}: run build.py --plan first".format(path))
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


# --- Láminas -------------------------------------------------------------------------------

def crops_text(system):
    es = " · ".join(spec.CROPS[c]["es"] for c in system["crops"])
    en = " · ".join(spec.CROPS[c]["en"] for c in system["crops"])
    return "Cultivos: " + es, "Crops: " + en


def page_general(system):
    key, code = system["key"], system["code"]
    plan = plan_for(code)
    sheet = Sheet()
    frame(sheet)
    area = (FRAME[0] + 4, FRAME[1] + 4, SPLIT - FRAME[0] - 8, FRAME[3] - FRAME[1] - 8)
    draw_views(sheet, code, plan, spec.DIMS[key](), area)
    x, w = SPLIT + 4, FRAME[2] - SPLIT - 8
    # Renders ilustrativos de los cultivos.
    crops = system["crops"][:2]
    cw = (w - 3) / len(crops)
    for n, crop in enumerate(crops):
        path = jpeg(os.path.join(BUILD, "stills", "{}_{}.png".format(code, crop)), 900)
        if path:
            image_cell(sheet, x + n * (cw + 3), FRAME[1] + 3, cw, 74, path, spec.CROPS[crop]["es"],
                       spec.CROPS[crop]["en"])
    sheet.text(x, FRAME[1] + 77.5, w, 3.5, label("Vistas ilustrativas sin escala / Illustrative views, not to scale",
                                                 5, MUTED), "center + horizon")
    sheet.line(SPLIT, FRAME[1] + 82, FRAME[2], FRAME[1] + 82, 0.3)
    sheet.place(x, FRAME[1] + 85, bom_table(spec.BOM[key], w))
    notes = spec.NOTES[key]
    sheet.place(x, FRAME[3] - TB_H - 52, notes_block(notes["es"], notes["en"], w, GENERAL_NOTES))
    es, en = crops_text(system)
    title_block(sheet, {"title_es": system["name"]["es"] + " · Disposición general",
                        "title_en": system["name"]["en"] + " · General arrangement",
                        "code": code, "sheet": system["sheet"], "footer_es": es, "footer_en": en},
                1, 2, "1:{}".format(plan["scale"]))
    return sheet


COMMISSIONING = [
    ("Llenar el depósito hasta la marca y revisar fugas con la bomba encendida 10 min.",
     "Fill the tank to the mark and check for leaks with the pump running for 10 min."),
    ("Calibrar la sonda de pH con soluciones 4,01 y 7,00, y la de TDS con una solución de 1413 µS/cm.",
     "Calibrate the pH probe with 4.01 and 7.00 buffers and the TDS probe with a 1413 µS/cm solution."),
    ("Energizar la unidad de control: el LCD muestra lecturas y el indicador ▲ al conectar con el servidor.",
     "Power the control unit: the LCD shows readings and the ▲ marker once it reaches the server."),
    ("Desde el panel web (Control), probar cada actuador: el relé conmuta y la orden vuelve como EXECUTED.",
     "From the web panel (Control), test each actuator: the relay clicks and the command returns EXECUTED."),
    ("Trasplantar plántulas con 2–3 hojas verdaderas y activar la automatización del cultivo.",
     "Transplant seedlings with 2–3 true leaves and turn on the crop automation."),
]


def page_sequence(system, scale):
    code = system["code"]
    sheet = Sheet()
    frame(sheet)
    path = os.path.join(BUILD, "steps", code, "steps.json")
    steps = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            steps = json.load(fh)["steps"]
    x0, y0 = FRAME[0] + 5, FRAME[1] + 4
    cols, gap = 4, 4.0
    cw = (FRAME[2] - FRAME[0] - 10 - gap * (cols - 1)) / cols
    ch = cw * 9 / 16 + 9
    sheet.text(x0, y0, 200, 6, bilingual("SECUENCIA DE MONTAJE", "Assembly sequence", 8, 0.5, "bold"), "left + top")
    y0 += 9
    for n, item in enumerate(steps):
        cx = x0 + (n % cols) * (cw + gap)
        cy = y0 + (n // cols) * (ch + gap)
        img = jpeg(os.path.join(BUILD, "steps", code, item["file"]), 1100)
        sheet.rect(cx, cy, cw, ch - 9, 0.3, color=LINE)
        image_cell(sheet, cx, cy, cw, ch - 9, img)
        sheet.place(cx, cy + 2, 'box(fill: rgb("{}"), inset: (x: 1.6mm, y: 1mm), radius: 1mm, {})'.format(
            LEAF_700, label(str(item["step"]), 8, "#FFFFFF", "bold")))
        sheet.text(cx, cy + ch - 8.4, cw, 8, bilingual(item["es"], item["en"], 6.6, 0.4, "bold"), "left + top")
    # Puesta en marcha y render final.
    top = y0 + 2 * (ch + gap) + 2
    sheet.line(FRAME[0], top, SPLIT, top, 0.3)
    sheet.place(x0, top + 3, 'block(width: {}, stack(spacing: 1.8mm, {}, {}))'.format(
        mm(SPLIT - FRAME[0] - 10), label("PUESTA EN MARCHA / COMMISSIONING", 6.8, LEAF_700, "bold"),
        ", ".join('grid(columns: (4mm, 1fr), column-gutter: 1mm, {}, {})'.format(
            label("{}.".format(n), 6.4, LEAF_700, "bold"), bilingual(es, en, 6.4, 0.3))
            for n, (es, en) in enumerate(COMMISSIONING, start=1))))
    sheet.line(SPLIT, top, SPLIT, FRAME[3] - TB_H, 0.5)
    hero = jpeg(os.path.join(BUILD, "stills", "{}_{}.png".format(code, system["crops"][0])), 900)
    if hero:
        image_cell(sheet, SPLIT + 4, top + 2, FRAME[2] - SPLIT - 8, FRAME[3] - TB_H - top - 4, hero,
                   "Sistema terminado", "Finished system")
    title_block(sheet, {"title_es": system["name"]["es"] + " · Secuencia de montaje",
                        "title_en": system["name"]["en"] + " · Assembly sequence",
                        "code": code, "sheet": system["sheet"],
                        "footer_es": "Cuadros tomados de la animación técnica de montaje (videos/).",
                        "footer_en": "Frames taken from the technical assembly animation (videos/)."},
                2, 2, "1:{}".format(scale))
    return sheet


def wiring_table(width):
    cells = []
    for title in ("Pin ESP32", "Bus / Función · Function", "Dispositivo / Device"):
        cells.append('table.cell(fill: rgb("{}"), {})'.format(LEAF_700, label(title, 5.8, "#FFFFFF", "bold")))
    for n, (pin, bus, device) in enumerate(spec.WIRING):
        fill = ', fill: rgb("{}")'.format(SURFACE) if n % 2 else ""
        for value, weight in ((pin, "bold"), (bus, "regular"), (device, "regular")):
            cells.append('table.cell({}{})'.format(label(value, 6.2, INK, weight), fill))
    return ('block(width: {}, table(columns: (30mm, 46mm, 1fr), inset: (x: 1.4mm, y: 1.1mm), align: left + horizon, '
            'stroke: 0.3pt + rgb("{}"), {}))').format(mm(width), LINE, ", ".join(cells))


def page_control():
    code = CONTROL["code"]
    plan = plan_for(code)
    sheet = Sheet()
    frame(sheet)
    area = (FRAME[0] + 4, FRAME[1] + 4, SPLIT - FRAME[0] - 8, 160)
    draw_views(sheet, code, plan, spec.DIMS["control"](), area)
    x, w = FRAME[0] + 6, SPLIT - FRAME[0] - 12
    sheet.line(FRAME[0], FRAME[1] + 170, SPLIT, FRAME[1] + 170, 0.3)
    sheet.place(x, FRAME[1] + 174, 'stack(spacing: 2mm, {}, {})'.format(
        bilingual("CONEXIONADO (pines del prototipo físico)", "Wiring (physical prototype pins)", 7, 0.4, "bold"),
        wiring_table(w)))
    rx, rw = SPLIT + 4, FRAME[2] - SPLIT - 8
    cw = (rw - 3) / 2
    for n, (name, es, en) in enumerate((("closed", "Cerrada", "Closed"), ("inside", "Interior (tapa en rayos X)",
                                                                           "Inside (X-ray lid)"))):
        path = jpeg(os.path.join(BUILD, "stills", "SP-CTL_{}.png".format(name)), 900)
        if path:
            image_cell(sheet, rx + n * (cw + 3), FRAME[1] + 3, cw, 74, path, es, en)
    sheet.line(SPLIT, FRAME[1] + 82, FRAME[2], FRAME[1] + 82, 0.3)
    sheet.place(rx, FRAME[1] + 85, bom_table(spec.CONTROL_BOM, rw))
    extra = [
        ("Relés activos en bajo (ACTUATOR_ACTIVE_LOW=1). Cargas de 230 V solo a través del relé y con fusible.",
         "Active-low relays (ACTUATOR_ACTIVE_LOW=1). 230 V loads only through the relay and fused."),
        ("Firmware SmartPot-IoT (Rust) o SmartPot-IoT-Python; LCD2004 con cuatro filas de lecturas.",
         "SmartPot-IoT (Rust) or SmartPot-IoT-Python firmware; LCD2004 shows four rows of readings."),
    ]
    sheet.place(rx, FRAME[3] - TB_H - 36, notes_block([], [], rw, GENERAL_NOTES + extra))
    title_block(sheet, {"title_es": "Unidad de control · Conjunto y conexionado",
                        "title_en": "Control unit · Assembly and wiring",
                        "code": code, "sheet": CONTROL["sheet"],
                        "footer_es": "Común a SP-POT, SP-NFT, SP-TWR y SP-RFT.",
                        "footer_en": "Shared by SP-POT, SP-NFT, SP-TWR and SP-RFT."},
                1, 1, "1:{}".format(plan["scale"]))
    return sheet


def document(pages, title):
    head = ('#set document(title: {}, author: {}, keywords: ("SmartPot", "hydroponics", "hardware"))\n'
            '#set page(width: 420mm, height: 297mm, margin: 0mm)\n'
            '#set text(font: "Segoe UI", lang: "es")\n').format(s(title), s(spec.DRAWN_BY))
    return head + "\n#pagebreak()\n".join(p.source() for p in pages) + "\n"


def compile_sheet(name, source):
    os.makedirs(SHEETS, exist_ok=True)
    os.makedirs(OUT, exist_ok=True)
    typ = os.path.join(SHEETS, name + ".typ")
    with open(typ, "w", encoding="utf-8") as fh:
        fh.write(source)
    pdf = os.path.join(OUT, name + ".pdf")
    subprocess.run(["typst", "compile", "--root", TYPST_ROOT, typ, pdf], check=True)
    png = os.path.join(SHEETS, name + "-{p}.png")
    subprocess.run(["typst", "compile", "--root", TYPST_ROOT, "--format", "png", "--ppi", "110", typ, png],
                   check=True)
    n = 1
    while os.path.exists(png.replace("{p}", str(n))):
        src = png.replace("{p}", str(n))
        dst = os.path.join(OUT, "{}_p{}.webp".format(name, n))
        subprocess.run(["magick", src, "-quality", "90", dst], check=True)
        n += 1
    print("SHEET", pdf, "{} page(s)".format(n - 1))


def main():
    wanted = sys.argv[1:] or ["pot", "nft", "tower", "raft", "control"]
    if shutil.which("typst") is None or shutil.which("magick") is None:
        raise SystemExit("typst and ImageMagick (magick) must be on PATH")
    for key in wanted:
        if key == "control":
            compile_sheet("{}_{}".format(CONTROL["sheet"], CONTROL["code"]),
                          document([page_control()], "SmartPot {} · {}".format(CONTROL["sheet"], CONTROL["name"]["en"])))
            continue
        system = spec.SYSTEMS[key]
        scale = plan_for(system["code"])["scale"]
        pages = [page_general(system), page_sequence(system, scale)]
        compile_sheet("{}_{}".format(system["sheet"], system["code"]),
                      document(pages, "SmartPot {} · {}".format(system["sheet"], system["name"]["en"])))


if __name__ == "__main__":
    main()
