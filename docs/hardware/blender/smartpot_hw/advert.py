"""Seven-act commercial for each system, in desktop (16:9) and mobile (9:16) formats.

1 hero · 2 sensors in x-ray · 3 into the silicon and exploded view · 4 encrypted data bridge ·
5 the actuators respond · 6 growth time-lapse · 7 reassembly and end card.
"""

import math
import os
import random

import bpy
from mathutils import Matrix, Vector

from . import anim, equipment, fx, geo, mat, spec, stage, video
from .scenes import FPS, _frames_dir, _probe_frames, show

A1, A2, A3, A4, A5, A6, A7, END = spec.AD_ACTS
RELAY_FLAG = ("P", "L", "F", "H")  # relé k → letra del actuador en el LCD (placa física)


# --- Utilidades -------------------------------------------------------------------------


def _mm(vec_m):
    return Vector(vec_m) / geo.MM


def _w(obj, local=(0, 0, 0)):
    """Punto del mundo en mm a partir de un punto local (mm) del objeto."""
    return _mm(obj.matrix_world @ geo.v3(local))


def _named(build, *names):
    out = []
    for coll in (build.structure, build.hydraulics, build.electronics, build.internals):
        for o in coll.all_objects:
            if o.name.split(".")[0] in names and o not in out:
                out.append(o)
    return out


def _yaw_to(point, centre):
    d = Vector(point) - Vector(centre)
    return math.degrees(math.atan2(d.x, -d.y))


def _near(yaw, ref, limit=55.0):
    diff = (yaw - ref + 180.0) % 360.0 - 180.0
    return ref + max(-limit, min(limit, diff))


def _aabb(points):
    lo = Vector((min(p[0] for p in points), min(p[1] for p in points), min(p[2] for p in points)))
    hi = Vector((max(p[0] for p in points), max(p[1] for p in points), max(p[2] for p in points)))
    return lo, hi


def _obj_aabb(objs):
    pts = []
    for o in objs:
        for c in o.bound_box:
            pts.append(_mm(o.matrix_world @ Vector(c)))
    return _aabb(pts)


def _fit(lo, hi, target, yaw, elev, lens, margin):
    cam = stage.camera("_probe", lens)
    d = stage.fit(cam, tuple(target), yaw, elev, Vector(lo), Vector(hi), margin)
    bpy.data.objects.remove(cam)
    return d


def _ease_all(obj, kind="SINE", easing="EASE_IN_OUT"):
    ad = obj.animation_data
    if ad and ad.action:
        for fc in stage._fcurves(ad.action):
            if fc.data_path == "hide_render":
                continue
            for kp in fc.keyframe_points:
                kp.interpolation = kind
                kp.easing = easing


def _hide_between(obj, a, b):
    """Visible fuera de [a, b)."""
    for o in [obj] + list(obj.children_recursive):
        o.hide_render = False
        o.keyframe_insert("hide_render", frame=0)
        o.hide_render = True
        o.keyframe_insert("hide_render", frame=a)
        o.hide_render = False
        o.keyframe_insert("hide_render", frame=b)


# --- Cámaras ------------------------------------------------------------------------------


class Director:
    """Cámaras por toma con un vacío de mira (Track To) y marcadores que las activan."""

    def __init__(self, scene):
        self.scene = scene
        self.shots = []

    def shot(self, name, keys, lens=45, focus=None, fstop=None, kind="SINE", easing="EASE_IN_OUT", fill=False):
        """keys: [(cuadro, objetivo_mm, yaw, elevación, distancia_mm)]; el primer cuadro abre la toma."""
        cam = stage.camera(name, lens)
        aim = bpy.data.objects.new(name + "_aim", None)
        self.scene.collection.objects.link(aim)
        for f, target, yaw, elev, dist in keys:
            stage.aim(cam, target, yaw, elev, dist)
            aim.location = geo.v3(target)
            cam.keyframe_insert("location", frame=f)
            aim.keyframe_insert("location", frame=f)
        cam.rotation_euler = (0, 0, 0)
        con = cam.constraints.new("TRACK_TO")
        con.target = aim
        con.track_axis = "TRACK_NEGATIVE_Z"
        con.up_axis = "UP_Y"
        _ease_all(cam, kind, easing)
        _ease_all(aim, kind, easing)
        if fstop:
            cam.data.dof.use_dof = True
            cam.data.dof.focus_object = focus or aim
            cam.data.dof.aperture_fstop = fstop
        start = keys[0][0]
        marker = self.scene.timeline_markers.new(name, frame=start)
        marker.camera = cam
        self.shots.append((start, cam, fill, max(k[4] for k in keys)))
        return cam

    def finish(self):
        """Luz de relleno suave solidaria a las cámaras macro, encendida solo durante su toma."""
        self.shots.sort(key=lambda s: s[0])
        for i, (start, cam, fill, dist) in enumerate(self.shots):
            if not fill:
                continue
            end = self.shots[i + 1][0] if i + 1 < len(self.shots) else END + 1
            d = dist * geo.MM
            data = bpy.data.lights.new(cam.name + "_fill", "AREA")
            data.size = 0.35 * d
            data.color = (0.92, 0.97, 1.0)
            lamp = bpy.data.objects.new(cam.name + "_fill", data)
            self.scene.collection.objects.link(lamp)
            lamp.parent = cam
            lamp.location = (0.28 * d, 0.22 * d, 0.0)
            power = 34.0 * d * d
            for f, e in ((start - 1, 0.0), (start, power), (end - 1, power), (end, 0.0)):
                data.energy = e
                data.keyframe_insert("energy", frame=max(0, f))
            for fc in stage._fcurves(data.animation_data.action):
                for kp in fc.keyframe_points:
                    kp.interpolation = "CONSTANT"
        self.scene.camera = self.shots[0][1]


# --- Piezas de la historia -------------------------------------------------------------


class Rig:
    """Anclas en mm de las piezas que participan en el comercial."""

    def __init__(self, ctx):
        b = ctx.build
        self.b = b
        bpy.context.view_layer.update()
        box = b.box
        self.box = box
        c = spec.CONTROL_BOX
        self.w, self.h, self.d = c["w"], c["h"], c["d"]
        self.y_in = self.d / 2 - 7
        m = box.matrix_world
        self.box_m = m.copy()
        self.face = (m.to_3x3() @ Vector((0, -1, 0))).normalized()
        self.yaw_box = math.degrees(math.atan2(self.face.x, -self.face.y))
        self.box_c = _mm(m.translation)
        self.esp = self.box_pt(-62, self.y_in - 8, 22)
        self.glands = [self.box_pt(-60 + 40 * k, 4, -self.h / 2 - 22) for k in range(4)]
        self.relays = [self.box_pt(-5 + 17.5 * k, self.y_in - 13.6, 26) for k in range(4)]
        self.terms = [self.box_pt(-5 + 17.5 * k, self.y_in - 15, 0) for k in range(4)]
        self.centre = Vector(ctx.centre)

        def first(*names):
            found = _named(b, *names)
            return found[0] if found else None

        self.ph = first("ph_cap")
        self.ph_bulb = first("ph_bulb")
        self.tds = first("tds_cap")
        self.soil = first("SoilProbe")
        self.bme = first("BME280Shield")
        self.bh = first("BH1750")
        self.fan = first("ClipFan")
        self.pump = first("Pump")
        self.air_pump = first("AirPump")
        self.leds = _named(b, "LEDBar", "LEDPanel")
        self.emitters = [o for g in self.leds for o in g.children if o.name.split(".")[0] in ("led_strip", "qb_pcb")]

    def box_pt(self, x, y, z):
        return _mm(self.box_m @ geo.v3((x, y, z)))

    def emitter_point(self, target):
        """Punto de la superficie emisora de luz más cercano a target (mm)."""
        best, best_d = None, 1e12
        for e in self.emitters:
            lo, hi = _obj_aabb([e])
            p = Vector([min(max(target[i], lo[i]), hi[i]) for i in range(3)])
            dd = (p - Vector(target)).length
            if dd < best_d:
                best, best_d = p, dd
        return best

    def sensors(self):
        """[(clave, ancla_mm, índice de prensaestopas)] de los sensores presentes."""
        out = []
        if self.ph:
            out.append(("ph", _w(self.ph, (0, 0, 13)), 0))
        if self.tds:
            out.append(("tds", _w(self.tds, (0, 0, 10)), 1))
        if self.soil:
            out.append(("soil", _w(self.soil, (0, 0, 50)), 2))
        if self.bh:
            out.append(("light", _w(self.bh, (0, 0, 12)), 3))
        if self.bme:
            out.append(("climate", _w(self.bme, (0, 0, 30)), 3))
        return out

    def pump_point(self):
        if self.pump:
            return _w(self.pump, (20, 0, 30))
        return _w(self.air_pump, (0, 0, 40))


