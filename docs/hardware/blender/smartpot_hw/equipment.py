"""Shared equipment: net cups, lights, fan, control unit, sensors, pumps and tanks."""

import math
import os

import bmesh
import bpy
from mathutils import Matrix, Vector

from . import geo, spec


def group(name, objects, loc=(0, 0, 0), rot=(0, 0, 0)):
    """Agrupa piezas construidas en el origen bajo un vacío y lo ubica (mm, grados)."""
    empty = bpy.data.objects.new(name, None)
    empty.empty_display_size = 0.05
    geo.link(empty)
    for obj in objects:
        obj.parent = empty
    return geo.place(empty, loc, rot)


def mono_font():
    path = os.path.join(bpy.utils.system_resource("DATAFILES", path="fonts"), "DejaVuSansMono.woff2")
    for candidate in (path, os.path.join(os.path.dirname(path), "bmonofont-i18n.ttf")):
        if os.path.exists(candidate):
            try:
                return bpy.data.fonts.load(candidate, check_existing=True)
            except RuntimeError:
                continue
    return None


# --- Canastilla, depósitos y estructura -------------------------------------


def net_cup(lib, fill="clay"):
    """Canastilla de 2" con arcilla expandida o coco; origen en el fondo de la canastilla."""
    c = spec.NET_CUP
    rl, rt, rb, h = c["lip_d"] / 2, c["top_d"] / 2, c["bottom_d"] / 2, c["h"]
    cup = geo.lathe(
        "netcup",
        [(0, 0), (rb, 0), (rt, h - 3), (rl, h - 3), (rl, h), (rt - 1.4, h), (rb - 1.4, 1.4), (0, 1.4)],
        lib["netcup"],
        40,
        closed=True,
    )
    top = geo.lathe(
        "netcup_fill", [(0, h - 4), (rt - 1.6, h - 5), (rt - 1.6, h - 18), (0, h - 18)], lib[fill], 32, closed=True
    )
    return geo.join("NetCup", [cup, top])


def rect_tank(name, size, center_xy, mat, wall=4, radius=25, z0=0):
    """Depósito rectangular abierto: caja sin tapa con bisel vertical y espesor de pared."""
    x, y, z = size
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector((geo.m(x), geo.m(y), geo.m(z))), verts=bm.verts)
    bmesh.ops.translate(bm, vec=Vector((0, 0, geo.m(z / 2))), verts=bm.verts)
    top = [f for f in bm.faces if f.normal.z > 0.9]
    bmesh.ops.delete(bm, geom=top, context="FACES_ONLY")
    obj = geo.mesh_object(name, bm, mat)
    geo.bevel(obj, radius, 6, 30)
    sol = obj.modifiers.new("Solidify", "SOLIDIFY")
    sol.thickness = geo.m(wall)
    sol.offset = -1
    return geo.place(obj, (center_xy[0], center_xy[1], z0))


def lid(name, size, center, mat, radius=10):
    return geo.box(name, size, center, mat, radius=radius, segments=3)


def round_tank(name, d, z, wall, mat, z0=0):
    r = d / 2
    body = geo.lathe(
        name,
        [
            (0, 0),
            (r - 6, 0),
            (r, 6),
            (r, z - 8),
            (r + 6, z - 4),
            (r + 6, z),
            (r - wall, z),
            (r - wall, wall),
            (0, wall),
        ],
        mat,
        72,
        closed=True,
    )
    return geo.place(body, (0, 0, z0))


def saddle(name, d, height, center, mat):
    """Silleta para tubo: bloque con asiento curvo (pendiente del NFT)."""
    w = d * 0.7
    prof = []
    steps = 10
    for k in range(steps + 1):
        a = math.pi + math.pi * k / steps
        prof.append((d / 2 * math.cos(a), height + d / 2 + d / 2 * math.sin(a)))
    verts2d = [(-w / 2, 0), (w / 2, 0), (w / 2, height + d / 2 - math.sqrt(max(0, (d / 2) ** 2 - (w / 2) ** 2)))]
    verts2d += [(x, z) for x, z in reversed(prof) if abs(x) < w / 2]
    verts2d += [(-w / 2, height + d / 2 - math.sqrt(max(0, (d / 2) ** 2 - (w / 2) ** 2)))]
    bm = bmesh.new()
    front = [bm.verts.new((geo.m(x), geo.m(-15), geo.m(z))) for x, z in verts2d]
    back = [bm.verts.new((geo.m(x), geo.m(15), geo.m(z))) for x, z in verts2d]
    n = len(front)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((front[i], front[j], back[j], back[i]))
    bm.faces.new(list(reversed(front)))
    bm.faces.new(back)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    obj = geo.mesh_object(name, bm, mat)
    return geo.place(obj, center, (0, 0, 90))


