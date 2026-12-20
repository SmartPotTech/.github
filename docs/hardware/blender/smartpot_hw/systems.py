"""The four SmartPot growing systems, built from spec.py."""

import math
import random

import bpy
from mathutils import Matrix, Vector

from . import equipment as eq
from . import geo, plants, spec

P = spec.PROFILE


class Build:
    """Colecciones del sistema y datos para las cámaras."""

    def __init__(self, system):
        self.system = system
        self.root = geo.collection(system["code"])
        self.structure = geo.collection(system["code"] + "_Structure", self.root)
        self.hydraulics = geo.collection(system["code"] + "_Hydraulics", self.root)
        self.electronics = geo.collection(system["code"] + "_Electronics", self.root)
        self.internals = geo.collection(system["code"] + "_Internals", self.root)
        self.plants = {}
        self.hero = {"yaw": 32, "elev": 11, "lens": 50}
        self.details = []
        self.box = None
        self.lib = None

    def add_plants(self, crop, slots, plib, scale=1.0, count=3, **kwargs):
        """Crea variantes de la especie y las instancia en cada matriz de slots."""
        coll = geo.collection("{}_Plants_{}".format(self.system["code"], crop), self.root)
        self.plants[crop] = coll
        geo.use(coll)
        sources = plants.variants(crop, plib, count, scale, **kwargs)
        rng = random.Random(len(slots) * 31 + len(crop))
        for k, matrix in enumerate(slots):
            src = sources[k % len(sources)]
            obj = src.copy()
            obj.name = "{}_{:02d}".format(crop.lower(), k)
            coll.objects.link(obj)
            s = rng.uniform(0.92, 1.06)
            obj.matrix_world = matrix @ Matrix.Rotation(rng.uniform(0, math.tau), 4, "Z") @ Matrix.Scale(s, 4)
        for src in sources:
            bpy.data.objects.remove(src)
        if self.box is not None:
            eq.lcd_overlay(self.lib, crop, self.box, coll)
        return coll


def _mm(x, y, z):
    return Matrix.Translation((geo.m(x), geo.m(y), geo.m(z)))


def _cup_instances(cup, positions, coll):
    for k, (x, y, z) in enumerate(positions):
        geo.instance(cup, "NetCup_{:02d}".format(k), (x, y, z), coll=coll)


def _sensors_in_tank(b, lib, ph_top, tds_top, box_gland):
    geo.use(b.electronics)
    for obj in eq.ph_probe(lib, ph_top) + eq.tds_probe(lib, tds_top):
        if obj.name.startswith(("ph_body", "ph_bulb", "tds_body", "tds_pin")):
            geo.mark_internal(obj, b.internals)
    for top in (ph_top, tds_top):
        x, y, z = top
        gx, gy, gz = box_gland
        eq.cable(
            lib,
            [
                (x, y, z + 26),
                (x, y, z + 70),
                ((x + gx) / 2, (y + gy) / 2, (z + gz) / 2 + 60),
                (gx, gy, gz - 60),
                (gx, gy, gz),
            ],
            4.5,
        )


# --- SP-POT ----------------------------------------------------------------------