def _route_points(start, gland, end, inside=None):
    """Ruta limpia de una señal: sube o baja del sensor, entra por debajo de la caja y llega al ESP32."""
    s, g = Vector(start), Vector(gland)
    lift = 50 if s.z < g.z else -50
    mid = (s + g) / 2 + Vector((0, 0, 60))
    pts = [s, s + Vector((0, 0, lift)), mid, g - Vector((0, 0, 80)), g, g + Vector((0, 0, 34))]
    if inside is not None:
        pts.append(Vector(inside))
    pts.append(Vector(end))
    return [tuple(p) for p in pts]


def _out_points(term, gland, target):
    t, g, e = Vector(term), Vector(gland), Vector(target)
    lift = 60 if e.z > g.z else -40
    mid = (g + e) / 2 + Vector((0, 0, lift))
    return [tuple(p) for p in (t, g + Vector((0, 0, 30)), g, g - Vector((0, 0, 70)), mid, e)]


class Sight:
    """Elige el ángulo de una toma macro sin piezas opacas entre la cámara y el objetivo."""

    OFFSETS = (0, 15, -15, 30, -30, 45, -45, 60, -60, 80, -80, 110, -110)

    def __init__(self, scene, build, see_through):
        self.scene = scene
        skip = {o.name for o in see_through}
        self.walls = {o.name for o in see_through if "tank" in o.name}
        # Solo bloquean las piezas del sistema; efectos, partículas y estudio no cuentan.
        self.block = {o.name for o in build.root.all_objects if o.name not in skip}

    def blocked(self, target, cam):
        dg = bpy.context.evaluated_depsgraph_get()
        o, c = geo.v3(tuple(target)), geo.v3(tuple(cam))
        direction = c - o
        total = direction.length
        direction.normalize()
        # Se ignoran los primeros 60 mm: el soporte o el cable de la propia pieza no cuentan como obstáculo.
        start = o + direction * geo.m(60)
        for _ in range(24):
            left = total - (start - o).length
            if left <= 0:
                return False
            hit, loc, _n, _i, obj, _m = self.scene.ray_cast(dg, start, direction, distance=left)
            if not hit:
                return False
            if obj.name in self.block:
                return True
            start = loc + direction * geo.m(0.5)
        return False

    def inside(self, target, yaw, elev, dist, frame, closest=150):
        """Distancia para que la cámara quede dentro del depósito si su pared se interpone (toma macro sumergida).

        Si dentro no cabe una toma de al menos closest mm, la cámara se queda fuera, a la distancia pedida.
        """
        self.scene.frame_set(frame)
        try:
            dg = bpy.context.evaluated_depsgraph_get()
            o = geo.v3(tuple(target))
            d = geo.v3(tuple(self._cam(target, yaw, elev, dist))) - o
            d.normalize()
            start = o + d * geo.m(40)
            for _ in range(12):
                left = geo.m(dist) - (start - o).length
                if left <= 0:
                    break
                hit, loc, _n, _i, obj, _m = self.scene.ray_cast(dg, start, d, distance=left)
                if not hit:
                    break
                if obj.name in self.walls:
                    room = (loc - o).length * 1000 - 22
                    return room if room >= closest else dist
                start = loc + d * geo.m(0.5)
            return dist
        finally:
            self.scene.frame_set(1)

    @staticmethod
    def _cam(target, yaw, elev, dist):
        a, e = math.radians(yaw), math.radians(elev)
        return Vector(target) + Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e))) * dist

    def yaw(self, target, yaw, keys, frame, offsets=None):
        """keys: [(desfase_yaw, elevación, distancia)] de la toma; revisa cada clave y el tramo recto entre ellas."""
        self.scene.frame_set(frame)
        try:
            for off in offsets or self.OFFSETS:
                cams = [self._cam(target, yaw + off + dy, e, d) for dy, e, d in keys]
                points = list(cams)
                for c0, c1 in zip(cams, cams[1:]):
                    points += [c0.lerp(c1, t) for t in (0.25, 0.5, 0.75)]
                if not any(self.blocked(target, c) for c in points):
                    return yaw + off
            print("SIGHT blocked at every angle", tuple(round(v) for v in target))
            return yaw
        finally:
            self.scene.frame_set(1)


def _soil_fill(b, lib, cut, coll):
    """Sustrato bajo la capa superior de la maceta, visible como fantasma cuando el corte la atraviesa."""
    s = spec.POT
    p = s["pot"]
    lid_top = spec.tank_top(s)
    rb, rt, h, lip = p["base_d"] / 2, p["top_d"] / 2, p["h"], p["lip"]
    fill_z = h - p["fill_below_rim"]
    r_fill = rb + (rt - rb) * fill_z / (h - lip) - 4
    geo.use(b.structure)
    soil = geo.lathe(
        "pot_soil",
        [(0, 6), (rb - 5, 6), (r_fill - 2, fill_z - 20), (0, fill_z - 20)],
        lib["coco"],
        64,
        closed=True,
        center=(p["x"], p["y"], lid_top),
    )
    geo.use(coll)
    soil["xray"] = 0.0
    soil.material_slots[0].material = fx.ghost_material(
        lib["coco"], cut, color=fx.SIGNAL["nutrient"], edge=0.6, base=0.08, name="fx_soil_ghost"
    )
    return soil


