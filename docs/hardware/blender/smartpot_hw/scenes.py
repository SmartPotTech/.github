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
    # Con SMARTPOT_RESUME=1 se conservan los cuadros hechos para retomar un render cortado.
    if os.path.isdir(d) and os.environ.get("SMARTPOT_RESUME") != "1":
        shutil.rmtree(d)
    return d


def _probe_frames(ctx, key):
    """Con --frames solo renderiza esos cuadros sueltos (para revisar sin hacer el video entero)."""
    if not ctx.args.frames:
        return False
    scene = bpy.context.scene
    out = os.path.join(ctx.args.build, "probe", key)
    os.makedirs(out, exist_ok=True)
    picks = [tuple(float(v) for v in xy.split(",")) for xy in os.environ.get("SMARTPOT_PICK", "").split(";") if xy]
    for f in [int(x) for x in ctx.args.frames.split(",")]:
        scene.frame_set(f)
        for x, y in picks:
            print("PICK", f, x, y, _pick(scene, x, y))
        stage.render(os.path.join(out, "f_{:04d}.png".format(f)))
    return True


def _pick(scene, x, y):
    """Objetos que atraviesa el rayo de la cámara por el punto (x, y) del cuadro (0..1 desde arriba a la izquierda)."""
    from bpy_extras.view3d_utils import region_2d_to_vector_3d  # noqa: F401  (solo para comprobar que existe)

    cam = scene.camera
    dg = bpy.context.evaluated_depsgraph_get()
    frame = cam.data.view_frame(scene=scene)
    tr, br, bl, tl = [cam.matrix_world @ v for v in frame]
    top = tl.lerp(tr, x)
    bottom = bl.lerp(br, x)
    target = top.lerp(bottom, y)
    origin = cam.matrix_world.translation
    direction = (target - origin).normalized()
    names = []
    start = origin.copy()
    for _ in range(8):
        hit, loc, _n, _i, obj, _m = scene.ray_cast(dg, start, direction)
        if not hit:
            break
        m = obj.active_material
        names.append("{}[{}|x={} s={}]".format(obj.name, m.name if m else "-", obj.get("xray"), obj.get("solid")))
        start = loc + direction * 0.0005
    return names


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
    fmt = ctx.args.format
    stage.realtime(stage.FORMATS[fmt])
    cam = stage.camera("Cam_Assembly", 42)
    scene.camera = cam
    _step_camera(ctx, cam, steps, marks, total, hold)
    if ctx.args.quick:
        scene.render.resolution_percentage = 50
    key = "{}_assembly_{}".format(b.system["code"], fmt)
    if _probe_frames(ctx, key):
        return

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
    steps_dir = os.path.join(ctx.args.build, "steps", b.system["code"])
    # Solo los cuadros clave de la lámina: el video completo puede hacerse en otro equipo.
    if ctx.args.steps_only:
        for item in index:
            item["file"] = "step_{}.png".format(item["step"])
            scene.frame_set(item["frame"])
            stage.render(os.path.join(steps_dir, item["file"]))
        stage.write_json(
            os.path.join(steps_dir, "steps.json"), {"code": b.system["code"], "crop": crop, "steps": index}
        )
        return
    frames_dir = _frames_dir(ctx, key)
    stage.render_frames(frames_dir)
    name = "SmartPot_{}_assembly_{}".format(b.system["code"], fmt)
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
        )
    # Cuadros clave para la lámina de secuencia de armado (del formato horizontal).
    if fmt != "desktop":
        return
    os.makedirs(steps_dir, exist_ok=True)
    for item in index:
        src = os.path.join(frames_dir, "f_{:04d}.png".format(item["frame"]))
        item["file"] = "step_{}.png".format(item["step"])
        shutil.copyfile(src, os.path.join(steps_dir, item["file"]))
    stage.write_json(os.path.join(steps_dir, "steps.json"), {"code": b.system["code"], "crop": crop, "steps": index})