# --- Iluminación y ventilación ------------------------------------------------


def led_bar(lib, length, loc, rot=(0, 0, 0), hang=0):
    """Barra LED de espectro completo a lo largo de X; la cara emisora mira hacia -Z."""
    w, h = spec.LED_BAR["w"], spec.LED_BAR["h"]
    parts = [
        geo.box("led_body", (length, w, h), (0, 0, h / 2), lib["alu"], radius=1.5),
        geo.box("led_strip", (length - 16, w - 8, 1.5), (0, 0, -0.2), lib["led"]),
        geo.box("led_cap_l", (6, w + 1, h + 1), (-length / 2 - 2, 0, h / 2), lib["fan"], radius=1),
        geo.box("led_cap_r", (6, w + 1, h + 1), (length / 2 + 2, 0, h / 2), lib["fan"], radius=1),
    ]
    if hang:
        for x in (-length / 2 + 40, length / 2 - 40):
            parts.append(geo.rod_between("led_wire", 1.2, (x, 0, h), (x, 0, h + hang), lib["steel"], 8))
    return group("LEDBar", parts, loc, rot)


def quantum_board(lib, w, d, loc, hang=0):
    parts = [
        geo.box("qb_frame", (w + 20, d + 20, 18), (0, 0, 9), lib["alu_raw"], radius=2),
        geo.box("qb_pcb", (w, d, 1.6), (0, 0, -0.9), lib["led_dots"]),
        geo.box("qb_driver", (180, 70, 40), (0, 0, 38), lib["alu_raw"], radius=3),
        geo.box("qb_driver_label", (90, 1, 22), (0, -35.6, 38), lib["label"]),
    ]
    if hang:
        for x in (-w / 2 + 20, w / 2 - 20):
            for y in (-d / 2 + 20, d / 2 - 20):
                parts.append(
                    geo.rod_between("qb_rope", 1.5, (x, y, 18), (x * 0.9, y * 0.4, 18 + hang), lib["rubber"], 8)
                )
    return group("LEDPanel", parts, loc)


def clip_fan(lib, loc, rot=(0, 0, 0)):
    """Ventilador de pinza Ø150; sopla hacia +Y local."""
    parts = [
        geo.lathe("fan_ring", [(68, -14), (76, -14), (76, 14), (68, 14)], lib["fan"], 48, closed=True, rot=(90, 0, 0))
    ]
    for k, r in enumerate((20, 35, 50, 65)):
        parts.append(
            geo.lathe(
                "fan_grill",
                [(r - 1, 14), (r + 1, 14), (r + 1, 16), (r - 1, 16)],
                lib["fan"],
                40,
                closed=True,
                rot=(90, 0, 0),
            )
        )
    for k in range(8):
        a = math.radians(45 * k)
        parts.append(
            geo.rod_between(
                "fan_spoke",
                2.2,
                (12 * math.cos(a), -15, 12 * math.sin(a)),
                (72 * math.cos(a), -15, 72 * math.sin(a)),
                lib["fan"],
                6,
            )
        )
    parts.append(geo.cylinder("fan_hub", 34, 26, (0, 0, 0), lib["fan"], 32, rot=(90, 0, 0)))
    for k in range(5):
        a = 72 * k
        blade = geo.box("fan_blade", (52, 2.2, 28), (0, 0, 0), lib["fan"], radius=1.0)
        blade.data.transform(Matrix.Translation((geo.m(42), 0, 0)))
        # Primero el ángulo de ataque sobre el eje radial (X) y luego el reparto alrededor del eje (Y).
        blade.rotation_euler = (math.radians(28), math.radians(a), 0)
        parts.append(blade)
    parts.append(geo.box("fan_motor", (40, 30, 40), (0, 22, 0), lib["fan"], radius=4))
    parts.append(geo.rod_between("fan_neck", 12, (0, 36, -20), (0, 36, -88), lib["fan"], 16))
    parts.append(geo.box("fan_clamp", (34, 44, 30), (0, 36, -100), lib["fan"], radius=4))
    return group("ClipFan", parts, loc, rot)


# --- Unidad de control --------------------------------------------------------