def ghost_water(ctx, cut, coll):
    """Volumen de agua fantasma del depósito (también bajo la balsa); lo usan el comercial y el visor web."""
    b, lib = ctx.build, ctx.lib
    m_wat = fx.ghost_material(
        lib["water_core"], cut, color=fx.SIGNAL["water"], edge=0.3, base=0.035, name="fx_water_ghost"
    )
    water = anim.water_volume(b, m_wat)
    if water is None and ctx.key == "raft":
        t, tb = spec.RAFT["tank"], spec.RAFT["table"]
        geo.use(b.hydraulics)
        water = geo.box(
            "water_volume",
            (t["x"] - 2 * t["wall"] - 4, t["y"] - 2 * t["wall"] - 4, t["water"]),
            (0, 0, tb["deck_z"] + t["wall"] + t["water"] / 2),
            m_wat,
            radius=20,
        )
        geo.use(coll)
    water["xray"] = 0.0
    # La lámina de agua propia de la balsa es un material de transmisión que en EEVEE tapa las raíces: el volumen
    # fantasma la reemplaza.
    for o in _named(b, "raft_water"):
        o.hide_render = True
    bpy.context.view_layer.update()
    return water


def ghost_shells(b, box):
    """Carcasas que se vuelven fantasma en rayos X: depósitos, tapas, caja de control y cuerpo de la bomba."""
    shells = anim.shells(b)
    shells += [o for o in box.children if o.name.startswith(("cb_band", "cb_bezel"))]
    shells += [o for o in _named(b, "pump_body", "pump_outlet") if o.type == "MESH" and o not in shells]
    return shells


# --- Comercial ------------------------------------------------------------------------------