def build_pot(lib, plib):
    s = spec.POT
    b = Build(s)
    b.lib = lib
    t, p, f = s["tank"], s["pot"], s["frame"]
    lid_top = spec.tank_top(s)

    geo.use(b.structure)
    eq.rect_tank("pot_tank", (t["x"], t["y"], t["z"]), (0, 0), lib["hdpe"], t["wall"], t["radius"])
    eq.lid("pot_tank_lid", (t["x"] + 10, t["y"] + 10, t["lid"]), (0, 0, t["z"] + t["lid"] / 2), lib["hdpe_lid"])
    rb, rt, h, lip = p["base_d"] / 2, p["top_d"] / 2, p["h"], p["lip"]
    geo.lathe(
        "pot",
        [(0, 0), (rb, 0), (rt, h - lip), (rt + 8, h - lip), (rt + 8, h), (rt - 3, h), (rb - 3, 4), (0, 4)],
        lib["terracotta"],
        72,
        closed=True,
        center=(p["x"], p["y"], lid_top),
    )
    fill_z = h - p["fill_below_rim"]
    r_fill = rb + (rt - rb) * fill_z / (h - lip) - 4
    geo.lathe(
        "pot_substrate",
        [(0, fill_z + 6), (r_fill * 0.6, fill_z + 4), (r_fill, fill_z), (r_fill, fill_z - 20), (0, fill_z - 20)],
        lib["coco"],
        64,
        closed=True,
        center=(p["x"], p["y"], lid_top),
    )
    x, y0, y1, top = f["x"], f["front_y"], f["y"], f["h"]
    for sx in (-x, x):
        geo.extrusion("pot_foot", (sx, y0 - 20, P / 2), (sx, y1 + 10, P / 2), lib["alu"])
        geo.extrusion("pot_upright", (sx, y1, P), (sx, y1, top), lib["alu"])
        geo.extrusion("pot_arm", (sx, y0, top + P / 2), (sx, y1 + 10, top + P / 2), lib["alu"])
    geo.extrusion("pot_top_back", (-x + 10, y1, top + P / 2), (x - 10, y1, top + P / 2), lib["alu"])
    geo.extrusion("pot_top_light", (-x + 10, 0, top + P / 2), (x - 10, 0, top + P / 2), lib["alu"])
    geo.extrusion("pot_mid", (-x + 10, y1, f["mid_z"]), (x - 10, y1, f["mid_z"]), lib["alu"])

    # Tutor: aros a la altura en que las patas tienen ese radio.
    cage = s["cage"]
    for z_ring in [z for _, z in cage["rings"]]:
        r = cage["foot_r"] + (cage["top_r"] - cage["foot_r"]) * (z_ring - cage["foot_z"]) / (
            cage["top_z"] - cage["foot_z"]
        )
        geo.lathe(
            "cage_ring",
            [(r + 2 * math.cos(a / 8 * math.tau), z_ring + 2 * math.sin(a / 8 * math.tau)) for a in range(8)],
            lib["steel"],
            64,
            closed=True,
            center=(p["x"], p["y"], 0),
        )
    for k in range(4):
        a = math.radians(45 + 90 * k)
        c, sn = math.cos(a), math.sin(a)
        geo.rod_between(
            "cage_leg",
            4,
            (p["x"] + cage["foot_r"] * c, cage["foot_r"] * sn, cage["foot_z"]),
            (p["x"] + cage["top_r"] * c, cage["top_r"] * sn, cage["top_z"]),
            lib["steel"],
            10,
        )

    geo.use(b.hydraulics)
    pump = eq.submersible_pump(lib, (150, 100, t["wall"]))
    for child in pump.children_recursive:
        geo.mark_internal(child, b.internals)
    geo.mark_internal(pump, b.internals)
    hose_up = geo.sweep("pot_hose_in", [(170, 100, 84), (170, 120, 200), (170, 120, lid_top)], 13, lib["hose"])
    geo.mark_internal(hose_up, b.internals)
    geo.cylinder("pot_bulkhead", 26, 8, (170, 120, lid_top + 4), lib["rubber"], 24)
    hub = (95, 35, 655)
    geo.sweep("pot_hose", [(170, 120, lid_top), (170, 120, 540), (150, 90, 650), hub], 13, lib["hose"], kind="BEZIER")
    geo.cylinder("pot_drip_hub", 22, 18, hub, lib["chip"], 20)
    for k in range(4):
        a = math.radians(30 + 90 * k)
        sx, sy = p["x"] + 85 * math.cos(a), p["y"] + 85 * math.sin(a)
        sz = lid_top + fill_z
        geo.rod_between("drip_stake", 5, (sx, sy, sz - 40), (sx, sy, sz + 18), lib["chip"], 8)
        geo.sweep(
            "drip_line",
            [hub, (hub[0] - 20, hub[1] + 10 * k - 15, hub[2] + 20), (sx, sy, sz + 70), (sx, sy, sz + 18)],
            4,
            lib["hose"],
            kind="BEZIER",
        )
    drain = geo.cylinder("pot_drain", 25, 40, (p["x"], p["y"], lid_top - 10), lib["pvc_grey"], 24)
    geo.mark_internal(drain, b.internals)

    geo.use(b.electronics)
    eq.led_bar(lib, s["light"]["len"], (0, 0, s["light"]["z"]), hang=top - s["light"]["z"] - spec.LED_BAR["h"])
    box_center = (x + P / 2 + spec.CONTROL_BOX["d"] / 2 + 2, y1, 1150)
    b.box = eq.control_box(lib, box_center, (0, 0, 90))
    eq.control_internals(lib, b.box)
    gland = (box_center[0] - 4, y1 - 20, 1150 - spec.CONTROL_BOX["h"] / 2 - 18)
    _sensors_in_tank(b, lib, (195, -130, lid_top), (195, -70, lid_top), gland)
    eq.soil_probe(lib, (p["x"] - 105, -45, lid_top + fill_z + 4), (0, 0, -25))
    eq.cable(
        lib, [(p["x"] - 105, -45, lid_top + fill_z + 54), (p["x"] - 150, -20, 760), (x - 30, y1 - 40, 1050), gland], 4.5
    )
    eq.bme_shield(lib, (x, y1 - 75, 1280))
    eq.bh1750(lib, (x, y1 - P / 2 - 12, 1420), (90, 0, 0))
    eq.clip_fan(lib, (-x - 31, y1 + 18, 1350), (0, 0, -120))
    eq.humidifier(lib, (-x - 160, -40, 0))
    eq.dosing_station(lib, (430, -70, 0), (215, 10, lid_top))
    eq.cable(lib, [(225, 0, s["light"]["z"] + 12), (260, 0, 1840), (x, y1 - 30, 1750), gland], 4.5)

    base = _mm(p["x"], p["y"], lid_top + fill_z + 2)
    b.add_plants("TOMATO", [base], plib, scale=0.92, count=1)
    b.add_plants("PEPPER", [base], plib, scale=1.0, count=1)
    b.hero = {"yaw": 34, "elev": 10, "lens": 50}
    b.details = [{"name": "drip", "target": (p["x"] + 60, 0, 640), "distance": 1100, "yaw": 40, "elev": 24, "lens": 70}]
    return b