def control_box(lib, loc, rot=(0, 0, 0)):
    """Caja IP65 200×150×75 con LCD2004, franja de marca y prensaestopas. Frente hacia -Y."""
    c = spec.CONTROL_BOX
    w, h, d = c["w"], c["h"], c["d"]
    parts = [
        geo.box("cb_body", (w, d - 12, h), (0, 6, 0), lib["abs"], radius=8),
        geo.box("cb_lid", (w + 2, 14, h + 2), (0, -d / 2 + 6, 0), lib["abs"], radius=7),
        geo.box("cb_band", (w - 16, 1.2, 24), (0, -d / 2 - 1.4, h / 2 - 22), lib["brand"], radius=0.6),
        geo.box("cb_bezel", (98, 4, 60), (0, -d / 2 - 2, -6), lib["chip"], radius=1.5),
        geo.box("cb_screen", (78, 1, 28), (0, -d / 2 - 4.3, -6), lib["lcd"]),
    ]
    parts.append(
        geo.text(
            "cb_brand",
            "SmartPot",
            11,
            (-w / 2 + 16, -d / 2 - 2.2, h / 2 - 22),
            (90, 0, 0),
            lib["white_ink"],
            align="LEFT",
        )
    )
    parts.append(
        geo.text(
            "cb_model",
            "CONTROL UNIT",
            4.2,
            (w / 2 - 14, -d / 2 - 2.2, h / 2 - 22),
            (90, 0, 0),
            lib["white_ink"],
            align="RIGHT",
        )
    )
    for k, (label, mat) in enumerate((("PWR", "status_green"), ("WiFi", "status_green"), ("MQTT", "status_amber"))):
        x = -30 + 30 * k
        parts.append(geo.cylinder("cb_led", 5, 2, (x, -d / 2 - 1.2, -50), lib[mat], 16, rot=(90, 0, 0)))
        parts.append(geo.text("cb_led_txt", label, 3.4, (x, -d / 2 - 0.9, -58), (90, 0, 0), lib["ink"]))
    for k in range(4):
        x = -60 + 40 * k
        parts.append(geo.cylinder("cb_gland", 16, 12, (x, 4, -h / 2 - 6), lib["chip"], 6))
        parts.append(geo.cylinder("cb_gland_nut", 13, 8, (x, 4, -h / 2 - 15), lib["chip"], 20))
    for x in (-w / 2 - 8, w / 2 + 8):
        parts.append(geo.box("cb_ear", (16, 4, 40), (x, d / 2 - 2, 0), lib["abs"], radius=2))
    return group("ControlBox", parts, loc, rot)