def run(ctx):
    b, crop, lib = ctx.build, ctx.crops[0], ctx.lib
    fmt = ctx.args.format
    scene = bpy.context.scene
    show(b, crop)
    story = spec.AD_STORY[ctx.key]
    mobile = fmt == "mobile"
    vw, vh = stage.FORMATS[fmt]
    stage.realtime((vw, vh), samples=ctx.args.ad_samples)
    scene.frame_start, scene.frame_end = 1, END
    scene.render.fps = FPS
    fx_coll = geo.collection("AdFX")
    geo.use(fx_coll)
    rig = Rig(ctx)
    rng = random.Random(7)

    # Materiales de efecto con el código de color de las señales.
    m_in = fx.emissive("fx_input", fx.SIGNAL["input"], 8.0)
    m_in_line = fx.emissive("fx_input_line", fx.SIGNAL["input"], 0.8)
    m_tls = fx.emissive("fx_tls", fx.SIGNAL["tls"], 7.0)
    m_tls_shell = fx.emissive("fx_tls_shell", "#DDF5EA", 2.4)
    m_out = fx.emissive("fx_output", fx.SIGNAL["output"], 8.0)
    m_out_line = fx.emissive("fx_output_line", fx.SIGNAL["output"], 0.8)
    m_nutri = fx.emissive("fx_nutrient", fx.SIGNAL["nutrient"], 5.0)
    m_water = fx.emissive("fx_water", "#46C2FF", 4.5)
    m_air = fx.emissive("fx_air", "#E9FBFF", 1.8)
    m_guide = fx.emissive("fx_guide", "#DDF5EA", 1.2)
    m_chart_line = fx.emissive("fx_chart_axis", "#DDF5EA", 0.8)

    # --- Plano de corte y carcasas fantasma ------------------------------------------------
    cut = bpy.data.objects.new("CutPlane", None)
    scene.collection.objects.link(cut)
    top, bottom = ctx.hi_all.z + 80, ctx.lo_all.z - 40
    # El corte baja al final del acto 1, así que cada parada de sensores ya se ve en rayos X.
    for f, z in ((1, top), (118, top), (A2 - 2, bottom), (A7 + 10, bottom), (A7 + 76, top)):
        cut.location = geo.v3((0, 0, z))
        cut.keyframe_insert("location", index=2, frame=f)
    _ease_all(cut)

    box = rig.box
    shells = ghost_shells(b, box)
    fx.ghost(shells, cut)

    # Agua del depósito (también bajo la balsa) con sus cáusticas.
    water = ghost_water(ctx, cut, fx_coll)
    w_lo, w_hi = _obj_aabb([water])
    w_size = w_hi - w_lo
    tank = b.system["tank"]
    fx.caustics(
        "caustics",
        ((w_lo.x + w_hi.x) / 2, (w_lo.y + w_hi.y) / 2, w_lo.z + 1.5),
        w_size * 0.94,
        196,
        A7 + 60,
        round_d=(tank["d"] - 2 * tank["wall"] - 12) if "d" in tank else None,
    )
    inset = Vector((14, 14, 8))
    fx.cloud("tds_particle", 70, w_lo + inset, w_hi - inset, 196, A7 + 60, m_nutri, d=2.8, seed=3)

    # --- Cultivo: plantas jóvenes con gotas y raíces visibles en rayos X ---------------------
    plant_coll = b.plants[crop]
    plants_ = [o for o in plant_coll.objects if o.type == "MESH" and not o.name.startswith("lcd")]
    root_mat = fx.root_material()
    roots = []
    for k, p in enumerate(plants_):
        roots += fx.roots(p, story["roots"], root_mat, 100 + k, fx_coll)
    _droplets(plants_, lib, fx_coll, rng)
    for p in plants_:
        final = p.scale.copy()
        for f, k in ((1, 0.55), (A6 + 8, 0.55), (A6 + 130, 1.0)):
            p.scale = final * k
            p.keyframe_insert("scale", frame=f)
        p.scale = final
        _ease_all(p)
    if ctx.key == "pot":
        _soil_fill(b, lib, cut, fx_coll)
    sight = Sight(scene, b, shells + [water] + _named(b, "pot_soil"))

    # --- LCD: lecturas antes y después de la respuesta ------------------------------------------
    t_click = A5 + 40
    for o in list(plant_coll.objects):
        if o.name.startswith("lcd_" + crop.lower()):
            o.hide_render = True
    before = equipment.lcd_overlay(lib, crop, box, plant_coll, story["states"][0], story["before"], "_a")
    after = equipment.lcd_overlay(lib, crop, box, plant_coll, story["states"][1], None, "_b")
    for o in before:
        anim._hide_until(o, 0, t_click)
    for o in after:
        anim._hide_until(o, t_click)

    # --- Acto 2: sensores en rayos X ------------------------------------------------------------
    sensors = rig.sensors()
    routes = {}
    for key, anchor, gi in sensors:
        pts = _route_points(anchor, rig.glands[gi], rig.esp)
        path, line = fx.route("route_" + key, pts, m_in_line, 0.8)
        routes[key] = (path, line)

    stops = []
    if rig.ph and rig.tds:
        mid = (_w(rig.ph, (0, 0, -60)) + _w(rig.tds, (0, 0, -40))) / 2
        stops.append(("tank", mid, ("ph", "tds"), 430, 14))
    if rig.soil:
        stops.append(("soil", _w(rig.soil, (0, 0, 10)), ("soil",), 380, 30))
    if rig.bh:
        stops.append(("light", _w(rig.bh, (0, 0, 20)), ("light",), 420, 6))
    if rig.bme:
        stops.append(("climate", _w(rig.bme, (0, 0, 30)), ("climate",), 460, 12))
    span = (A3 - 40 - A2) / len(stops)
    director = Director(scene)
    hero = b.hero["yaw"]

    def wide(yaw, elev=12, margin=0.04, target=None):
        return _fit(ctx.lo_all, ctx.hi_all, target or ctx.target, yaw, elev, 45, margin)

    if mobile:
        hero = min((hero + d for d in (-20, -10, 0, 10, 20, 30)), key=lambda y: wide(y))

    for i, (name, target, keys, dist, elev) in enumerate(stops):
        t0 = int(A2 + i * span)
        t1 = int(A2 + (i + 1) * span)
        cam_keys = [(-8, elev + 4, dist * 1.12), (8, elev, dist * 0.9)]
        yaw = sight.yaw(target, _near(_yaw_to(target, rig.centre), hero, 50), cam_keys, t0)
        director.shot(
            "A2_{}".format(name),
            [(t0, tuple(target), yaw - 8, elev + 4, dist * 1.12), (t1, tuple(target), yaw + 8, elev, dist * 0.9)],
            45,
            fstop=4.0,
            fill=True,
        )
        for k in keys:
            path, line = routes[k]
            fx.reveal(line, t0 + 8, t0 + 30, A3 + 60)
            fx.pulse(path, t0 + 10, 34, m_in, d=5.5, elong=3.2)
        if name == "tank" and rig.ph_bulb is not None:
            bulb = _w(rig.ph_bulb, (0, 0, -4))
            halo_mat = fx.emissive("fx_ph_halo", "#00B074", 3.5)
            fx.halo("ph_halo", tuple(bulb), 13, t0, [t0 + 6, t0 + 22, t0 + 38], halo_mat, t_off=A3)
            sock = fx.colour_socket(halo_mat)
            fx.key_value(
                sock,
                [(t0, mat.srgb("#D9734E")), (t0 + 20, mat.srgb("#F2B632")), (t0 + 40, mat.srgb("#00B074"))],
            )
        if name == "soil":
            ring_mat = fx.emissive("fx_soil_ring", fx.SIGNAL["water"], 3.5)
            fx.halo("soil_halo", tuple(_w(rig.soil, (0, 0, 40))), 22, t0, [t0 + 8, t0 + 26], ring_mat, t_off=A3)
            centre = _w(rig.soil, (0, 0, -10))
            fx.cloud(
                "soil_moisture",
                26,
                centre - Vector((45, 45, 40)),
                centre + Vector((45, 45, 30)),
                t0,
                A3,
                lib["flow_water"],
                d=2.4,
                seed=5,
            )
        if name == "light":
            apex = rig.emitter_point(target)
            if apex is not None:
                fx.beam(
                    "light_beam",
                    tuple(apex),
                    tuple(_w(rig.bh, (0, 0, 16))),
                    16,
                    fx.beam_material("fx_beam", "#F2B632", 0.3),
                    t0 + 2,
                    A3 - 20,
                )
        if name == "climate":
            side = Vector((math.cos(math.radians(hero)), math.sin(math.radians(hero)), 0))
            origin = Vector(target) - side * 260
            fx.streamlines(
                "climate_air",
                tuple(origin),
                tuple(side),
                t0,
                A3 - 10,
                m_air,
                fx.emissive("fx_air_line", "#DDF5EA", 0.6),
                n=7,
                length=520,
                spread=12,
                seed=9,
            )

    # Todas las señales convergen en la unidad de control.
    pts = [Vector(a) for _, a, _ in sensors] + [rig.box_c]
    lo, hi = _aabb(pts)
    lo -= Vector((80, 80, 80))
    hi += Vector((80, 80, 80))
    t_conv = A3 - 40
    conv_t = (lo + hi) / 2
    director.shot(
        "A2_converge",
        [
            (t_conv, tuple(conv_t), hero - 6, 14, _fit(lo, hi, conv_t, hero - 6, 14, 45, 0.08)),
            (A3 - 1, tuple(rig.box_c), hero + 2, 11, _fit(lo, hi, conv_t, hero, 12, 45, 0.08) * 0.82),
        ],
        45,
    )
    for j, (key, _, _) in enumerate(sensors):
        fx.pulse(routes[key][0], t_conv + 2 + 3 * j, 30, m_in, d=5.5, elong=3.2)
        fx.pulse(routes[key][0], A3 - 6 + 2 * j, 28, m_in, d=5.5, elong=3.2)

    # --- Acto 3: al silicio y despiece ---------------------------------------------------------
    t_ex0, t_ex1 = A3 + 62, A3 + 104
    t_back0, t_back1 = A7 + 4, A7 + 40
    layers = {
        "lid": (170, ("cb_lid", "cb_band", "cb_bezel", "cb_screen", "cb_brand", "cb_model", "cb_led", "lcd")),
        "lcd_board": (112, ("ci_lcd_pcb", "ci_lcd_backpack")),
        "esp": (58, ("ci_esp_",)),
    }
    moved = {}
    for name, (off, prefixes) in layers.items():
        for o in box.children:
            if o.name.startswith(prefixes):
                loc = o.location.copy()
                for f, dy in ((t_ex0, 0), (t_ex1, -off), (t_back0, -off), (t_back1, 0)):
                    o.location = loc + Vector((0, geo.m(dy), 0))
                    o.keyframe_insert("location", frame=f)
                o.location = loc
                _ease_all(o, "EXPO", "EASE_OUT")
                moved[o.name] = name
    for o in box.children:
        if o.name.startswith("ci_wire"):
            _hide_between(o, t_ex0, t_back1)

    # Líneas guía finas en las esquinas del despiece.
    w2, h2 = rig.w / 2 - 6, rig.h / 2 - 6
    for sx in (-1, 1):
        for sz in (-1, 1):
            a = rig.box_pt(sx * w2, -rig.d / 2 + 12, sz * h2)
            z = rig.box_pt(sx * w2, -rig.d / 2 - 166, sz * h2)
            rod = fx.fx_object(geo.rod_between("guide", 0.7, tuple(a), tuple(z), m_guide, 8))
            for f, s in ((t_ex0 + 4, 0.001), (t_ex1 + 6, 1.0), (t_back0, 1.0), (t_back1 - 6, 0.001)):
                rod.scale = (1, 1, s)
                rod.keyframe_insert("scale", index=2, frame=f)
            _ease_all(rod)
            anim._hide_until(rod, t_ex0 + 4, t_back1)

    # Pistas activas del ESP32 (se mueven con la placa).
    esp_pcb = next(o for o in box.children if o.name.startswith("ci_esp_pcb"))
    yf = rig.y_in - 5 - 1.0
    tracks_in = [
        [(-68, yf, 9), (-68, yf, 4), (-72.5, yf, 4), (-72.5, yf, 22)],
        [(-65, yf, 9), (-65, yf, 1), (-72.5, yf, 1), (-72.5, yf, -8)],
        [(-59, yf, 9), (-59, yf, 2), (-51.5, yf, 2), (-51.5, yf, -6)],
    ]
    tracks_out = [
        [(-56, yf, 9), (-56, yf, 5), (-51.5, yf, 5), (-51.5, yf, 26)],
        [(-62, yf, 9), (-62, yf, -3), (-51.5, yf, -3), (-51.5, yf, -14)],
    ]
    bpy.context.view_layer.update()
    for tracks, material, t0, t1 in ((tracks_in, m_in, A3 + 22, A3 + 46), (tracks_out, m_out, t_click, t_click + 22)):
        for k, pts_local in enumerate(tracks):
            pts_w = [tuple(rig.box_pt(*p)) for p in pts_local]
            tr = fx.fx_object(geo.sweep("esp_track", pts_w, 0.7, material))
            tr.parent = esp_pcb
            tr.matrix_parent_inverse = esp_pcb.matrix_world.inverted()
            fx.reveal(tr, t0 + 3 * k, t1 + 3 * k, A7 + 4)

    # Paquetes de telemetría con su malla TLS desde la antena hacia el espacio de datos.
    antenna_x = rig.box_pt(-62, rig.y_in - 8 - 58, 34)
    yaw4 = rig.yaw_box - 18
    n4 = Vector((math.sin(math.radians(yaw4)), -math.cos(math.radians(yaw4)), 0))
    right4 = Vector((math.cos(math.radians(yaw4)), math.sin(math.radians(yaw4)), 0))
    up4 = Vector((0, 0, 1))
    cw, ch = (420, 520) if mobile else (760, 330)
    chart_c = rig.box_c + n4 * 950 + up4 * 560 + right4 * 60

    def chart(u, v):
        return chart_c + right4 * u + up4 * v

    start_pt = chart(-cw / 2 + 10, 0)
    packets = []
    for k in range(3):
        t0 = A3 + 146 + 14 * k
        pts = [
            antenna_x,
            antenna_x + Vector((0, 0, 90)),
            antenna_x + n4 * 220 + up4 * 260,
            start_pt - right4 * 120 - up4 * 40,
            start_pt,
        ]
        path, _ = fx.route("packet_path_{}".format(k), [tuple(p) for p in pts])
        core, shell = fx.packet("packet_{}".format(k), m_tls, m_tls_shell, 1.0)
        fx.ride(core, path, t0, 92)
        shell.scale = (0.01, 0.01, 0.01)
        shell.keyframe_insert("scale", frame=t0 + 4)
        shell.scale = (1, 1, 1)
        shell.keyframe_insert("scale", frame=t0 + 18)
        shell.keyframe_insert("scale", frame=t0 + 88)
        shell.scale = (3.2, 3.2, 3.2)
        shell.keyframe_insert("scale", frame=t0 + 98)
        core.scale = (1, 1, 1)
        core.keyframe_insert("scale", frame=t0 + 90)
        core.scale = (0.2, 0.2, 0.2)
        core.keyframe_insert("scale", frame=t0 + 98)
        anim._hide_until(core, t0, t0 + 99)
        packets.append(core)

    # --- Acto 4: puente de datos (serie temporal, umbral y orden de vuelta) ----------------------
    falling = story["variable"] in ("soilMoisture", "brightness")
    n_pts = 46
    thr_v = -ch * 0.12 if falling else ch * 0.12
    main_pts, second_pts = [], []
    cross_u, cross_v = None, None
    for i in range(n_pts):
        s = i / (n_pts - 1)
        u = -cw / 2 + s * cw
        trend = 0.34 - 0.62 * s**1.7
        wobble = 0.018 * math.sin(i * 1.13 + 0.4) + 0.011 * math.sin(i * 2.71 + 1.9)
        v = ch * ((trend if falling else -trend) + wobble)
        main_pts.append(chart(u, v))
        if cross_u is None and ((falling and v < thr_v) or (not falling and v > thr_v)):
            cross_u, cross_v = u, v
        second_pts.append(chart(u, ch * (-0.32 + 0.016 * math.sin(i * 0.77 + 1.3) + 0.01 * math.sin(i * 2.3))))
    if cross_u is None:
        cross_u, cross_v = cw * 0.3, thr_v
    t_draw = A4 + 50
    line_main = fx.fx_object(geo.sweep("series_main", [tuple(p) for p in main_pts], 3.2, m_tls, kind="BEZIER"))
    line_second = fx.fx_object(
        geo.sweep("series_second", [tuple(p) for p in second_pts], 2.0, m_chart_line, kind="BEZIER")
    )
    fx.reveal(line_main, t_draw, t_draw + 64, A5 + 60)
    fx.reveal(line_second, t_draw + 6, t_draw + 70, A5 + 60)
    axis = fx.fx_object(
        geo.sweep("chart_axis", [tuple(chart(-cw / 2, -ch / 2)), tuple(chart(cw / 2, -ch / 2))], 1.2, m_chart_line)
    )
    fx.reveal(axis, t_draw - 10, t_draw + 10, A5 + 60)
    m_thr = fx.emissive("fx_threshold", fx.SIGNAL["output"], 1.8)
    u = -cw / 2
    k = 0
    while u < cw / 2:
        seg = fx.fx_object(
            geo.sweep("threshold", [tuple(chart(u, thr_v)), tuple(chart(min(u + 18, cw / 2), thr_v))], 1.4, m_thr)
        )
        anim._hide_until(seg, t_draw + 4 + k, A5 + 60)
        u += 30
        k += 1
    font = equipment.mono_font()
    # Rótulos nítidos: emisión baja y opacos, sin halo.
    m_label = fx.emissive("fx_label", "#FFFFFF", 2.2)
    m_label_dim = fx.emissive("fx_label_dim", "#DDF5EA", 1.3)
    label = geo.text("chart_label", story["variable"], 40, (0, 0, 0), (0, 0, 0), m_label, font=font, align="LEFT")
    facing = Matrix((right4, up4, n4)).transposed().to_4x4()
    label.matrix_world = Matrix.Translation(geo.v3(tuple(chart(-cw / 2, ch / 2 + 62)))) @ facing
    fx.fx_object(label)
    anim._hide_until(label, t_draw - 6, A5 + 60)
    tls_label = geo.text("tls_label", "MQTT · TLS 1.3", 22, (0, 0, 0), (0, 0, 0), m_label_dim, font=font, align="LEFT")
    tls_label.matrix_world = Matrix.Translation(geo.v3(tuple(chart(-cw / 2, ch / 2 + 22)))) @ facing
    fx.fx_object(tls_label)
    anim._hide_until(tls_label, t_draw - 4, A5 + 60)
    breach = chart(cross_u, cross_v)
    t_breach = t_draw + int(64 * (cross_u + cw / 2) / cw)
    alarm = fx.emissive("fx_alarm", fx.SIGNAL["output"], 5.0)
    rot = n4.to_track_quat("Z", "Y").to_euler()
    ring = fx.ring("breach_ring", tuple(breach), 14, 1.6, alarm, tuple(math.degrees(a) for a in rot))
    ring.scale = (0.4, 0.4, 0.4)
    ring.keyframe_insert("scale", frame=t_breach)
    for j in range(3):
        f = t_breach + 6 + 12 * j
        ring.scale = (1.0, 1.0, 1.0)
        ring.keyframe_insert("scale", frame=f)
        ring.scale = (1.5, 1.5, 1.5)
        ring.keyframe_insert("scale", frame=f + 6)
    anim._hide_until(ring, t_breach, A5 + 30)

    # Orden de vuelta (ámbar) desde el punto de alerta hasta la antena.
    t_ret = A5 - 32
    ret_pts = [
        breach,
        breach - up4 * 80 - n4 * 40,
        antenna_x + n4 * 220 + up4 * 300,
        antenna_x + Vector((0, 0, 90)),
        antenna_x,
    ]
    ret_path, _ = fx.route("return_path", [tuple(p) for p in ret_pts])
    core, shell = fx.packet("command", m_out, fx.emissive("fx_out_shell", "#F2B632", 2.0), 1.0)
    fx.ride(core, ret_path, t_ret, t_click - t_ret - 2)
    anim._hide_until(core, t_ret, t_click)

    # --- Acto 5: los actuadores responden ------------------------------------------------------
    before_states, after_states = story["states"]
    relay_mats = []
    for k, o in enumerate(
        sorted((o for o in box.children if o.name.startswith("ci_relay_led")), key=lambda o: o.location.x)
    ):
        m = lib["status_green"].copy()
        m.name = "relay_led_{}".format(k)
        o.material_slots[0].material = m
        relay_mats.append(m)
    flash_mat = fx.emissive("fx_flash", "#FFFFFF", 5.0)
    face_rot = tuple(math.degrees(a) for a in rig.face.to_track_quat("Z", "Y").to_euler())
    targets = {
        0: rig.pump_point(),
        1: rig.emitter_point(tuple(rig.box_c)),
        2: _w(rig.fan) if rig.fan else None,
    }
    clicks = {}
    for i, k in enumerate(story["relays"]):
        t = t_click + 4 + 12 * i
        clicks[k] = t
        on = RELAY_FLAG[k] in before_states
        sock = fx.emission_socket(relay_mats[k])
        fx.key_value(sock, [(1, 4.0 if on else 0.15), (t - 1, 4.0 if on else 0.15), (t, 14.0), (t + 6, 4.0)], "LINEAR")
        fl = fx.ring("relay_flash", tuple(rig.relays[k]), 10, 0.9, flash_mat, face_rot)
        fl.scale = (0.4, 0.4, 0.4)
        fl.keyframe_insert("scale", frame=t)
        fl.scale = (1.9, 1.9, 1.9)
        fl.keyframe_insert("scale", frame=t + 10)
        anim._hide_until(fl, t, t + 11)
        if targets.get(k) is not None:
            pts = _out_points(rig.terms[k], rig.glands[k], targets[k])
            path, line = fx.route("out_{}".format(k), pts, m_out_line, 1.2)
            fx.reveal(line, t + 2, t + 26, A6)
            fx.pulse(path, t + 3, 40, m_out, d=5.5, elong=3.2)
            fx.pulse(path, t + 30, 40, m_out, d=5.5, elong=3.2)

    t_pump = clicks.get(0, t_click)
    # Bomba: rodete en rayos X y flujo hacia arriba; en la balsa, aire hacia las piedras difusoras.
    rotor = next((o for o in rig.pump.children if o.name.startswith("pump_rotor")), None) if rig.pump else None
    if rotor is not None:
        fx.spin(rotor, 2, t_pump, END, 46)
    wpaths = anim.water_paths(b)
    if wpaths:
        fx.flow(wpaths, t_pump + 6, A7 + 60, m_water, speed=300, spacing=60, d=7)
        fx.flow(wpaths, t_pump + 20, A7 + 60, m_nutri, speed=300, spacing=210, d=4.5)
    apaths = anim.air_paths(b)
    if apaths:
        fx.flow(apaths, t_pump + 6, A7 + 60, m_air, speed=200, spacing=40, d=5.5)

    # Luz: la barra se enciende o vira a violeta con una luz de área que baña las hojas.
    t_led = clicks.get(1, t_click)
    led_off = "L" not in before_states
    for m in (lib["led"], lib.get("led_dots")):
        if m is None:
            continue
        col = fx.colour_socket(m)
        strength = fx.emission_socket(m)
        base_col = tuple(col.default_value)
        full = strength.default_value
        violet = mat.srgb(fx.SIGNAL["uv"])
        fx.key_value(col, [(t_led, base_col), (t_led + 50, violet), (A6 - 4, violet), (A6 + 16, base_col)], "LINEAR")
        day = [(A6 + 22, full), (A6 + 34, full * 0.08), (A6 + 52, full * 0.08), (A6 + 64, full)]
        day += [(A6 + 82, full), (A6 + 94, full * 0.08), (A6 + 110, full * 0.08), (A6 + 122, full)]
        start = [(1, 0.0), (t_led - 1, 0.0), (t_led + 8, full)] if led_off else [(1, full)]
        fx.key_value(strength, start + day)
    for e in rig.emitters:
        nrm = (e.matrix_world.to_3x3() @ Vector((0, 0, -1))).normalized()
        lo, hi = _obj_aabb([e])
        size = max((hi - lo).x, (hi - lo).y, (hi - lo).z)
        data = bpy.data.lights.new("uv_wash", "AREA")
        data.shape = "RECTANGLE"
        data.size, data.size_y = geo.m(size), geo.m(min(size, 90))
        data.color = mat.srgb(fx.SIGNAL["uv"])[:3]
        lamp = bpy.data.objects.new("uv_wash", data)
        fx_coll.objects.link(lamp)
        lamp.location = geo.v3(tuple((lo + hi) / 2 + nrm * 30))
        lamp.rotation_euler = e.matrix_world.to_euler()
        power = 70.0 * size / 1000.0
        for f, en in ((1, 0.0), (t_led, 0.0), (t_led + 50, power), (A6 - 4, power), (A6 + 16, 0.0)):
            data.energy = en
            data.keyframe_insert("energy", frame=f)

    # Ventilador: aspas girando y líneas de corriente.
    t_fan = clicks.get(2, t_click)
    if rig.fan is not None:
        hub = bpy.data.objects.new("fan_rotor", None)
        fx_coll.objects.link(hub)
        hub.parent = rig.fan
        for o in list(rig.fan.children):
            if o.name.startswith(("fan_blade", "fan_hub")):
                o.parent = hub
        fx.spin(hub, 1, t_fan, END, 30)
        blow = (rig.fan.matrix_world.to_3x3() @ Vector((0, 1, 0))).normalized()
        fx.streamlines(
            "fan_air",
            tuple(_w(rig.fan) + blow * 30),
            tuple(blow),
            t_fan + 8,
            A6 + 40,
            m_air,
            fx.emissive("fx_fan_line", "#DDF5EA", 0.6),
            n=9,
            length=620,
            spread=20,
            seed=11,
        )

    # Salida del agua: acercamiento a cómo sale y luego cómo se dispersa hasta las raíces.
    bpy.context.view_layer.update()
    scene.frame_set(A5 + 160)
    tips = fx.root_tips(roots)
    scene.frame_set(1)
    root_lo, root_hi = _aabb(tips) if tips else (w_lo, w_hi)
    outlet = _outlet(ctx.key, b, rig, story, t_pump, m_water, m_nutri, fx_coll, lib)
    if tips:
        fx.absorb(
            "nutrient_uptake",
            min(160, 30 + 4 * len(plants_)),
            (root_lo - Vector((30, 30, 10)), root_hi + Vector((30, 30, 30))),
            tips,
            A5 + 150,
            A6 + 110,
            m_nutri,
            roots,
            d=3.0,
        )

    # --- Cámaras de los actos 1, 3, 4, 5, 6 y 7 --------------------------------------------------
    t_lo = Vector(ctx.target)
    d_hero = wide(hero - 30, 15)
    director.shot(
        "A1_hero",
        [
            (A1, tuple(t_lo), hero - 30, 15, d_hero * 0.92),
            (A2 - 1, tuple(t_lo * 0.6 + rig.box_c * 0.4), hero - 8, 10, wide(hero - 8, 10) * 0.68),
        ],
        45,
        fstop=5.6,
    )
    yaw_si = sight.yaw(rig.esp, rig.yaw_box - 30, [(-4, 14, 520), (4, 10, 250)], A3, (0, -10, 10, -20, 20, -35, 35))
    director.shot(
        "A3_silicon",
        [
            (A3, tuple(rig.esp), yaw_si - 4, 14, 520),
            (t_ex0 - 2, tuple(rig.esp), yaw_si + 4, 10, 250),
        ],
        50,
        fstop=4.0,
        fill=True,
    )
    ex_pts = [
        rig.box_pt(x, y, z)
        for x in (-rig.w / 2, rig.w / 2)
        for y in (rig.d / 2, -rig.d / 2 - 175)
        for z in (-rig.h / 2, rig.h / 2)
    ]
    ex_lo, ex_hi = _aabb(ex_pts)
    ex_c = (ex_lo + ex_hi) / 2
    d_ex = _fit(ex_lo, ex_hi, ex_c, rig.yaw_box - 55, 16, 45, 0.08)
    yaw_ex = sight.yaw(
        ex_c,
        rig.yaw_box - 55,
        [(0, 16, d_ex), (8, 14, d_ex * 0.94)],
        t_ex1 + 10,
        (0, 10, -10, 20, -20, 30, 40, -40, 70),
    )
    d_ex = _fit(ex_lo, ex_hi, ex_c, yaw_ex, 16, 45, 0.08)
    director.shot(
        "A3_exploded",
        [
            (t_ex0 - 2, tuple(rig.esp), yaw_si + 4, 10, 250),
            (t_ex1 + 10, tuple(ex_c), yaw_ex, 16, d_ex),
            (A3 + 150, tuple(ex_c), yaw_ex + 8, 14, d_ex * 0.94),
        ],
        45,
        fill=True,
    )
    ch_pts = [chart(u, v) for u in (-cw / 2, cw / 2) for v in (-ch / 2, ch / 2 + 100)]
    c_lo, c_hi = _aabb(ch_pts)
    d_chart = _fit(c_lo, c_hi, chart_c + up4 * 20, yaw4, -4, 50, 0.1)
    director.shot(
        "A3_to_data",
        [
            (A3 + 150, tuple(antenna_x), yaw_ex + 8, 14, d_ex * 0.9),
            (A4 + 40, tuple(chart_c + up4 * 20), yaw4, -4, d_chart * 1.08),
        ],
        50,
        focus=packets[0],
        fstop=3.2,
    )
    director.shot(
        "A4_bridge",
        [
            (A4 + 40, tuple(chart_c + up4 * 20), yaw4, -4, d_chart * 1.08),
            (A5 - 1, tuple(chart_c + up4 * 20), yaw4 + 4, -3, d_chart),
        ],
        50,
        fstop=2.0,
    )
    director.shot(
        "A5_descend",
        [
            (A5, tuple(chart_c + up4 * 20), yaw4 + 4, -3, d_chart),
            (t_click - 2, tuple(ex_c), yaw_ex + 14, 12, d_ex * 0.9),
            (t_click + 44, tuple(ex_c), yaw_ex + 8, 13, d_ex * 0.86),
        ],
        45,
        kind="EXPO",
        easing="EASE_OUT",
        fill=True,
    )
    pump_t = rig.pump_point()
    # La bomba sumergible se ve de cerca con su rodete; la de aire (balsa), algo más lejos con su manguera.
    p_d = (340, 270) if rig.pump else (520, 430)
    p_keys = [(-12, 22, p_d[0]), (6, 16, p_d[1])]
    yaw_p = sight.yaw(pump_t, _near(_yaw_to(pump_t, rig.centre), hero, 60), p_keys, t_click + 46)
    if rig.pump:
        p_d = (
            sight.inside(pump_t, yaw_p - 12, 22, p_d[0], t_click + 46),
            sight.inside(pump_t, yaw_p + 6, 16, p_d[1], A5 + 136),
        )
    director.shot(
        "A5_pump",
        [
            (t_click + 46, tuple(pump_t), yaw_p - 12, 22, p_d[0]),
            (A5 + 136, tuple(pump_t), yaw_p + 6, 16, p_d[1]),
        ],
        45,
        focus=rotor,
        fstop=9.0,
        fill=True,
    )
    o_t, o_dist, o_elev = outlet
    o_keys = [(-8, o_elev, o_dist * 1.1), (4, o_elev - 4, o_dist * 0.92)]
    yaw_o = sight.yaw(o_t, _near(_yaw_to(o_t, rig.centre), hero, 55), o_keys, A5 + 136)
    director.shot(
        "A5_outlet",
        [
            (A5 + 136, tuple(o_t), yaw_o - 8, o_elev, o_dist * 1.1),
            (A5 + 192, tuple(o_t), yaw_o + 4, o_elev - 4, o_dist * 0.92),
            (A6 - 1, tuple((Vector(o_t) + t_lo) / 2), yaw_o + 10, 12, wide(yaw_o + 10, 12) * 0.72),
        ],
        45,
        fill=True,
    )
    focus_plant = min(plants_, key=lambda p: (_w(p) - (rig.centre + Vector((0, -3000, 0)))).length)
    p_base = _w(focus_plant)
    p_h = spec.CROPS[crop]["height"]
    yaw6 = sight.yaw(p_base + Vector((0, 0, -60)), _near(_yaw_to(p_base, rig.centre), hero, 45), [(-10, 8, 420)], A6)
    director.shot(
        "A6_growth",
        [
            (A6, tuple(p_base + Vector((0, 0, -60))), yaw6 - 10, 8, 420),
            (A6 + 64, tuple(p_base + Vector((0, 0, p_h * 0.35))), yaw6, 12, 760),
            (A7 - 1, tuple(t_lo), hero + 12, 12, wide(hero + 12, 12) * 1.0),
        ],
        45,
        fill=True,
    )
    # Cierre con sitio para la marca: en escritorio el sistema pasa al tercio izquierdo (el rótulo va a la derecha);
    # en móvil queda arriba con la franja inferior libre.
    h_all = ctx.hi_all.z - ctx.lo_all.z
    y_end = hero + 2
    if mobile:
        lo_end = ctx.lo_all - Vector((0, 0, h_all * 0.36))
        end_t = (lo_end + ctx.hi_all) / 2
        d_end = _fit(lo_end, ctx.hi_all, end_t, y_end, 9, 45, 0.03)
    else:
        d_end = wide(y_end, 9, 0.05)
        right = Vector((math.cos(math.radians(y_end)), math.sin(math.radians(y_end)), 0))
        end_t = t_lo + right * d_end * 0.17
    director.shot(
        "A7_end",
        [
            (A7, tuple(t_lo), hero + 12, 12, wide(hero + 12, 12) * 1.0),
            (END, tuple(end_t), y_end, 9, d_end),
        ],
        45,
        kind="EXPO",
        easing="EASE_OUT",
    )
    director.finish()

    if ctx.args.quick:
        scene.render.resolution_percentage = 40
    code = b.system["code"]
    key = "{}_ad_{}".format(code, fmt)
    if _probe_frames(ctx, key):
        return
    frames_dir = _frames_dir(ctx, key)
    stage.render_frames(frames_dir)
    base = "SmartPot_{}_ad_{}".format(code, fmt)
    out = os.path.join(ctx.root, "videos")
    captions = spec.ad_captions(ctx.key)
    for lang in ("es", "en"):
        video.encode(
            frames_dir,
            os.path.join(out, "{}_{}.mp4".format(base, lang)),
            os.path.join(out, base + ".webp") if lang == "es" else None,
            FPS,
            captions,
            lang,
            "ad",
        )
    for frame, tag in (
        (A2 - 30, "hero"),
        (A2 + 60, "xray"),
        (A3 + 140, "exploded"),
        (A4 + 120, "data"),
        (END - 6, "end"),
    ):
        video.poster(frames_dir, frame, os.path.join(ctx.args.build, "posters", "{}_{}.jpg".format(base, tag)), 1600)