# --- SP-NFT ----------------------------------------------------------------------


def build_nft(lib, plib):
    s = spec.NFT
    b = Build(s)
    b.lib = lib
    f, tube, tk = s["frame"], s["tube"], s["tank"]
    x, y, top = f["x"], f["y"], f["h"]
    half = tube["len"] / 2
    slope = tube["slope"]

    geo.use(b.structure)
    for sx in (-x, x):
        geo.extrusion("nft_foot", (sx, -y - 20, P / 2), (sx, y + 20, P / 2), lib["alu"])
        for sy in (-y, y):
            geo.extrusion("nft_upright", (sx, sy, P), (sx, sy, top), lib["alu"])
        geo.extrusion("nft_top_cross", (sx, -y + 10, top + P / 2), (sx, y - 10, top + P / 2), lib["alu"])
    for sy in (-y, y):
        geo.extrusion("nft_top_rail", (-x - 10, sy, top + P / 2), (x + 10, sy, top + P / 2), lib["alu"])
    geo.extrusion("nft_top_light", (-x + 10, 0, top + P / 2), (x - 10, 0, top + P / 2), lib["alu"])
    tiers = s["tiers"]
    for i, zc in enumerate(tiers):
        zb = zc - 90
        for sx in (-x, x):
            geo.extrusion("nft_cross", (sx, -y + 10, zb), (sx, y - 10, zb), lib["alu"])
        for sy in (-y, y):
            geo.extrusion("nft_rail", (-x + 10, sy, zb), (x - 10, sy, zb), lib["alu"])
        if i:
            geo.extrusion("nft_light_rail", (-x + 10, 0, zb), (x - 10, 0, zb), lib["alu"])
        for ty in s["tube_y"]:
            for sx in (-x, x):
                eq.saddle("nft_saddle", tube["d"], 25 + slope * sx, (sx, ty, zb + P / 2), lib["pvc_grey"])
            z0, z1 = zc - slope * half, zc + slope * half
            geo.pipe_between("nft_tube", tube["d"], tube["wall"], (-half, ty, z0), (half, ty, z1), lib["pvc"], 64)
            for sx, zz in ((-1, z0), (1, z1)):
                geo.rod_between(
                    "nft_cap",
                    tube["cap_d"],
                    (sx * (half - 8), ty, zz),
                    (sx * (half + tube["cap_len"]), ty, zz),
                    lib["pvc"],
                    64,
                )
    tank_x0 = tk["cx"] - tk["x"] / 2
    eq.rect_tank("nft_tank", (tk["x"], tk["y"], tk["z"]), (tk["cx"], 0), lib["hdpe"], tk["wall"], tk["radius"])
    eq.lid(
        "nft_tank_lid", (tk["x"] + 10, tk["y"] + 10, tk["lid"]), (tk["cx"], 0, tk["z"] + tk["lid"] / 2), lib["hdpe_lid"]
    )
    lid_top = spec.tank_top(s)

    cup = eq.net_cup(lib, "clay")
    positions = []
    for zc in tiers:
        for ty in s["tube_y"]:
            for hx in s["holes_x"]:
                positions.append((hx, ty, zc + slope * hx + tube["d"] / 2 - spec.NET_CUP["h"] + 3))
    _cup_instances(cup, positions, b.structure)
    bpy.data.objects.remove(cup)

    geo.use(b.hydraulics)
    pump = eq.submersible_pump(lib, (-150, 110, tk["wall"]))
    for child in list(pump.children_recursive) + [pump]:
        geo.mark_internal(child, b.internals)
    geo.mark_internal(geo.sweep("nft_feed_in", [(-130, 110, 84), (-130, 150, lid_top)], 16, lib["hose"]), b.internals)
    rx = s["riser_x"]
    geo.sweep(
        "nft_feed",
        [
            (-130, 150, lid_top),
            (-130, 150, lid_top + 22),
            (60, 150, lid_top + 22),
            (120, 150, 150),
            (rx - 60, 150, 150),
            (rx, 60, 170),
            (rx, 0, 220),
        ],
        16,
        lib["hose"],
        kind="BEZIER",
    )
    geo.rod_between("nft_riser", 25, (rx, 0, 210), (rx, 0, tiers[-1] + 60), lib["hose"], 20)
    for zc in tiers:
        geo.rod_between("nft_manifold", 16, (rx, -110, zc + 60), (rx, 110, zc + 60), lib["hose"], 16)
        for ty in s["tube_y"]:
            geo.box("nft_valve", (14, 30, 8), (rx, ty * 0.55, zc + 72), lib["cap_blue"], radius=2)
            zin = zc + slope * half + tube["cap_d"] / 2
            geo.cylinder("nft_inlet", 18, 22, (half + 22, ty, zin + 8), lib["chip"], 16)
            geo.sweep(
                "nft_inlet_hose",
                [(rx, ty, zc + 60), (rx, ty, zc + 100), (half + 22, ty, zin + 70), (half + 22, ty, zin + 19)],
                10,
                lib["hose"],
                kind="BEZIER",
            )
            zout = zc - slope * half - tube["cap_d"] / 2
            geo.rod_between(
                "nft_outlet", 32, (-half - 22, ty, zout + 6), (-half - 22, ty, zout - 30), lib["pvc_grey"], 24
            )
            geo.sweep(
                "nft_return_hose",
                [
                    (-half - 22, ty, zout - 30),
                    (-half - 22, ty, zout - 70),
                    (s["return_x"], ty * 0.3, zout - 80),
                    (s["return_x"], 0, zout - 110),
                ],
                28,
                lib["pvc_grey"],
                kind="BEZIER",
            )
    geo.rod_between("nft_return", 40, (s["return_x"], 0, tiers[-1] - 120), (s["return_x"], 0, 140), lib["pvc_grey"], 24)
    geo.sweep(
        "nft_return_foot",
        [(s["return_x"], 0, 140), (s["return_x"], 0, 110), (s["return_x"] + 40, 0, 110), (tank_x0 + 8, 0, 110)],
        40,
        lib["pvc_grey"],
        kind="BEZIER",
    )
    geo.cylinder("nft_bulkhead", 58, 10, (tank_x0 - 2, 0, 110), lib["rubber"], 32, rot=(0, 90, 0))

    geo.use(b.electronics)
    for i, zc in enumerate(tiers):
        rail_z = (tiers[i + 1] - 90 - P / 2) if i + 1 < len(tiers) else top
        hang = 30
        eq.led_bar(lib, s["light"]["len"], (0, 0, rail_z - hang - spec.LED_BAR["h"]), hang=hang)
    box_center = (x, -y - P / 2 - spec.CONTROL_BOX["d"] / 2 - 2, 1050)
    b.box = eq.control_box(lib, box_center)
    eq.control_internals(lib, b.box)
    gland = (x - 20, box_center[1] + 4, 1050 - spec.CONTROL_BOX["h"] / 2 - 18)
    _sensors_in_tank(b, lib, (-500, -150, lid_top), (-440, -150, lid_top), gland)
    eq.bme_shield(lib, (-x, -y - 85, 640))
    eq.bh1750(lib, (300, -y, tiers[1] - 80))
    eq.clip_fan(lib, (-x - 36, -y, 1250))
    eq.humidifier(lib, (560, 60, 0))
    eq.dosing_station(lib, (300, -80, 0), (20, -150, lid_top))
    for i, zc in enumerate(tiers):
        rail_z = (tiers[i + 1] - 90 - P / 2) if i + 1 < len(tiers) else top
        eq.cable(
            lib,
            [
                (s["light"]["len"] / 2 + 6, 0, rail_z - 36),
                (x - 30, -40, rail_z - 20),
                (x - 15, -y - 20, rail_z - 60),
                (x - 15, -y - 30, 1250),
                (x - 20, box_center[1] + 4, 1125),
            ],
            4,
        )

    lettuce_slots = [_mm(px, py, pz + spec.NET_CUP["h"] - 6) for px, py, pz in positions]
    b.add_plants("LETTUCE", lettuce_slots, plib, 0.9)
    b.add_plants("SPINACH", lettuce_slots, plib, 0.95)
    b.add_plants("BASIL", lettuce_slots, plib, 0.9)
    b.hero = {"yaw": 30, "elev": 8, "lens": 50}
    b.details = [
        {"name": "channel", "target": (330, 0, tiers[1] + 90), "distance": 1250, "yaw": 26, "elev": 20, "lens": 70}
    ]
    return b