def control_internals(lib, box):
    """Interior de la unidad: ESP32-DevKitC, 4 relés, TCA9548A, fuente 12 V, reductor 5 V y placa del LCD."""
    c = spec.CONTROL_BOX
    w, h, d = c["w"], c["h"], c["d"]
    y = d / 2 - 7  # cara interior de la placa de montaje
    parts = [geo.box("ci_plate", (w - 26, 2, h - 26), (0, y + 1, 0), lib["alu"], radius=1)]
    # ESP32-DevKitC: PCB negra, módulo blindado, antena impresa, USB y dos filas de pines.
    parts += [
        geo.box("ci_esp_pcb", (28, 1.6, 55), (-62, y - 5, 14), lib["pcb_black"], radius=0.4),
        geo.box("ci_esp_module", (18, 1.2, 25.5), (-62, y - 6.4, 22), lib["pcb_black"], radius=0.2),
        geo.box("ci_esp_shield", (16, 2.6, 17), (-62, y - 8.2, 19), lib["alu_raw"], radius=0.3),
        geo.box("ci_esp_usb", (8, 3, 6), (-62, y - 7.4, -11.5), lib["alu_raw"], radius=0.4),
    ]
    for sx in (-1, 1):
        parts.append(geo.box("ci_esp_header", (2.5, 8.5, 48), (-62 + sx * 11.5, y - 1.5, 12), lib["chip"], radius=0.2))
    # Módulo de 4 relés: PCB azul, relés azules, borneras verdes y optoacopladores.
    parts.append(geo.box("ci_relay_pcb", (75, 1.6, 55), (20, y - 5, 18), lib["pcb_blue"], radius=0.4))
    for k in range(4):
        x = -5 + 17.5 * k
        parts.append(geo.box("ci_relay", (15, 15.5, 19), (x, y - 13.6, 26), lib["cap_blue"], radius=0.6))
        parts.append(geo.box("ci_relay_term", (14, 9, 10), (x, y - 10.3, 0), lib["pcb_green"], radius=0.4))
        parts.append(geo.box("ci_relay_led", (2, 1.4, 1.2), (x, y - 6.4, 40), lib["status_green"]))
        parts.append(geo.box("ci_relay_opto", (6, 3, 4.5), (x, y - 7.3, 11), lib["chip"], radius=0.2))
    # TCA9548A (multiplexor I2C) y reductor de 5 V con su bobina.
    parts += [
        geo.box("ci_mux_pcb", (21, 1.6, 30), (-62, y - 5, -40), lib["pcb_blue"], radius=0.3),
        geo.box("ci_mux_chip", (7, 1.4, 8), (-62, y - 6.5, -40), lib["chip"], radius=0.2),
        geo.box("ci_buck_pcb", (43, 1.6, 21), (-15, y - 5, -44), lib["pcb_blue"], radius=0.3),
        geo.cylinder("ci_buck_coil", 12, 7, (-22, y - 9.5, -44), lib["chip"], 20, rot=(90, 0, 0)),
        geo.cylinder("ci_buck_cap", 8, 10, (-5, y - 10.5, -44), lib["alu_raw"], 16, rot=(90, 0, 0)),
    ]
    # Fuente de 12 V 5 A (carcasa perforada) y bornera de entrada.
    parts.append(geo.box("ci_psu", (58, 30, 34), (52, y - 16, -40), lib["alu_raw"], radius=1.2))
    parts.append(geo.box("ci_psu_term", (40, 8, 9), (52, y - 34, -30), lib["chip"], radius=0.5))
    # Parte trasera del LCD2004 con su adaptador PCF8574.
    parts += [
        geo.box("ci_lcd_pcb", (98, 1.6, 60), (0, -d / 2 + 15, -6), lib["pcb_green"], radius=0.4),
        geo.box("ci_lcd_backpack", (42, 6, 19), (-8, -d / 2 + 19, -22), lib["pcb_black"], radius=0.3),
    ]
    # Cableado interno: señal de relés, I2C y alimentación.
    wires = [
        ([(-62, y - 9, 40), (-40, y - 22, 52), (0, y - 20, 50), (20, y - 8, 46)], "cap_red"),
        ([(-50, y - 9, 36), (-30, y - 26, 20), (-20, -d / 2 + 22, 0), (-8, -d / 2 + 23, -14)], "cap_blue"),
        ([(-62, y - 9, -26), (-62, y - 14, -18), (-62, y - 12, -14)], "chip"),
        ([(30, y - 33, -32), (10, y - 26, -36), (-15, y - 10, -38)], "cap_red"),
        ([(-15, y - 10, -50), (-40, y - 18, -52), (-62, y - 10, -16)], "chip"),
    ]
    for pts, m in wires:
        parts.append(geo.sweep("ci_wire", pts, 1.6, lib[m], kind="BEZIER"))
    for obj in parts:
        obj.parent = box
    return parts


def lcd_overlay(lib, crop, box, coll, states=("P", "L", "-"), readings=None, tag=""):
    """Las cuatro filas del LCD2004 de una especie, hijas de la caja y en la colección del cultivo."""
    d = spec.CONTROL_BOX["d"]
    font = mono_font()
    out = []
    for row, line in enumerate(spec.lcd_rows(crop, states, readings=readings)):
        body = line.replace("\u25b2", "*")
        obj = geo.text(
            "lcd{}_{}_{}".format(tag, crop.lower(), row),
            body,
            4.6,
            (-37.5, -d / 2 - 4.9, 4.2 - row * 6.6),
            (90, 0, 0),
            lib["lcd_text"],
            font=font,
            align="LEFT",
        )
        for c in list(obj.users_collection):
            c.objects.unlink(obj)
        coll.objects.link(obj)
        obj.parent = box
        out.append(obj)
    return out


# --- Sensores ------------------------------------------------------------------


def bme_shield(lib, loc, rot=(0, 0, 0)):
    """Abrigo meteorológico de platos para el BME280; brazo hacia +Y local."""
    parts = []
    for k in range(6):
        z = k * 10
        parts.append(
            geo.lathe(
                "shield_plate",
                [(0, z + 6), (40, z), (40, z + 1.6), (14 if k < 5 else 0, z + 7.6)],
                lib["white_plastic"],
                40,
                closed=True,
            )
        )
    for a in (0, 120, 240):
        x, y = 30 * math.cos(math.radians(a)), 30 * math.sin(math.radians(a))
        parts.append(geo.rod_between("shield_post", 4, (x, y, -4), (x, y, 60), lib["white_plastic"], 8))
    parts.append(geo.box("shield_arm", (12, 70, 8), (0, 50, 30), lib["white_plastic"], radius=2))
    return group("BME280Shield", parts, loc, rot)


