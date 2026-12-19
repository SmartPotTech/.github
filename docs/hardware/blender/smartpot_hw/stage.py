"""Studio, lights, cameras and render settings (realistic, video and drawing modes)."""

import json
import math
import os

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Euler, Vector

from . import geo, mat


def bounds(collections, exclude=()):
    """Caja envolvente en mm de los objetos visibles de las colecciones dadas."""
    lo = Vector((1e9, 1e9, 1e9))
    hi = Vector((-1e9, -1e9, -1e9))
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for coll in collections:
        for obj in coll.all_objects:
            if obj.type not in {"MESH", "CURVE", "FONT"} or any(obj.name.startswith(e) for e in exclude):
                continue
            ev = obj.evaluated_get(depsgraph)
            if obj.type == "MESH":
                points = [Vector(c) for c in ev.bound_box]
            else:
                # El bound_box de curvas y textos evaluados no es fiable en 5.3: se usan sus vértices.
                mesh = ev.to_mesh()
                points = [v.co.copy() for v in mesh.vertices]
                ev.to_mesh_clear()
            for corner in points:
                w = ev.matrix_world @ corner
                lo = Vector(map(min, lo, w))
                hi = Vector(map(max, hi, w))
    return lo / geo.MM, hi / geo.MM


def studio(lib, centre, size, mood="light"):
    """Ciclorama curvo detrás del sistema, piso continuo y luces de área (claro técnico u oscuro de anuncio)."""
    coll = geo.collection("Studio")
    geo.use(coll)
    prof = [(-9000, 0), (2600, 0)]
    for k in range(1, 13):
        a = math.pi / 2 * k / 12
        prof.append((2600 + 2400 * math.sin(a), 2400 * (1 - math.cos(a))))
    prof.append((5000, 20000))
    verts, faces = [], []
    for x in (-40000, 40000):
        for y, z in prof:
            verts.append((geo.m(x), geo.m(y + centre[1]), geo.m(z)))
    n = len(prof)
    for i in range(n - 1):
        faces.append((i, i + 1, n + i + 1, n + i))
    dark = mood == "dark"
    cyc = geo.from_data("cyclorama", verts, faces, lib["floor_dark" if dark else "floor"], smooth=True)
    cyc.data.materials.append(lib["wall_dark" if dark else "wall"])
    for poly in cyc.data.polygons:
        # En el estudio oscuro la curva es mate: un piso brillante reflejaría los contraluces como franjas.
        if poly.center.z > (0.05 if dark else 1.2):
            poly.material_index = 1

    s = max(size) / 2000.0
    cx, cy, cz = centre
    white = (1.0, 1.0, 1.0)
    if dark:
        # Anuncio: clave suave y fría, contraluces de marca (verde hoja y azul agua) y cenital tenue.
        lights = [
            ("key", (-3000, -3400, 2600), 900, (2600, 1400), (0.92, 0.97, 1.0)),
            ("rim_green", (3000, 2200, 1700), 1500, (500, 3600), mat.srgb("#00B074")[:3]),
            ("rim_blue", (-3200, 2300, 1900), 1300, (500, 3600), mat.srgb("#2D9CDB")[:3]),
            ("top", (0, 300, 4300), 130, (1800, 1800), white),
        ]
    else:
        lights = [
            ("key", (-3300, -3600, 3500), 1750, (3200, 2200), white),
            ("fill", (3900, -2700, 1500), 520, (3000, 3000), white),
            ("top", (0, 400, 4300), 460, (2600, 2600), white),
            ("rim", (2700, 2500, 2700), 650, (1300, 1300), white),
        ]
    for name, offset, power, (sx, sy), colour in lights:
        data = bpy.data.lights.new(name, "AREA")
        data.shape = "RECTANGLE"
        data.size, data.size_y = geo.m(sx * s), geo.m(sy * s)
        data.energy = power * s * s
        data.color = colour
        obj = bpy.data.objects.new(name, data)
        geo.link(obj)
        obj.location = geo.v3((cx + offset[0] * s, cy + offset[1] * s, cz * 0.4 + offset[2] * s))
        direction = geo.v3(centre) - obj.location
        obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()

    for obj in coll.objects:
        if obj.type == "LIGHT":
            obj["studio_light"] = True
    world = bpy.data.worlds.new("Studio")
    if world.node_tree is None:
        world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (0.012, 0.016, 0.015, 1) if dark else (0.66, 0.68, 0.7, 1)
    bg.inputs["Strength"].default_value = 1.0 if dark else 0.32
    bpy.context.scene.world = world
    return coll