# --- SP-TWR ----------------------------------------------------------------------


def _pocket_axis(angle_deg, tilt_deg):
    a, t = math.radians(angle_deg), math.radians(tilt_deg)
    return Vector((math.cos(t) * math.cos(a), math.cos(t) * math.sin(a), math.sin(t)))


def build_tower(lib, plib):
    s = spec.TOWER
    b = Build(s)
    b.lib = lib
    tk, col, pk, poles = s["tank"], s["column"], s["pockets"], s["poles"]
    lid_top = spec.tank_top(s)

    geo.use(b.structure)
    eq.round_tank("tower_tank", tk["d"], tk["z"], tk["wall"], lib["hdpe"])
    geo.lathe(
        "tower_lid",
        [
            (col["d"] / 2 + 2, tk["z"]),
            (tk["d"] / 2 + 6, tk["z"]),
            (tk["d"] / 2 + 6, tk["z"] + 8),
            (tk["d"] / 2 - 20, lid_top),
            (col["d"] / 2 + 2, lid_top + 6),
        ],
        lib["hdpe_lid"],
        72,
        closed=True,
    )
    geo.pipe_between("tower_column", col["d"], col["wall"], (0, 0, col["z0"]), (0, 0, col["z1"]), lib["pvc"], 72)
    geo.cylinder("tower_collar", col["d"] + 16, 40, (0, 0, col["z0"] + 26), lib["pvc"], 72)
    geo.lathe(
        "tower_cap",
        [
            (0, col["z1"] + col["cap_h"]),
            (50, col["z1"] + col["cap_h"] - 4),
            (col["d"] / 2 + 6, col["z1"] + 20),
            (col["d"] / 2 + 6, col["z1"] - 20),
            (col["d"] / 2 - 4, col["z1"] - 20),
            (0, col["z1"] + 10),
        ],
        lib["pvc"],
        72,
        closed=True,
    )
    cup = eq.net_cup(lib, "coco")
    slots = []
    for i, zt in enumerate(pk["z"]):
        for k in range(pk["per_tier"]):
            ang = 90 * k + (45 if i % 2 else 0) + 15
            axis = _pocket_axis(ang, pk["tilt"])
            a = Vector((40 * math.cos(math.radians(ang)), 40 * math.sin(math.radians(ang)), zt))
            geo.pipe_between("tower_pocket", pk["d"], 2.5, tuple(a + axis * 20), tuple(a + axis * 150), lib["pvc"], 40)
            cup_obj = geo.instance(
                cup, "NetCup_{}_{}".format(i, k), tuple(a + axis * (150 - spec.NET_CUP["h"] + 3)), coll=b.structure
            )
            cup_obj.rotation_mode = "QUATERNION"
            cup_obj.rotation_quaternion = axis.to_track_quat("Z", "Y")
            mouth = a + axis * 156
            slots.append((mouth, ang))
            if i == 2 and k == 0:
                # Bolsillo del nivel medio que mira a la unidad de control: aquí va el sensor de humedad.
                soil_slot = (mouth, axis)
    bpy.data.objects.remove(cup)
    for k, ang in enumerate(poles["angles"]):
        a = math.radians(ang)
        px, py = poles["r"] * math.cos(a), poles["r"] * math.sin(a)
        geo.extrusion("tower_pole", (px, py, P), (px, py, poles["h"] - P), lib["alu"], roll=ang)
        b2 = math.radians(poles["angles"][(k + 1) % 3])
        qx, qy = poles["r"] * math.cos(b2), poles["r"] * math.sin(b2)
        for z in (P / 2, poles["h"] - P / 2):
            geo.extrusion("tower_ring", (px, py, z), (qx, qy, z), lib["alu"])

    geo.use(b.hydraulics)
    pump = eq.submersible_pump(lib, (-40, -30, tk["wall"]))
    for child in list(pump.children_recursive) + [pump]:
        geo.mark_internal(child, b.internals)
    geo.mark_internal(
        geo.rod_between("tower_riser", 21, (-20, -30, 84), (0, 0, col["z1"] - 10), lib["hose"], 16), b.internals
    )
    geo.mark_internal(
        geo.lathe(
            "tower_spray",
            [(0, col["z1"] - 10), (30, col["z1"] - 24), (30, col["z1"] - 30), (0, col["z1"] - 30)],
            lib["chip"],
            24,
            closed=True,
        ),
        b.internals,
    )

    geo.use(b.electronics)
    light = s["light"]
    for ang in poles["angles"]:
        a = math.radians(ang)
        r = poles["r"] - P / 2 - spec.LED_BAR["h"] - 2
        eq.led_bar(
            lib,
            light["z1"] - light["z0"],
            (r * math.cos(a), r * math.sin(a), (light["z0"] + light["z1"]) / 2),
            (0, -90, ang + 180),
        )
    pr = poles["r"]
    box_center = (pr + P / 2 + spec.CONTROL_BOX["d"] / 2 + 2, 0, 1150)
    b.box = eq.control_box(lib, box_center, (0, 0, 90))
    eq.control_internals(lib, b.box)
    gland = (box_center[0] - 4, -20, 1150 - spec.CONTROL_BOX["h"] / 2 - 18)
    _sensors_in_tank(b, lib, (150, -170, lid_top - 8), (205, -120, lid_top - 10), gland)
    # Sensor capacitivo clavado en la fibra de coco, siguiendo el eje del bolsillo (la mitad queda enterrada).
    mouth, axis = soil_slot
    tilt = axis.to_track_quat("Z", "Y").to_euler()
    eq.soil_probe(lib, tuple(mouth - axis * 25), tuple(math.degrees(v) for v in tilt))
    probe_top = mouth + axis * 30
    eq.cable(
        lib,
        [
            tuple(probe_top),
            tuple(probe_top + Vector((60, -10, -20))),
            (pr - 40, -10, 1100),
            (box_center[0] - 60, -20, 1040),
            gland,
        ],
        4.5,
    )
    eq.bme_shield(lib, (pr, -85, 860))
    eq.bh1750(lib, (pr - P / 2 - 17, 0, 1640))
    a = math.radians(240)
    eq.clip_fan(lib, (pr * math.cos(a) - 18, pr * math.sin(a) - 31, 1400), (0, 0, -30))
    eq.humidifier(lib, (-560, 220, 0))
    eq.dosing_station(lib, (700, -470, 0), (185, -150, lid_top), rot_z=25)
    for ang in poles["angles"]:
        if ang == 0:
            continue
        a = math.radians(ang)
        eq.cable(
            lib,
            [
                (pr * math.cos(a), pr * math.sin(a), light["z1"] + 10),
                (pr * math.cos(a) * 0.98, pr * math.sin(a) * 0.98, poles["h"] - 30),
                (pr - 20, 0, poles["h"] - 30),
                (pr + 30, 0, 1300),
                (box_center[0] - 4, 20, 1060),
            ],
            4,
        )

    lettuce_slots, berry_slots = [], []
    tilt = 25
    for mouth, ang in slots:
        rot = Matrix.Rotation(math.radians(ang - 90), 4, "Z") @ Matrix.Rotation(math.radians(-tilt), 4, "X")
        base = _mm(*mouth) @ rot
        lettuce_slots.append(base)
        berry_slots.append(base)
    down = (0.0, math.sin(math.radians(tilt)), -math.cos(math.radians(tilt)))
    coll = b.add_plants("STRAWBERRY", berry_slots, plib, 1.0, down=down)
    b.add_plants("LETTUCE", lettuce_slots, plib, 0.78)
    b.hero = {"yaw": 28, "elev": 9, "lens": 50}
    b.details = [{"name": "pockets", "target": (60, -60, 1250), "distance": 1200, "yaw": 20, "elev": 8, "lens": 70}]
    _ = coll
    return b