def _droplets(plants_, lib, coll, rng, per_plant=16):
    """Gotas de agua sobre las hojas que miran hacia arriba (toma de presentación)."""
    import bmesh

    m = mat.simple("fx_droplet", "#DDF5EA", 0.02, transmission=1.0, ior=1.33)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=8, radius=geo.m(1.7))
    bmesh.ops.scale(bm, vec=Vector((1, 1, 0.62)), verts=bm.verts)
    mesh = bpy.data.meshes.new("droplet")
    bm.to_mesh(mesh)
    bm.free()
    mesh.shade_smooth()
    mesh.materials.append(m)
    for p in plants_:
        mw = p.matrix_world
        rot = mw.to_3x3()
        polys = []
        for poly in p.data.polygons:
            n = (rot @ poly.normal).normalized()
            if abs(n.z) > 0.55 and poly.area > 1e-6:
                polys.append((poly, n if n.z > 0 else -n))
        rng.shuffle(polys)
        for poly, n in polys[:per_plant]:
            d = bpy.data.objects.new("droplet", mesh)
            coll.objects.link(d)
            d.location = mw @ poly.center + n * geo.m(1.0)
            d.rotation_euler = n.to_track_quat("Z", "Y").to_euler()
            s = rng.uniform(0.6, 1.25)
            d.scale = (s, s, s)
            world = d.matrix_world.copy()
            d.parent = p
            d.matrix_parent_inverse = mw.inverted()
            d.matrix_world = world


