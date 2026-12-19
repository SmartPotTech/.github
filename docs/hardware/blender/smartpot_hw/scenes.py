"""Animated deliverables: technical assembly video, commercial and web assets (GLB, 360° spin, hotspots)."""

import json
import math
import os
import shutil

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

from . import anim, geo, spec, stage, video

FPS = 24


class Context:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def show(build, crop):
    for name, coll in build.plants.items():
        hidden = name != crop
        coll.hide_render = hidden
        coll.hide_viewport = hidden


def _frames_dir(ctx, key):
    d = os.path.join(ctx.args.build, "frames", key)
    if os.path.isdir(d):
        shutil.rmtree(d)
    return d


def _probe_frames(ctx, key):
    """Con --frames solo renderiza esos cuadros sueltos (para revisar sin hacer el video entero)."""
    if not ctx.args.frames:
        return False
    scene = bpy.context.scene
    out = os.path.join(ctx.args.build, "probe", key)
    os.makedirs(out, exist_ok=True)
    for f in [int(x) for x in ctx.args.frames.split(",")]:
        scene.frame_set(f)
        stage.render(os.path.join(out, "f_{:04d}.png".format(f)))
    return True


def _secs(frame):
    return round((frame - 1) / FPS, 2)


# --- 1. Secuencia técnica de armado ------------------------------------------------