def _step_camera(ctx, cam, steps, marks, total, hold):
    """Cámara que se acerca a las piezas de cada paso mientras llegan y al final vuelve al conjunto armado.

    Un empty de mira con Track-To orienta la cámara (sin saltos de ángulo); el encuadre de cada paso sale de la caja
    de sus piezas ya armadas, con un mínimo de contexto para que se entienda dónde van.
    """
    scene = bpy.context.scene
    yaw0 = ctx.build.hero["yaw"]
    scene.frame_set(total)
    bpy.context.view_layer.update()
    b = ctx.build
    every = stage.hull([b.structure, b.hydraulics, b.electronics, b.internals, b.plants[ctx.crops[0]]])
    wide = stage.fit(cam, ctx.target, yaw0, 14, ctx.lo_all, ctx.hi_all, 0.05, points=every)
    order = [s for s in anim.STEPS if s in marks]
    keys = [(1, Vector(ctx.target), yaw0 - 18, 18, wide)]
    for i, step in enumerate(order):
        pts = stage.hull_objects(steps[step])
        if not pts:
            continue
        lo = Vector([min(p[k] for p in pts) for k in range(3)])
        hi = Vector([max(p[k] for p in pts) for k in range(3)])
        centre = (lo + hi) / 2
        yaw = yaw0 - 14 + 28 * i / max(1, len(order) - 1)
        elev = 22 if step in ("reservoir", "hydraulics") else 15
        # Margen amplio: la pieza llega con algo del sistema alrededor para que se entienda dónde va.
        d = stage.fit(cam, tuple(centre), yaw, elev, lo, hi, 0.14, points=pts)
        d = min(max(d, wide * 0.38), wide * 0.92)
        a, z = marks[step]
        keys.append((a + 16, centre, yaw, elev, d))
        keys.append((z + hold - 1, centre, yaw + 4, elev - 2, d * 0.94))
    keys.append((total, Vector(ctx.target), yaw0 + 10, 12, wide))
    scene.frame_set(1)
    aim = bpy.data.objects.new(cam.name + "_aim", None)
    scene.collection.objects.link(aim)
    for f, target, yaw, elev, d in keys:
        stage.aim(cam, tuple(target), yaw, elev, d)
        cam.keyframe_insert("location", frame=f)
        aim.location = geo.v3(tuple(target))
        aim.keyframe_insert("location", frame=f)
    con = cam.constraints.new("TRACK_TO")
    con.target = aim
    con.track_axis = "TRACK_NEGATIVE_Z"
    con.up_axis = "UP_Y"
    stage.ease(cam)
    stage.ease(aim)


# --- 2. Comercial: ver advert.py ---------------------------------------------------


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


# --- 4. Visor web por modos ----------------------------------------------------------

MODES = ("solid", "exploded", "xray")


def _explode_moves(b, centre):
    """Desplazamiento en mm de cada pieza raíz en la vista explosionada (una fracción del vuelo del armado).

    Cables y mangueras se ocultan: separados de sus piezas solo ensucian la vista.
    """
    moves, hidden = {}, []
    for step, objs in anim.classify(b).items():
        for obj in objs:
            if obj.type == "CURVE" or step == "wiring":
                hidden.append(obj)
                continue
            moves[obj] = anim._offset("growing" if step == "plants" else step, obj, centre, "tech") * 0.42
    return moves, hidden


def _apply_moves(moves, hidden, sign):
    for obj, off in moves.items():
        obj.location += off * geo.MM * sign
    for obj in hidden:
        obj.hide_render = sign > 0
    bpy.context.view_layer.update()