def _outlet(key, b, rig, story, t0, m_water, m_nutri, coll, lib):
    """Efectos de la salida del agua de cada sistema; devuelve (objetivo_mm, distancia_mm, elevación)."""
    t_on = t0 + 70
    end = A7 + 60
    if key == "pot":
        stakes = _named(b, "drip_stake")
        front = max(stakes, key=lambda o: -_w(o).y + 0.3 * _w(o).x)
        wet = fx.wet_material()
        for k, st in enumerate(stakes):
            low = _w(st)
            surf = low + Vector((0, 0, 44))
            drops = anim.path_from_points(
                "drip_drop", [tuple(surf + Vector((0, 0, 18))), tuple(surf + Vector((0, 0, 1)))]
            )
            fx.flow([drops], t_on + 3 * k, end, m_water, speed=70, spacing=7, d=4.0, elong=1.4)
            disc = fx.fx_object(geo.cylinder("wet_front", 50, 0.6, tuple(surf + Vector((0, 0, 1.5))), wet, 32))
            disc.scale = (0.15, 0.15, 1)
            disc.keyframe_insert("scale", frame=t_on + 6 + 3 * k)
            disc.scale = (2.3, 2.3, 1)
            disc.keyframe_insert("scale", frame=t_on + 110)
            _ease_all(disc, "SINE", "EASE_OUT")
            anim._hide_until(disc, t_on + 6 + 3 * k, end)
            lo = low + Vector((-55, -55, -150))
            hi = low + Vector((55, 55, 30))
            fx.disperse(
                "soil_water",
                22,
                tuple(low + Vector((0, 0, 20))),
                lo,
                hi,
                t_on + 20,
                end,
                m_water,
                d=3.2,
                seed=20 + k,
                stagger=90,
            )
            fx.disperse(
                "soil_nutrient",
                10,
                tuple(low + Vector((0, 0, 20))),
                lo,
                hi,
                t_on + 40,
                end,
                m_nutri,
                d=3.0,
                seed=40 + k,
                stagger=90,
            )
        return _w(front) + Vector((0, 0, 40)), 300, 30
    if key == "nft":
        inlets = _named(b, "nft_inlet")
        top = max(inlets, key=lambda o: _w(o).z * 10 - _w(o).y)
        tubes = [o for o in b.structure.all_objects if o.type == "MESH" and o.name.split(".")[0] == "nft_tube"]
        film = []
        for tube in tubes:
            zs = [v.co.z for v in tube.data.vertices]
            a = _mm(tube.matrix_world @ Vector((0, 0, min(zs))))
            z = _mm(tube.matrix_world @ Vector((0, 0, max(zs))))
            hi_end, lo_end = (a, z) if a.x > z.x else (z, a)
            drop = Vector((0, 0, -spec.NFT["tube"]["d"] / 2 + 9))
            film.append(anim.path_from_points("film", [tuple(hi_end + drop), tuple(lo_end + drop)]))
        fx.flow(film, t_on - 30, end, m_water, speed=200, spacing=26, d=5.0, elong=2.2)
        fx.flow(film, t_on - 10, end, m_nutri, speed=200, spacing=120, d=3.6)
        mouth = _w(top, (0, 0, -11))
        fall = anim.path_from_points(
            "inlet_fall", [tuple(mouth), tuple(mouth + Vector((-6, 0, -spec.NFT["tube"]["d"] + 30)))]
        )
        fx.flow([fall], t_on - 20, end, m_water, speed=160, spacing=10, d=4.2, elong=1.6)
        return mouth + Vector((0, 0, -20)), 320, 16
    if key == "tower":
        col = spec.TOWER["column"]
        spray = Vector((0, 0, col["z1"] - 30))
        r = col["d"] / 2 - 18
        fx.disperse(
            "spray",
            90,
            tuple(spray),
            (-r, -r, col["z1"] - 260),
            (r, r, col["z1"] - 40),
            t_on - 30,
            end,
            m_water,
            d=3.4,
            seed=31,
            stagger=150,
        )
        falls = []
        for k in range(8):
            a = math.tau * k / 8
            x, y = r * math.cos(a), r * math.sin(a)
            falls.append(anim.path_from_points("cascade", [(x, y, col["z1"] - 60), (x * 0.9, y * 0.9, col["z0"] + 20)]))
        fx.flow(falls, t_on - 20, end, m_water, speed=320, spacing=80, d=5.0, elong=2.0)
        fx.flow(falls, t_on, end, m_nutri, speed=320, spacing=260, d=3.6)
        return spray + Vector((0, 0, -110)), 460, 10
    # Balsa: burbujas de las piedras difusoras.
    stones = _named(b, "air_stone")
    front = min(stones, key=lambda o: _w(o).y)
    zw = spec.raft_water_z()
    for k, st in enumerate(stones):
        c = _w(st)
        lo = c + Vector((-150, -30, 10))
        hi = Vector((c.x + 150, c.y + 30, zw - 8))
        for j in range(3):
            fx.disperse(
                "bubble",
                30,
                tuple(c + Vector((0, 0, 14))),
                lo,
                hi,
                t_on - 40 + 40 * j,
                end,
                lib["flow_air"],
                d=4.2,
                seed=60 + 7 * k + j,
                stagger=40,
            )
        fx.disperse(
            "raft_nutrient",
            16,
            tuple(c),
            c + Vector((-300, -120, 10)),
            Vector((c.x + 300, c.y + 120, zw - 10)),
            t_on,
            end,
            m_nutri,
            d=3.0,
            seed=80 + k,
            stagger=120,
        )
    return _w(front) + Vector((0, 0, 40)), 460, 12