def camera(name, lens=50):
    data = bpy.data.cameras.new(name)
    data.lens = lens
    data.sensor_width = 36
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def aim(cam, target, yaw, elev, distance):
    """Ubica la cámara alrededor de target (mm): yaw desde el frente (-Y) hacia +X, elevación en grados."""
    y, e = math.radians(yaw), math.radians(elev)
    offset = Vector((math.sin(y) * math.cos(e), -math.cos(y) * math.cos(e), math.sin(e))) * distance
    cam.location = geo.v3(Vector(target) + offset)
    cam.rotation_euler = (geo.v3(target) - cam.location).to_track_quat("-Z", "Y").to_euler()


def fit(cam, target, yaw, elev, lo, hi, margin=0.06):
    """Busca la distancia mínima a la que la caja lo..hi entra en el cuadro con margen."""
    scene = bpy.context.scene
    corners = [Vector((x, y, z)) for x in (lo.x, hi.x) for y in (lo.y, hi.y) for z in (lo.z, hi.z)]
    near, far = 500.0, 30000.0
    for _ in range(40):
        mid = (near + far) / 2
        aim(cam, target, yaw, elev, mid)
        bpy.context.view_layer.update()
        ok = True
        for c in corners:
            p = world_to_camera_view(scene, cam, geo.v3(c))
            if not (margin <= p.x <= 1 - margin and margin <= p.y <= 1 - margin) or p.z <= 0:
                ok = False
                break
        if ok:
            far = mid
        else:
            near = mid
    aim(cam, target, yaw, elev, far)
    return far


def gpu():
    # SMARTPOT_DEVICE=CPU deja la GPU libre para otro render (por ejemplo, un carril EEVEE en paralelo).
    if os.environ.get("SMARTPOT_DEVICE", "").upper() == "CPU":
        return "CPU"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = kind
            prefs.refresh_devices()
        except TypeError:
            continue
        found = False
        for dev in prefs.devices:
            dev.use = dev.type == kind
            found = found or dev.use
        if found:
            return kind
    return "CPU"


def realistic(samples=256, res=(1440, 1800)):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    device = gpu()
    scene.cycles.device = "GPU" if device != "CPU" else "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.015
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.max_bounces = 10
    scene.cycles.transmission_bounces = 10
    scene.cycles.transparent_max_bounces = 16
    scene.cycles.caustics_reflective = False
    scene.cycles.caustics_refractive = False
    scene.render.resolution_x, scene.render.resolution_y = res
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    scene.render.use_freestyle = False
    _colour("AgX", "AgX - Medium High Contrast")
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    threads = int(os.environ.get("SMARTPOT_THREADS", "0") or 0)
    if threads > 0:
        scene.render.threads_mode = "FIXED"
        scene.render.threads = threads
    return device


def realtime(res=(1280, 720), samples=32):
    """EEVEE para los videos: trazado de rayos de pantalla y sombras suaves."""
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    ee = scene.eevee
    for attr, value in (
        ("taa_render_samples", samples),
        ("use_raytracing", True),
        ("use_shadows", True),
        ("shadow_ray_count", 1),
        ("shadow_step_count", 6),
        ("use_fast_gi", True),
    ):
        if hasattr(ee, attr):
            setattr(ee, attr, value)
    scene.render.resolution_x, scene.render.resolution_y = res
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    scene.render.use_freestyle = False
    _colour("AgX", "AgX - Medium High Contrast")
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"


def _colour(view, look):
    vs = bpy.context.scene.view_settings
    try:
        vs.view_transform = view
    except TypeError:
        pass
    try:
        vs.look = look
    except TypeError:
        vs.look = "None"