def assembly(ctx):
    """Video técnico de armado paso a paso con rótulos es/en y los cuadros clave de cada paso."""
    b, crop = ctx.build, ctx.crops[0]
    show(b, crop)
    steps = anim.classify(b)
    frames = {
        "frame": 56,
        "reservoir": 36,
        "growing": 56,
        "hydraulics": 50,
        "cups": 44,
        "electronics": 60,
        "wiring": 48,
        "plants": 64,
    }
    hold = 22
    marks, end = anim.assemble(steps, 14, frames, ctx.centre, style="tech", kind="CUBIC", stagger=0.5, hold=hold)
    total = end + 30
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = 1, total
    scene.render.fps = FPS
    vw, vh = (int(v) for v in ctx.args.video_res.split("x"))
    stage.realtime((vw, vh))
    cam = stage.camera("Cam_Assembly", 42)
    scene.camera = cam
    dist = stage.fit(cam, ctx.target, ctx.build.hero["yaw"], 14, ctx.lo_all, ctx.hi_all, 0.09)
    yaw = ctx.build.hero["yaw"]
    stage.flythrough(
        cam,
        [
            (ctx.target, yaw - 26, 22, dist * 1.08, 42),
            (ctx.target, yaw - 6, 16, dist * 1.02, 42),
            (ctx.target, yaw + 10, 11, dist * 0.98, 42),
        ],
        total,
    )
    stage.ease(cam)
    if ctx.args.quick:
        scene.render.resolution_percentage = 50
    if _probe_frames(ctx, b.system["code"] + "_assembly"):
        return
    frames_dir = _frames_dir(ctx, b.system["code"] + "_assembly")
    stage.render_frames(frames_dir)
    vh = vh * scene.render.resolution_percentage // 100

    captions, index = [], []
    order = [s for s in anim.STEPS if s in marks]
    for n, step in enumerate(order, start=1):
        a, z = marks[step]
        # Cada rótulo dura hasta que empieza el paso siguiente: nunca se montan dos.
        until = marks[order[n]][0] if n < len(order) else total
        es, en = anim.CAPTIONS[step]
        if step == "plants":
            es, en = "{} · {}".format(es, spec.CROPS[crop]["es"]), "{} · {}".format(en, spec.CROPS[crop]["en"])
        captions.append(
            (
                _secs(a),
                _secs(until),
                {"es": ("Paso {} · {}".format(n, es), ""), "en": ("Step {} · {}".format(n, en), "")},
            )
        )
        index.append({"step": n, "key": step, "es": es, "en": en, "frame": min(z + hold // 2, total)})
    name = "SmartPot_{}_assembly".format(b.system["code"])
    out = os.path.join(ctx.root, "videos")
    for lang in ("es", "en"):
        video.encode(
            frames_dir,
            os.path.join(out, "{}_{}.mp4".format(name, lang)),
            os.path.join(out, name + ".webp") if lang == "es" else None,
            FPS,
            captions,
            lang,
            "tech",
            vh,
        )
    # Cuadros clave para la lámina de secuencia de armado.
    steps_dir = os.path.join(ctx.args.build, "steps", b.system["code"])
    os.makedirs(steps_dir, exist_ok=True)
    for item in index:
        src = os.path.join(frames_dir, "f_{:04d}.png".format(item["frame"]))
        item["file"] = "step_{}.png".format(item["step"])
        shutil.copyfile(src, os.path.join(steps_dir, item["file"]))
    stage.write_json(os.path.join(steps_dir, "steps.json"), {"code": b.system["code"], "crop": crop, "steps": index})


# --- 2. Comercial ------------------------------------------------------------------


def _front(obj, local=(0, -1, 0)):
    return (obj.matrix_world.to_3x3() @ Vector(local)).normalized()


def _yaw_of(direction):
    """Yaw (convención de stage.aim) de una cámara que mira la cara con normal direction."""
    return math.degrees(math.atan2(direction.x, -direction.y))


def advert(ctx):
    """Anuncio estilo producto: interior de la unidad, armado en vuelo, rayos X con flujo y datos, encendido."""
    b, crop, lib = ctx.build, ctx.crops[0], ctx.lib
    scene = bpy.context.scene
    show(b, crop)
    box = b.box
    lcd_objs = [o for o in b.plants[crop].objects if o.name.startswith("lcd_")]
    internals = [o for o in box.children if o.name.startswith("ci_")]

    # Agua del depósito, carcasas fantasma y partículas.
    water = anim.water_volume(b, anim._xray_copy(lib["water_core"], "#2D9CDB", 2.4))
    if water is not None:
        water["xray"] = 1.0
    shell_objs = anim.shells(b)
    anim.xray_setup(shell_objs)
    box_extra = [o for o in box.children if o.name.startswith(("cb_band", "cb_bezel"))]
    anim.xray_setup(box_extra)
    box_shells = [o for o in shell_objs if o.name.startswith(("cb_body", "cb_lid"))] + box_extra

    # Línea de tiempo (24 cps).
    s1, s2, s3, s4, s5, end = 1, 97, 265, 409, 505, 576
    scene.frame_start, scene.frame_end = 1, end
    scene.render.fps = FPS

    # Toma 1: el interior de la unidad se arma, la caja se cierra y el LCD arranca.
    for k, part in enumerate(sorted(internals, key=lambda o: (o.location.z, o.location.x))):
        t0 = 8 + int(42 * k / max(1, len(internals) - 1))
        anim.fly(part, Vector((0, -95, 18)), t0, t0 + 20, "EXPO")
    for o in box_shells:
        o["xray"] = 1.0
        o.keyframe_insert('["xray"]', frame=1)
    anim.xray_key(box_shells, 66, 0.0, 16)
    lcd_mats = [lib["lcd"], lib["lcd_text"]]
    anim.power_on(lcd_mats, 82)
    for o in lcd_objs:
        anim._hide_until(o, 86)

    # Toma 2: el resto del sistema vuela a su sitio.
    steps = anim.classify(b, skip={box})
    plants = steps.pop("plants", [])
    if water is not None:
        anim._hide_until(water, s2 + 40)
    frames = {
        "frame": 30,
        "reservoir": 18,
        "growing": 28,
        "hydraulics": 22,
        "cups": 22,
        "electronics": 26,
        "wiring": 20,
    }
    anim.assemble(
        steps,
        s2,
        frames,
        ctx.centre,
        style="ad",
        order=[k for k in anim.STEPS if k != "plants"],
        stagger=0.6,
        kind="EXPO",
    )

    # Toma 3: rayos X con agua, aire y datos en movimiento.
    anim.xray_key(shell_objs, s3, 1.0, 16)
    anim.stream(anim.water_paths(b), s3 + 6, s4 + 14, lib["flow_water"], speed=300, spacing=65, d=9)
    air = anim.air_paths(b)
    if air:
        anim.stream(air, s3 + 6, s4 + 14, lib["flow_air"], speed=220, spacing=45, d=6)
    anim.stream(anim.data_paths(b), s3 + 18, s4 + 14, lib["pulse"], speed=650, spacing=150, d=7, elong=3.0)

    # Toma 4: carcasas opacas, luces encendidas y el cultivo crece.
    anim.xray_key(shell_objs, s4, 0.0, 16)
    anim.power_on([lib["led"], lib.get("led_dots")], s4 + 8)
    for k, p in enumerate(sorted(plants, key=lambda o: o.matrix_world.translation.x)):
        t0 = s4 + 12 + int(30 * k / max(1, len(plants) - 1))
        anim.grow(p, t0, t0 + 50)

    # Cámaras por toma, con marcadores que las cambian.
    vw, vh = (int(v) for v in ctx.args.video_res.split("x"))
    stage.realtime((vw, vh), samples=40)
    stage.glow(0.4, 1.4, 6)
    box_c = box.matrix_world.translation / geo.MM
    face = _front(box)
    yaw_box = _yaw_of(face)
    hero = b.hero["yaw"]
    probe = stage.camera("Cam_Probe", 40)
    dist = stage.fit(probe, ctx.target, hero, 12, ctx.lo_all, ctx.hi_all, 0.06)
    bpy.data.objects.remove(probe)

    def shot(name, start, keys, lens, focus=None, fstop=2.2):
        """keys: [(objetivo, yaw, elevación, distancia, desfase en cuadros desde start)]."""
        cam = stage.camera(name, lens)
        for target, yaw, elev, distance, offset in keys:
            f = start + offset
            stage.aim(cam, target, yaw, elev, distance)
            cam.keyframe_insert("location", frame=f)
            cam.keyframe_insert("rotation_euler", frame=f)
        stage.ease(cam)
        if focus is not None:
            stage.dof(cam, focus, fstop)
        marker = scene.timeline_markers.new(name, frame=start)
        marker.camera = cam
        return cam

    shot(
        "Shot_1_Unit",
        s1,
        [(tuple(box_c), yaw_box - 34, 14, 840, 0), (tuple(box_c), yaw_box - 12, 6, 680, s2 - s1 - 1)],
        85,
        focus=tuple(box_c),
        fstop=2.8,
    )
    # Luz de relleno local para la toma macro; se apaga al abrir el plano general.
    fill = bpy.data.lights.new("macro_fill", "AREA")
    fill.size = geo.m(320)
    fill.color = (0.9, 0.97, 1.0)
    lamp = bpy.data.objects.new("macro_fill", fill)
    scene.collection.objects.link(lamp)
    side = Vector((face.y, -face.x, 0)).normalized()
    lamp.location = geo.v3(tuple(box_c + face * 420 + side * 260 + Vector((0, 0, 220))))
    lamp.rotation_euler = (geo.v3(tuple(box_c)) - lamp.location).to_track_quat("-Z", "Y").to_euler()
    for f, e in ((1, 9.0), (s2 - 2, 9.0), (s2, 0.0)):
        fill.energy = e
        fill.keyframe_insert("energy", frame=f)
    shot(
        "Shot_2_Build",
        s2,
        [(ctx.target, hero + 48, 22, dist * 1.22, 0), (ctx.target, hero - 4, 12, dist * 1.02, s3 - s2 - 1)],
        40,
    )
    t_a = (ctx.hi.x * 0.55 + ctx.centre.x * 0.45, ctx.centre.y, ctx.lo.z + (ctx.hi.z - ctx.lo.z) * 0.62)
    t_b = (ctx.lo.x * 0.35 + ctx.centre.x * 0.65, ctx.centre.y, ctx.lo.z + (ctx.hi.z - ctx.lo.z) * 0.28)
    shot(
        "Shot_3_Inside", s3, [(t_a, hero + 22, 14, dist * 0.62, 0), (t_b, hero + 38, 22, dist * 0.58, s4 - s3 - 1)], 45
    )
    shot(
        "Shot_4_Grow",
        s4,
        [(ctx.target, hero - 10, 15, dist * 1.12, 0), (ctx.target, hero + 4, 9, dist * 0.97, s5 - s4 - 1)],
        45,
    )
    shot(
        "Shot_5_End",
        s5,
        [(ctx.target, hero + 2, 9, dist * 1.0, 0), (ctx.target, hero + 8, 8, dist * 1.03, end - s5)],
        45,
    )
    scene.camera = scene.objects["Shot_1_Unit"]
    if ctx.args.quick:
        scene.render.resolution_percentage = 40
    if _probe_frames(ctx, b.system["code"] + "_ad"):
        return
    frames_dir = _frames_dir(ctx, b.system["code"] + "_ad")
    stage.render_frames(frames_dir)
    vh = vh * scene.render.resolution_percentage // 100

    name = spec.SYSTEMS[ctx.key]["name"]
    captions = [
        (
            _secs(s1 + 10),
            _secs(s2 - 6),
            {"es": ("SmartPot", "Cultivo hidropónico inteligente"), "en": ("SmartPot", "Smart hydroponic growing")},
        ),
        (
            _secs(s2 + 18),
            _secs(s3 - 8),
            {"es": ("Modular por diseño", name["es"]), "en": ("Modular by design", name["en"])},
        ),
        (
            _secs(s3 + 14),
            _secs(s4 - 8),
            {
                "es": ("Mira cómo funciona por dentro", "Agua, nutrientes y datos de los sensores en tiempo real"),
                "en": ("See how it works inside", "Water, nutrients and sensor data in real time"),
            },
        ),
        (
            _secs(s4 + 14),
            _secs(s5 - 6),
            {
                "es": ("Riego, luz y ventilación automáticos", "El agente de SmartPot decide cuándo actuar"),
                "en": ("Automatic watering, light and airflow", "SmartPot's agent decides when to act"),
            },
        ),
        (_secs(s5 + 6), _secs(end), {"es": ("SmartPot", "smartpot.app"), "en": ("SmartPot", "smartpot.app")}),
    ]
    base = "SmartPot_{}_ad".format(b.system["code"])
    out = os.path.join(ctx.root, "videos")
    for lang in ("es", "en"):
        video.encode(
            frames_dir,
            os.path.join(out, "{}_{}.mp4".format(base, lang)),
            os.path.join(out, base + ".webp") if lang == "es" else None,
            FPS,
            captions,
            lang,
            "ad",
            vh,
            webp_width=640,
        )
    for frame, tag in ((60, "unit"), (200, "build"), (330, "xray"), (540, "hero")):
        video.poster(
            frames_dir, min(frame, end), os.path.join(ctx.args.build, "posters", "{}_{}.jpg".format(base, tag)), 1600
        )


# --- 3. Recursos web -----------------------------------------------------------------

PARTS = {
    "Pump": ("WATER_PUMP", "actuator", "Bomba de agua", "Water pump", ["WATER_PUMP"], []),
    "AirPump": (
        "WATER_PUMP",
        "actuator",
        "Bomba de aire (canal WATER_PUMP)",
        "Air pump (WATER_PUMP channel)",
        ["WATER_PUMP"],
        [],
    ),
    "LEDBar": ("UV_LIGHT", "actuator", "Iluminación LED", "LED grow light", ["UV_LIGHT"], []),
    "LEDPanel": ("UV_LIGHT", "actuator", "Panel LED", "LED grow panel", ["UV_LIGHT"], []),
    "ClipFan": ("FAN", "actuator", "Ventilador", "Fan", ["FAN"], []),
    "Humidifier": ("HUMIDIFIER", "actuator", "Humidificador", "Humidifier", ["HUMIDIFIER"], []),
    "Dosers": (
        "DOSERS",
        "actuator",
        "Dosificadores pH y nutrientes",
        "pH and nutrient dosers",
        ["PH_DOSER", "NUTRIENT_DOSER"],
        [],
    ),
    "ControlBox": ("CONTROL_UNIT", "controller", "Unidad de control", "Control unit", [], []),
    "BME280Shield": (
        "SENSOR_CLIMATE",
        "sensor",
        "Clima (BME280)",
        "Climate (BME280)",
        [],
        ["temperature", "humidity", "atmosphere"],
    ),
    "BH1750": ("SENSOR_LIGHT", "sensor", "Luz (BH1750)", "Light (BH1750)", [], ["brightness"]),
    "SoilProbe": ("SENSOR_SOIL", "sensor", "Humedad del sustrato", "Substrate moisture", [], ["soilMoisture"]),
    "ph": ("SENSOR_PH", "sensor", "Sonda de pH", "pH probe", [], ["ph"]),
    "tds": ("SENSOR_TDS", "sensor", "Sonda de TDS", "TDS probe", [], ["tds"]),
    "tank": ("RESERVOIR", "structure", "Depósito", "Reservoir", [], []),
}


def _group_probe(prefix, objs, coll):
    """Agrupa las piezas sueltas de una sonda bajo un vacío para etiquetarla."""
    if not objs:
        return None
    top = max(objs, key=lambda o: o.matrix_world.translation.z)
    empty = bpy.data.objects.new(prefix + "_probe", None)
    coll.objects.link(empty)
    empty.location = top.matrix_world.translation.copy()
    bpy.context.view_layer.update()
    for o in objs:
        world = o.matrix_world.copy()
        o.parent = empty
        o.matrix_world = world
    return empty


def tag_parts(build):
    """Marca cada pieza interactiva con su identificador de la plataforma (glTF extras)."""
    probes = {"ph": [], "tds": []}
    for coll in (build.electronics, build.internals):
        for o in coll.objects:
            if o.parent is None:
                for key in probes:
                    if o.name.startswith(key + "_"):
                        probes[key].append(o)
    roots = []
    for key, objs in probes.items():
        g = _group_probe(key, objs, build.electronics)
        if g is not None:
            roots.append((g, key))
    for coll in (build.structure, build.hydraulics, build.internals, build.electronics):
        for o in coll.objects:
            if o.parent is not None:
                continue
            n = o.name.split(".")[0]
            for key in PARTS:
                if key in ("ph", "tds"):
                    continue
                if n == key or n.startswith(key) or (key == "tank" and n.endswith("_tank")):
                    roots.append((o, key))
                    break
    tagged, counts = [], {}
    for obj, key in roots:
        pid, kind, es, en, actuators, telemetry = PARTS[key]
        counts[pid] = counts.get(pid, 0) + 1
        uid = pid if counts[pid] == 1 else "{}_{}".format(pid, counts[pid])
        obj["smartpot"] = {
            "id": uid,
            "part": pid,
            "kind": kind,
            "label_es": es,
            "label_en": en,
            "actuators": actuators,
            "telemetry": telemetry,
        }
        tagged.append((obj, uid, pid, kind, es, en, actuators, telemetry))
    return tagged


def _box(obj):
    """Caja envolvente (m) de una pieza con todos sus hijos de malla."""
    pts = []
    dg = bpy.context.evaluated_depsgraph_get()
    for o in [obj] + list(obj.children_recursive):
        if o.type != "MESH":
            continue
        ev = o.evaluated_get(dg)
        pts += [tuple(ev.matrix_world @ Vector(c)) for c in ev.bound_box]
    if not pts:
        p = obj.matrix_world.translation
        return p.copy(), p.copy()
    return Vector(map(min, *pts)), Vector(map(max, *pts))


def _anchor(obj):
    lo, hi = _box(obj)
    return (lo + hi) / 2


def _visible(scene, cam, point, owner, box, pad=0.03):
    """Visible si el rayo desde la cámara llega a la pieza (o choca dentro de su caja, p. ej. la tapa del depósito)."""
    dg = bpy.context.evaluated_depsgraph_get()
    origin = cam.matrix_world.translation
    direction = point - origin
    hit, loc, _n, _i, obj, _m = scene.ray_cast(dg, origin, direction.normalized(), distance=direction.length * 1.02)
    if not hit:
        return True
    family = {owner.name} | {c.name for c in owner.children_recursive}
    lo, hi = box
    inside = all(lo[i] - pad <= loc[i] <= hi[i] + pad for i in range(3))
    return obj.original.name in family or inside


def web(ctx):
    """GLB etiquetados (hardware y cada cultivo), giro de 360° en cuadros transparentes y puntos interactivos."""
    b, lib = ctx.build, ctx.lib
    code = b.system["code"]
    scene = bpy.context.scene
    tagged = tag_parts(b)
    out = os.path.join(ctx.root, "web", code)
    os.makedirs(out, exist_ok=True)
    frames_n = 24 if not ctx.args.quick else 4
    size = (720, 900) if not ctx.args.quick else (360, 450)

    # Giro de 360°: cámara y luces giran juntas alrededor del sistema; piso que solo capta sombras.
    ctx.studio_obj = ctx.studio
    for o in ctx.studio.objects:
        if o.type == "MESH":
            o.hide_render = True
    stage.shadow_floor(lib, (ctx.centre.x, ctx.centre.y))
    stage.realistic(ctx.args.web_samples, size)
    scene.render.film_transparent = True
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.use_persistent_data = True
    cam = stage.camera("Cam_Spin", 50)
    scene.camera = cam
    dist = 0.0
    for yaw in range(0, 360, 30):
        dist = max(dist, stage.fit(cam, ctx.target, yaw, 12, ctx.lo_all, ctx.hi_all, 0.05))
    stage.aim(cam, ctx.target, 0, 12, dist)
    pivot = stage.rig([ctx.studio], (ctx.centre.x, ctx.centre.y, 0), "SpinRig")
    world = cam.matrix_world.copy()
    cam.parent = pivot
    cam.matrix_world = world
    anchors = {uid: (obj, _anchor(obj), _box(obj)) for obj, uid, *_ in tagged}
    parts = [
        {"id": uid, "part": pid, "kind": kind, "label": {"es": es, "en": en}, "actuators": acts, "telemetry": tel}
        for _o, uid, pid, kind, es, en, acts, tel in tagged
    ]
    spins = {}
    for crop in ctx.crops:
        show(b, crop)
        spin_dir = os.path.join(out, "spin", crop.lower())
        os.makedirs(spin_dir, exist_ok=True)
        frames = []
        for k in range(frames_n):
            yaw = 360.0 * k / frames_n
            pivot.rotation_euler = (0, 0, math.radians(yaw))
            bpy.context.view_layer.update()
            png = os.path.join(ctx.args.build, "spin", code, crop.lower(), "{:02d}.png".format(k))
            stage.render(png)
            webp = os.path.join(spin_dir, "{:02d}.webp".format(k))
            os.system('magick "{}" -quality 84 -define webp:alpha-quality=90 "{}"'.format(png, webp))
            spots = []
            for uid, (obj, point, box) in anchors.items():
                p = world_to_camera_view(scene, cam, point)
                if p.z <= 0 or not (0 <= p.x <= 1 and 0 <= p.y <= 1):
                    continue
                spots.append(
                    {
                        "id": uid,
                        "x": round(p.x, 4),
                        "y": round(1 - p.y, 4),
                        "visible": _visible(scene, cam, point, obj, box),
                    }
                )
            frames.append({"file": "spin/{}/{:02d}.webp".format(crop.lower(), k), "yaw": yaw, "hotspots": spots})
        spins[crop] = frames
    pivot.rotation_euler = (0, 0, 0)

    # GLB: piezas con extras, materiales simples y compresión Draco.
    from . import webexport

    webexport.prepare(b)
    hardware = [b.structure, b.hydraulics, b.electronics, b.internals]
    glbs = {"hardware": webexport.export(hardware, os.path.join(out, "{}_hardware.glb".format(code)))}
    for crop in ctx.crops:
        show(b, crop)
        glbs[crop] = webexport.export([b.plants[crop]], os.path.join(out, "{}_{}.glb".format(code, crop.lower())))

    def gl(v):  # Blender (Z arriba, m) -> glTF (Y arriba, m)
        return [round(v.x, 4), round(v.z, 4), round(-v.y, 4)]

    def gl_box(lo, hi):
        return {
            "min": [round(lo.x, 4), round(lo.z, 4), round(-hi.y, 4)],
            "max": [round(hi.x, 4), round(hi.z, 4), round(-lo.y, 4)],
        }

    manifest = {
        "system": ctx.key,
        "code": code,
        "form": b.system["form"],
        "name": b.system["name"],
        "crops": ctx.crops,
        "units": "m",
        "up": "+Y",
        "glb": {k: os.path.basename(v) for k, v in glbs.items()},
        "parts": [dict(p, anchor=gl(anchors[p["id"]][1]), box=gl_box(*anchors[p["id"]][2])) for p in parts],
        "spin": {
            "frames": frames_n,
            "size": list(size),
            "camera": {"elevation_deg": 12, "lens_mm": 50},
            "crops": spins,
        },
        "author": spec.DRAWN_BY,
        "company": spec.COMPANY,
    }
    with open(os.path.join(out, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2, ensure_ascii=False)
    print("WEB", out)