# --- SP-RFT ----------------------------------------------------------------------


def build_raft(lib, plib):
    s = spec.RAFT
    b = Build(s)
    b.lib = lib
    tb, tk, rf, g = s["table"], s["tank"], s["raft"], s["gantry"]
    deck = tb["deck_z"]
    rim = deck + tk["z"]
    water = spec.raft_water_z()

    geo.use(b.structure)
    lx, ly = tb["x"], tb["y"]
    for sx in (-lx, lx):
        for sy in (-ly, ly):
            geo.extrusion("raft_leg", (sx, sy, 0), (sx, sy, deck - tb["deck_t"] - 40), lib["alu"], kind="2040")
    rail_z = deck - tb["deck_t"] - 20
    for sy in (-ly, ly):
        geo.extrusion("raft_rail_x", (-lx - 20, sy, rail_z), (lx + 20, sy, rail_z), lib["alu"], kind="2040", roll=90)
        geo.extrusion(
            "raft_shelf_x", (-lx + 10, sy, tb["shelf_z"] - P / 2), (lx - 10, sy, tb["shelf_z"] - P / 2), lib["alu"]
        )
    for sx in (-lx, lx):
        geo.extrusion("raft_rail_y", (sx, -ly + 20, rail_z), (sx, ly - 20, rail_z), lib["alu"], kind="2040", roll=90)
        geo.extrusion(
            "raft_shelf_y", (sx, -ly + 20, tb["shelf_z"] - P / 2), (sx, ly - 20, tb["shelf_z"] - P / 2), lib["alu"]
        )
    geo.box_from(
        "raft_deck",
        (-tk["x"] / 2, -tk["y"] / 2, deck - tb["deck_t"]),
        (tk["x"] / 2, tk["y"] / 2, deck),
        lib["phenolic"],
        radius=2,
    )
    geo.box_from(
        "raft_shelf",
        (-lx + 10, -ly + 10, tb["shelf_z"]),
        (lx - 10, ly - 10, tb["shelf_z"] + 12),
        lib["phenolic"],
        radius=2,
    )
    eq.rect_tank("raft_tank", (tk["x"], tk["y"], tk["z"]), (0, 0), lib["hdpe"], tk["wall"], 30, z0=deck)
    lp = tk["lip"]
    for sy in (-1, 1):
        geo.box(
            "raft_lip",
            (tk["x"] + 2 * lp, lp + tk["wall"], 10),
            (0, sy * (tk["y"] / 2 + lp / 2 - tk["wall"] / 2), rim - 5),
            lib["hdpe"],
            radius=2,
        )
    for sx in (-1, 1):
        geo.box(
            "raft_lip",
            (lp + tk["wall"], tk["y"], 10),
            (sx * (tk["x"] / 2 + lp / 2 - tk["wall"] / 2), 0, rim - 5),
            lib["hdpe"],
            radius=2,
        )
    geo.box_from(
        "raft_water",
        (-tk["x"] / 2 + tk["wall"], -tk["y"] / 2 + tk["wall"], deck + tk["wall"]),
        (tk["x"] / 2 - tk["wall"], tk["y"] / 2 - tk["wall"], water),
        lib["water"],
    )
    raft_bottom = water - 5
    geo.box_from(
        "raft_board",
        (-rf["x"] / 2, -rf["y"] / 2, raft_bottom),
        (rf["x"] / 2, rf["y"] / 2, raft_bottom + rf["t"]),
        lib["foam"],
        radius=3,
    )
    raft_top = raft_bottom + rf["t"]
    cup = eq.net_cup(lib, "clay")
    positions = [(hx, hy, raft_top - spec.NET_CUP["h"] + 3) for hy in rf["holes_y"] for hx in rf["holes_x"]]
    _cup_instances(cup, positions, b.structure)
    bpy.data.objects.remove(cup)

    gx, gy, gh = g["x"], g["y"], g["h"]
    for sx in (-gx, gx):
        geo.extrusion("raft_upright", (sx, gy, 0), (sx, gy, gh), lib["alu"])
        geo.extrusion("raft_arm", (sx, -20, gh + P / 2), (sx, gy + 10, gh + P / 2), lib["alu"])
        geo.box("raft_bracket", (40, 22, 40), (sx - math.copysign(27, sx), gy, rail_z), lib["alu"], radius=1)
    geo.extrusion("raft_top_back", (-gx + 10, gy, gh + P / 2), (gx - 10, gy, gh + P / 2), lib["alu"])
    geo.extrusion("raft_top_light", (-gx + 10, 0, gh + P / 2), (gx - 10, 0, gh + P / 2), lib["alu"])

    geo.use(b.hydraulics)
    pump = eq.air_pump(lib, (250, 0, tb["shelf_z"] + 12))
    for k, y in enumerate((-150, 150)):
        geo.mark_internal(eq.air_stone(lib, (0, y, deck + tk["wall"] + 13)), b.internals)
        geo.mark_internal(
            geo.sweep(
                "air_hose_in",
                [(440, 280, rim - 20), (430, 260, deck + 60), (150, y, deck + 18)],
                5,
                lib["silicone"],
                kind="BEZIER",
            ),
            b.internals,
        )
        geo.sweep(
            "air_hose",
            [
                (310 + 15 * k, -54, tb["shelf_z"] + 52),
                (360, -120, tb["shelf_z"] + 120),
                (lx + 40, -60 + 40 * k, 420),
                (lx + 40, 250 + 10 * k, rim - 60),
                (460 - 10 * k, 300, rim + 12),
                (440, 280, rim - 20),
            ],
            5,
            lib["silicone"],
            kind="BEZIER",
        )
    _ = pump

    geo.use(b.electronics)
    light = s["light"]
    eq.quantum_board(lib, light["w"], light["d"], (0, 0, light["z"]), hang=gh - light["z"] - 18)
    box_center = (gx, gy - P / 2 - spec.CONTROL_BOX["d"] / 2 - 2, 1150)
    b.box = eq.control_box(lib, box_center)
    eq.control_internals(lib, b.box)
    gland = (gx - 20, box_center[1] + 4, 1150 - spec.CONTROL_BOX["h"] / 2 - 18)
    _sensors_in_tank(b, lib, (-440, 230, raft_top), (-385, 230, raft_top), gland)
    eq.bme_shield(lib, (-gx, gy - 80, 1060))
    eq.bh1750(lib, (440, -240, raft_top))
    eq.clip_fan(lib, (-gx - 31, gy + 18, 1250), (0, 0, -120))
    eq.humidifier(lib, (-410, 60, tb["shelf_z"] + 12))
    eq.dosing_station(lib, (-170, -90, tb["shelf_z"] + 12), (-300, tk["y"] / 2 - 10, rim + 10))
    eq.cable(
        lib,
        [
            (0, 0, light["z"] + 60),
            (0, 0, gh - 10),
            (gx - 30, 10, gh - 10),
            (gx - 20, gy - 40, 1300),
            (gx - 20, box_center[1] + 4, 1225),
        ],
        4.5,
    )

    slots = [_mm(px, py, pz + spec.NET_CUP["h"] - 6) for px, py, pz in positions]
    b.add_plants("LETTUCE", slots, plib, 0.82)
    b.add_plants("BASIL", slots, plib, 0.95)
    b.hero = {"yaw": 32, "elev": 12, "lens": 50}
    b.details = [
        {"name": "raft", "target": (0, -40, raft_top + 120), "distance": 1350, "yaw": 22, "elev": 30, "lens": 60}
    ]
    return b


BUILDERS = {"pot": build_pot, "nft": build_nft, "tower": build_tower, "raft": build_raft}