def render(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bpy.context.scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    print("RENDERED", path)


def turntable(cam, target, elev, distance, frames, start_yaw=0.0):
    """Anima la cámara en una vuelta completa alrededor del sistema."""
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = 1, frames
    for f in range(1, frames + 1):
        aim(cam, target, start_yaw + 360.0 * (f - 1) / frames, elev, distance)
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_euler", frame=f)
    _linear(cam)


def flythrough(cam, keys, frames):
    """Recorrido: keys = [(target, yaw, elev, distance, lens), ...] repartidos en frames cuadros."""
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = 1, frames
    seg = (frames - 1) / (len(keys) - 1)
    for i, (target, yaw, elev, distance, lens) in enumerate(keys):
        f = int(round(1 + i * seg))
        aim(cam, target, yaw, elev, distance)
        cam.data.lens = lens
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_euler", frame=f)
        cam.data.keyframe_insert("lens", frame=f)


def _linear(obj):
    anim = obj.animation_data
    if anim and anim.action:
        for fc in _fcurves(anim.action):
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"


def _fcurves(action):
    if hasattr(action, "fcurves"):
        return action.fcurves
    out = []
    for layer in getattr(action, "layers", []):
        for strip in layer.strips:
            for bag in strip.channelbags:
                out.extend(bag.fcurves)
    return out


def render_frames(directory):
    os.makedirs(directory, exist_ok=True)
    for name in os.listdir(directory):
        if name.startswith("f_") and name.endswith(".png"):
            os.remove(os.path.join(directory, name))
    scene = bpy.context.scene
    scene.render.filepath = os.path.join(directory, "f_")
    bpy.ops.render.render(animation=True)
    print("FRAMES", directory)


# --- Modo plano --------------------------------------------------------------------

PX_PER_MM = 24  # resolución de las vistas: 24 px por mm de papel (≈ 610 ppp)


def plan_mode(hide, internals):
    """Blanco plano + Freestyle: líneas visibles negras y piezas internas en trazo discontinuo."""
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = 8
    _colour("Standard", "None")
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    for coll in hide:
        coll.hide_render = True
    vl = bpy.context.view_layer
    vl.material_override = mat.flat_white()
    for obj in bpy.data.objects:
        for mod in obj.modifiers:
            if mod.name.startswith("Bevel") or mod.type == "SUBSURF":
                mod.show_render = False
    scene.render.use_freestyle = True
    scene.render.line_thickness_mode = "ABSOLUTE"
    scene.render.line_thickness = 1.0
    vl.use_freestyle = True
    fs = vl.freestyle_settings
    fs.crease_angle = math.radians(140)
    fs.use_smoothness = False
    while fs.linesets:
        fs.linesets.remove(fs.linesets[0])
    vis = fs.linesets.new("Visible")
    vis.select_by_visibility = True
    vis.visibility = "VISIBLE"
    vis.select_by_edge_types = True
    vis.select_silhouette = vis.select_border = vis.select_crease = True
    ls = vis.linestyle
    ls.color = (0.05, 0.07, 0.06)
    ls.thickness = 0.3 * PX_PER_MM / 2
    ls.caps = "ROUND"
    hid = fs.linesets.new("Hidden")
    hid.select_by_visibility = True
    hid.visibility = "HIDDEN"
    hid.select_by_edge_types = True
    hid.select_silhouette = hid.select_border = True
    hid.select_crease = False
    hid.select_by_collection = True
    hid.collection = internals
    hl = bpy.data.linestyles.new("HiddenStyle")
    hid.linestyle = hl
    hl.color = (0.35, 0.4, 0.38)
    hl.thickness = 0.18 * PX_PER_MM / 2
    hl.use_dashed_line = True
    hl.dash1, hl.gap1 = int(2.2 * PX_PER_MM / 2), int(1.2 * PX_PER_MM / 2)


VIEWS = {
    # vista: (rotación de cámara, función (x, y, z) -> (u, v), eje de profundidad)
    "front": ((90, 0, 0), lambda p: (p[0], p[2])),
    "top": ((0, 0, 0), lambda p: (p[0], p[1])),
    "left": ((90, 0, -90), lambda p: (-p[1], p[2])),
}


def ortho(view, lo, hi, scale, path, margin=60.0):
    """Vista ortogonal a escala 1:scale. Devuelve la correspondencia mundo (mm) ↔ imagen."""
    rot, project = VIEWS[view]
    pts = [project((x, y, z)) for x in (lo.x, hi.x) for y in (lo.y, hi.y) for z in (lo.z, hi.z)]
    u0 = min(p[0] for p in pts) - margin
    u1 = max(p[0] for p in pts) + margin
    v0 = min(p[1] for p in pts) - margin
    v1 = max(p[1] for p in pts) + margin
    res_x = int(math.ceil((u1 - u0) / scale * PX_PER_MM))
    res_y = int(math.ceil((v1 - v0) / scale * PX_PER_MM))
    u1 = u0 + res_x / PX_PER_MM * scale
    v1 = v0 + res_y / PX_PER_MM * scale
    cam = camera("Cam_" + view)
    cam.data.type = "ORTHO"
    cam.data.sensor_fit = "HORIZONTAL"
    cam.data.ortho_scale = geo.m(u1 - u0)
    cam.data.clip_start = 0.01
    cam.data.clip_end = 100
    cu, cv = (u0 + u1) / 2, (v0 + v1) / 2
    far = 20000.0
    if view == "front":
        loc = (cu, lo.y - far / 4, cv)
    elif view == "top":
        loc = (cu, cv, hi.z + far / 4)
    else:
        loc = (lo.x - far / 4, -cu, cv)
    cam.location = geo.v3(loc)
    cam.rotation_euler = Euler([math.radians(a) for a in rot], "XYZ")
    scene = bpy.context.scene
    scene.camera = cam
    scene.render.resolution_x, scene.render.resolution_y = res_x, res_y
    render(path)
    return {
        "view": view,
        "file": os.path.basename(path),
        "u0": u0,
        "u1": u1,
        "v0": v0,
        "v1": v1,
        "scale": scale,
        "px_per_mm": PX_PER_MM,
        "res": [res_x, res_y],
    }


def write_json(path, data):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)