def web_modes(ctx):
    """Visor web: giro de 360° en tres modos (sólido, explosionado y rayos X) con el mismo encuadre.

    Los modos comparten cámara y número de cuadro, así que la página cambia de modo sin saltos. Cada cuadro guarda la
    posición en pantalla de cada pieza etiquetada y si se ve.
    """
    from . import advert, fx

    b = ctx.build
    code, crop = b.system["code"], ctx.crops[0]
    scene = bpy.context.scene
    show(b, crop)
    tagged = tag_parts(b)
    quick = ctx.args.quick
    frames_n = 4 if quick else 36
    size = (320, 400) if quick else (960, 1200)
    stage.realtime(size, samples=ctx.args.ad_samples)
    scene.render.film_transparent = False
    cam = stage.camera("Cam_Modes", 50)
    scene.camera = cam

    # Un solo encuadre que contiene el sistema armado y explosionado desde cualquier ángulo.
    colls = [b.structure, b.hydraulics, b.electronics, b.internals, b.plants[crop]]
    moves, hidden = _explode_moves(b, ctx.centre)
    pts = stage.hull(colls)
    _apply_moves(moves, hidden, 1)
    pts += stage.hull(colls)
    _apply_moves(moves, hidden, -1)
    lo = Vector([min(p[i] for p in pts) for i in range(3)])
    hi = Vector([max(p[i] for p in pts) for i in range(3)])
    target = tuple((lo + hi) / 2)
    dist = 0.0
    for yaw in range(0, 360, 30):
        dist = max(dist, stage.fit(cam, target, yaw, 12, lo, hi, 0.035, points=pts))
    stage.aim(cam, target, 0, 12, dist)
    pivot = stage.rig([ctx.studio], (ctx.centre.x, ctx.centre.y, 0), "ModesRig")
    world = cam.matrix_world.copy()
    cam.parent = pivot
    cam.matrix_world = world

    out = os.path.join(ctx.root, "web", code)
    modes = {}
    for mode in MODES:
        if mode == "exploded":
            _apply_moves(moves, hidden, 1)
        if mode == "xray":
            # Plano de corte bajo el piso: todo lo que tiene material fantasma queda en rayos X.
            coll = geo.collection("ModesFX")
            geo.use(coll)
            cut = bpy.data.objects.new("CutPlane", None)
            scene.collection.objects.link(cut)
            cut.location = geo.v3((0, 0, ctx.lo_all.z - 2000))
            fx.ghost(advert.ghost_shells(b, b.box), cut)
            advert.ghost_water(ctx, cut, coll)
            if ctx.key == "pot":
                advert._soil_fill(b, ctx.lib, cut, coll)
        anchors = {uid: (obj, _anchor(obj), _box(obj)) for obj, uid, *_ in tagged}
        frames = []
        for k in range(frames_n):
            yaw = 360.0 * k / frames_n
            pivot.rotation_euler = (0, 0, math.radians(yaw))
            bpy.context.view_layer.update()
            png = os.path.join(ctx.args.build, "modes", code, mode, "{:02d}.png".format(k))
            stage.render(png)
            rel = "modes/{}/{:02d}.webp".format(mode, k)
            os.makedirs(os.path.dirname(os.path.join(out, rel)), exist_ok=True)
            os.system('magick "{}" -quality 80 -define webp:method=6 "{}"'.format(png, os.path.join(out, rel)))
            spots = []
            for uid, (obj, point, box) in anchors.items():
                if obj.hide_render:
                    continue
                pt = world_to_camera_view(scene, cam, point)
                if pt.z <= 0 or not (0 <= pt.x <= 1 and 0 <= pt.y <= 1):
                    continue
                seen = mode == "xray" or _visible(scene, cam, point, obj, box)
                spots.append({"id": uid, "x": round(pt.x, 4), "y": round(1 - pt.y, 4), "visible": seen})
            frames.append({"file": rel, "yaw": yaw, "hotspots": spots})
        modes[mode] = frames
        if mode == "exploded":
            _apply_moves(moves, hidden, -1)
        pivot.rotation_euler = (0, 0, 0)

    parts = [
        {"id": uid, "part": pid, "kind": kind, "label": {"es": es, "en": en}, "actuators": acts, "telemetry": tel}
        for _o, uid, pid, kind, es, en, acts, tel in tagged
    ]
    stage.write_json(
        os.path.join(out, "modes.json"),
        {
            "code": code,
            "crop": crop,
            "frames": frames_n,
            "size": list(size),
            "camera": {"elevation_deg": 12, "lens_mm": 50},
            "parts": parts,
            "modes": modes,
        },
    )
    print("WEB", out)