def bh1750(lib, loc, rot=(0, 0, 0)):
    parts = [
        geo.box("bh_case", (34, 24, 12), (0, 0, 6), lib["abs"], radius=2),
        geo.lathe("bh_dome", [(0, 20), (7, 17), (8, 12), (0, 12)], lib["glass"], 24, closed=True),
        geo.box("bh_pcb", (16, 12, 1.2), (0, 0, 12.6), lib["pcb_blue"]),
    ]
    return group("BH1750", parts, loc, rot)


def ph_probe(lib, top, depth=140):
    x, y, z = top
    return [
        geo.cylinder("ph_cap", 16, 26, (x, y, z + 13), lib["epoxy"], 24),
        geo.cylinder("ph_body", 12, depth, (x, y, z - depth / 2), lib["epoxy"], 24),
        geo.lathe(
            "ph_bulb", [(0, -8), (5, -4), (6, 0), (0, 0)], lib["glass"], 20, closed=True, center=(x, y, z - depth)
        ),
        geo.cylinder("ph_grommet", 22, 4, (x, y, z + 1), lib["rubber"], 24),
    ]


def tds_probe(lib, top, depth=80):
    x, y, z = top
    return [
        geo.cylinder("tds_cap", 14, 20, (x, y, z + 10), lib["chip"], 20),
        geo.cylinder("tds_body", 12, depth, (x, y, z - depth / 2), lib["chip"], 20),
        geo.cylinder("tds_pin", 2, 12, (x - 3, y, z - depth - 5), lib["alu_raw"], 8),
        geo.cylinder("tds_pin", 2, 12, (x + 3, y, z - depth - 5), lib["alu_raw"], 8),
        geo.cylinder("tds_grommet", 20, 4, (x, y, z + 1), lib["rubber"], 24),
    ]


def soil_probe(lib, loc, rot=(0, 0, 0)):
    parts = [
        geo.box("soil_pcb", (23, 1.6, 98), (0, 0, 0), lib["pcb_black"], radius=0.4),
        geo.box("soil_conn", (12, 7, 8), (0, -2, 46), lib["white_plastic"], radius=0.6),
        geo.text("soil_txt", "v1.2", 3.2, (0, -0.9, 30), (90, 0, 0), lib["white_ink"]),
    ]
    return group("SoilProbe", parts, loc, rot)


# --- Hidráulica ----------------------------------------------------------------


def submersible_pump(lib, loc):
    parts = [
        geo.box("pump_body", (80, 60, 62), (0, 0, 31), lib["chip"], radius=8),
        geo.cylinder("pump_outlet", 16, 40, (20, 0, 80), lib["chip"], 20),
    ]
    # Rodete dentro de la carcasa (solo se ve en rayos X): cubo y seis álabes curvos sobre el eje Z.
    rotor = bpy.data.objects.new("pump_rotor", None)
    geo.link(rotor)
    rotor.location = geo.v3((20, 0, 30))
    blades = [geo.cylinder("pump_hub", 12, 16, (0, 0, 0), lib["white_plastic"], 20)]
    for k in range(6):
        blade = geo.box("pump_blade", (16, 1.6, 14), (0, 0, 0), lib["white_plastic"], radius=0.4)
        blade.data.transform(Matrix.Translation((geo.m(13), 0, 0)))
        blade.rotation_euler = (0, 0, math.radians(60 * k))
        blades.append(blade)
    for blade in blades:
        blade.parent = rotor
    parts.append(rotor)
    return group("Pump", parts, loc)


def air_pump(lib, loc, rot=(0, 0, 0)):
    parts = [
        geo.box("air_body", (170, 100, 75), (0, 0, 37.5), lib["white_plastic"], radius=14),
        geo.box("air_feet", (150, 80, 6), (0, 0, 3), lib["rubber"], radius=2),
        geo.cylinder("air_out", 6, 14, (60, -54, 40), lib["white_plastic"], 12, rot=(90, 0, 0)),
        geo.cylinder("air_out", 6, 14, (75, -54, 40), lib["white_plastic"], 12, rot=(90, 0, 0)),
        geo.text("air_txt", "AIR 6 L/min", 9, (-20, -50.5, 44), (90, 0, 0), lib["ink"]),
    ]
    return group("AirPump", parts, loc, rot)