# --- Animación ---------------------------------------------------------------------


def roots(collections):
    """Objetos sin padre de las colecciones (sin repetir)."""
    seen, out = set(), []
    for coll in collections:
        for obj in coll.all_objects:
            if obj.parent is None and obj.name not in seen:
                seen.add(obj.name)
                out.append(obj)
    return out


def rig(collections, pivot_mm, name="Turntable"):
    """Cuelga el sistema de un vacío en pivot_mm para girarlo o moverlo como una sola pieza."""
    pivot = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(pivot)
    pivot.location = geo.v3(pivot_mm)
    bpy.context.view_layer.update()
    for obj in roots(collections):
        world = obj.matrix_world.copy()
        obj.parent = pivot
        obj.matrix_world = world
    return pivot


def spin(pivot, frames, reverse=False):
    """Una vuelta completa en frames cuadros, en bucle sin salto."""
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = 1, frames
    pivot.rotation_euler = (0, 0, 0)
    pivot.keyframe_insert("rotation_euler", index=2, frame=1)
    pivot.rotation_euler = (0, 0, -math.tau if reverse else math.tau)
    pivot.keyframe_insert("rotation_euler", index=2, frame=frames + 1)
    _linear(pivot)


def grow(objects, first, last, start=0.12):
    """Crecimiento: cada planta pasa de start a su tamaño final entre first y last (con desfase)."""
    for k, obj in enumerate(objects):
        final = obj.scale.copy()
        lag = (k * 7) % 11
        obj.scale = final * start
        obj.keyframe_insert("scale", frame=first + lag)
        obj.scale = final
        obj.keyframe_insert("scale", frame=last + lag)


def ease(obj):
    anim = obj.animation_data
    if anim and anim.action:
        for fc in _fcurves(anim.action):
            for kp in fc.keyframe_points:
                kp.interpolation = "BEZIER"
                kp.easing = "AUTO"


def glow(strength=0.6, threshold=1.2, size=7):
    """Resplandor suave de las fuentes emisivas (compositor)."""
    scene = bpy.context.scene
    try:
        tree = bpy.data.node_groups.new("Glow", "CompositorNodeTree")
        tree.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        rl = tree.nodes.new("CompositorNodeRLayers")
        g = tree.nodes.new("CompositorNodeGlare")
        for value in ("Bloom", "BLOOM", "Fog Glow", "FOG_GLOW"):
            try:
                g.inputs["Type"].default_value = value
                break
            except (TypeError, ValueError):
                continue
        g.inputs["Threshold"].default_value = threshold
        g.inputs["Strength"].default_value = strength
        try:
            g.inputs["Size"].default_value = size / 10.0
        except (TypeError, ValueError):
            pass
        out = tree.nodes.new("NodeGroupOutput")
        tree.links.new(rl.outputs["Image"], g.inputs["Image"])
        tree.links.new(g.outputs[0], out.inputs[0])
        scene.compositing_node_group = tree
        scene.render.use_compositing = True
        return True
    except (AttributeError, KeyError, RuntimeError, TypeError) as exc:
        print("WARNING glow disabled:", exc)
        return False


def no_glow():
    scene = bpy.context.scene
    if hasattr(scene, "compositing_node_group"):
        scene.compositing_node_group = None


def shadow_floor(lib, centre, radius_mm=4000):
    """Disco de piso que solo captura sombras (para recortes con fondo transparente)."""
    obj = geo.cylinder("shadow_floor", radius_mm * 2, 2, (centre[0], centre[1], -1), lib["shadow_catcher"], 64)
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    bpy.context.scene.collection.objects.link(obj)
    obj.is_shadow_catcher = True
    return obj


def dof(cam, target_mm, fstop=2.8):
    """Profundidad de campo con foco en un vacío: sigue al objetivo aunque la cámara se mueva."""
    focus = bpy.data.objects.new(cam.name + "_focus", None)
    bpy.context.scene.collection.objects.link(focus)
    focus.location = geo.v3(target_mm)
    cam.data.dof.use_dof = True
    cam.data.dof.focus_object = focus
    cam.data.dof.aperture_fstop = fstop