def air_stone(lib, loc, length=300):
    return geo.cylinder("air_stone", 25, length, loc, lib["air_stone"], 24, rot=(0, 90, 0))


def humidifier(lib, loc):
    parts = [
        geo.lathe("hum_body", [(0, 0), (74, 0), (78, 6), (66, 150), (60, 200), (0, 206)], lib["white_plastic"], 48),
        geo.lathe("hum_band", [(70.5, 40), (73.5, 40), (69, 110), (66, 110)], lib["bottle"], 48, closed=True),
        geo.cylinder("hum_nozzle", 34, 28, (0, 0, 214), lib["white_plastic"], 32, d2=26),
        geo.cylinder("hum_led", 6, 2, (0, -72.5, 22), lib["status_green"], 12, rot=(90, 0, 0)),
    ]
    return group("Humidifier", parts, loc)


def bottle(lib, name, loc, cap, label):
    x, y, z = loc
    parts = [
        geo.lathe(
            name, [(0, 0), (40, 0), (42, 6), (42, 150), (30, 185), (15, 195), (15, 205), (0, 205)], lib["bottle"], 40
        ),
        geo.cylinder(name + "_cap", 34, 22, (0, 0, 214), lib[cap], 32),
        geo.lathe(name + "_label", [(42.6, 40), (42.6, 120)], lib["label"], 40),
        geo.text(name + "_txt", label, 13, (0, -43.4, 80), (90, 0, 0), lib["ink"]),
    ]
    return group(name, parts, (x, y, z))


def doser_unit(lib, loc, rot=(0, 0, 0)):
    """Dos bombas peristálticas sobre una caja; cabezales hacia -Y local."""
    parts = [geo.box("dose_body", (150, 90, 110), (0, 0, 55), lib["chip"], radius=6)]
    for k, x in enumerate((-36, 36)):
        parts.append(geo.cylinder("dose_head", 48, 10, (x, -48, 62), lib["fan"], 32, rot=(90, 0, 0)))
        parts.append(geo.cylinder("dose_cover", 42, 22, (x, -63, 62), lib["glass"], 32, rot=(90, 0, 0)))
        for r in range(3):
            a = math.radians(120 * r + 15)
            parts.append(
                geo.cylinder(
                    "dose_roller",
                    9,
                    14,
                    (x + 11 * math.cos(a), -60, 62 + 11 * math.sin(a)),
                    lib["white_plastic"],
                    12,
                    rot=(90, 0, 0),
                )
            )
        parts.append(geo.text("dose_txt", ("pH-", "NUTRI")[k], 7, (x, -45.6, 28), (90, 0, 0), lib["white_ink"]))
    return group("Dosers", parts, loc, rot)


def dosing_station(lib, loc, target, rot_z=0):
    """Dosificadoras + botellas de pH− y nutrientes + mangueras al depósito (target en mm)."""
    x, y, z = loc
    unit = doser_unit(lib, (x, y, z), (0, 0, rot_z))
    b1 = bottle(lib, "bottle_ph", (x - 40, y + 110, z), "cap_red", "pH-")
    b2 = bottle(lib, "bottle_nutri", (x + 55, y + 110, z), "cap_blue", "A+B")
    hoses = []
    for k, (bx, hx) in enumerate(((x - 40, x - 36), (x + 55, x + 36))):
        hoses.append(
            geo.sweep(
                "dose_hose_in",
                [(bx, y + 110, z + 225), (bx, y + 70, z + 260), (hx, y - 20, z + 140), (hx, y - 70, z + 86)],
                4,
                lib["silicone"],
                kind="BEZIER",
            )
        )
        tx, ty, tz = target
        hoses.append(
            geo.sweep(
                "dose_hose_out",
                [
                    (hx, y - 70, z + 40),
                    (hx, y - 120, z + 30),
                    ((hx + tx) / 2, (y + ty) / 2 - 40, max(tz, z) + 90),
                    (tx + 12 * k, ty, tz + 8),
                ],
                4,
                lib["silicone"],
                kind="BEZIER",
            )
        )
    return [unit, b1, b2] + hoses


def cable(lib, points, d=5):
    return geo.sweep("cable", points, d, lib["rubber"], kind="BEZIER")
