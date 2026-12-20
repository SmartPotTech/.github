"""Assembly, x-ray, water flow, data pulses and power-on animations (technical videos and the ad)."""

import bpy
from mathutils import Vector

from . import geo, mat, spec

STEPS = ["frame", "reservoir", "growing", "hydraulics", "cups", "electronics", "wiring", "plants"]

CAPTIONS = {
    "frame": ("Estructura de aluminio 20×20", "20×20 aluminium frame"),
    "reservoir": ("Depósito de solución nutritiva", "Nutrient reservoir"),
    "growing": ("Módulo de cultivo", "Growing module"),
    "hydraulics": ("Bomba y circuito hidráulico", "Pump and plumbing"),
    "cups": ("Canastillas con sustrato", "Net cups with substrate"),
    "electronics": ("Unidad de control, sensores y actuadores", "Control unit, sensors and actuators"),
    "wiring": ("Cableado y mangueras de dosificación", "Wiring and dosing lines"),
    "plants": ("Cultivo", "Crop"),
}

_PREFIXES = ("pot_", "nft_", "tower_", "raft_")
_RESERVOIR = ("tank", "lid", "water", "lip")
_GROWING = ("tube", "cap", "saddle", "substrate", "column", "collar", "pocket", "board", "cage", "spray")
# Piezas que en rayos X se vuelven carcasa fantasma.
_SHELLS = ("tank", "lid", "tube", "cap", "column", "collar", "pocket", "cb_body", "cb_lid", "pot", "outlet")


def _base(name):
    n = name.split(".")[0]
    for p in _PREFIXES:
        if n.startswith(p):
            return n[len(p) :]
    return n


def classify(build, skip=()):
    """Reparte los objetos raíz del sistema en los pasos de armado."""
    steps = {k: [] for k in STEPS}
    plant_colls = list(build.plants.values())
    for coll in [build.structure, build.hydraulics, build.internals, build.electronics] + plant_colls:
        for obj in coll.objects:
            if obj.parent is not None or obj in skip:
                continue
            n = obj.name.split(".")[0]
            b = _base(n)
            if coll in plant_colls:
                step = "plants"
            elif n.startswith("cable") or (coll == build.electronics and obj.type == "CURVE"):
                step = "wiring"
            elif n.startswith(("ph_", "tds_")) or coll == build.electronics:
                step = "electronics"
            elif coll in (build.hydraulics, build.internals):
                step = "hydraulics"
            elif n.startswith("NetCup"):
                step = "cups"
            elif b.startswith(_RESERVOIR):
                step = "reservoir"
            elif b.startswith(_GROWING) or b == "pot":
                step = "growing"
            else:
                step = "frame"
            steps[step].append(obj)
    return steps


def _tree(obj):
    return [obj] + list(obj.children_recursive)


def _hide_until(obj, frame, until=None):
    """Oculta el objeto (y sus hijos) antes de frame y, si se da, desde until."""
    for o in _tree(obj):
        o.hide_render = True
        o.keyframe_insert("hide_render", frame=0)
        o.hide_render = False
        o.keyframe_insert("hide_render", frame=frame)
        if until is not None:
            o.hide_render = True
            o.keyframe_insert("hide_render", frame=until)
            o.hide_render = False


def _ease(obj, kind="EXPO", easing="EASE_OUT", data_path=None):
    anim = obj.animation_data
    if not (anim and anim.action):
        return
    from .stage import _fcurves

    for fc in _fcurves(anim.action):
        if data_path and fc.data_path != data_path:
            continue
        if fc.data_path == "hide_render":
            continue
        for kp in fc.keyframe_points:
            kp.interpolation = kind
            kp.easing = easing


def _offset(step, obj, centre, style):
    p = obj.matrix_world.translation / geo.MM
    radial = Vector((p.x - centre.x, p.y - centre.y, 0))
    radial = radial.normalized() if radial.length > 1 else Vector((0, -1, 0))
    if style == "ad":
        table = {
            "frame": radial * 900 + Vector((0, 0, 250)),
            "reservoir": Vector((0, -900, 0)),
            "growing": Vector((0, 0, 700)) + radial * 200,
            "hydraulics": Vector((0, 0, 400)),
            "cups": Vector((0, 0, 350)),
            "electronics": radial * 600 + Vector((0, 0, 120)),
        }
    else:
        table = {
            "frame": Vector((0, 0, 500)),
            "reservoir": Vector((0, -700, 0)),
            "growing": Vector((0, 0, 600)),
            "hydraulics": Vector((0, 0, 300)),
            "cups": Vector((0, 0, 260)),
            "electronics": radial * 450,
        }
    return table.get(step, Vector((0, 0, 300)))


def fly(obj, offset_mm, t0, t1, kind="EXPO"):
    final = obj.location.copy()
    obj.location = final + offset_mm * geo.MM
    obj.keyframe_insert("location", frame=t0)
    obj.location = final
    obj.keyframe_insert("location", frame=t1)
    _ease(obj, kind, "EASE_OUT", "location")
    _hide_until(obj, t0)


def draw(obj, t0, t1):
    """La curva (cable o manguera) se dibuja de un extremo al otro."""
    cu = obj.data
    cu.bevel_factor_mapping_end = "SPLINE"
    cu.bevel_factor_end = 0.0
    cu.keyframe_insert("bevel_factor_end", frame=t0)
    cu.bevel_factor_end = 1.0
    cu.keyframe_insert("bevel_factor_end", frame=t1)
    _hide_until(obj, t0)


def grow(obj, t0, t1, start=0.06):
    final = obj.scale.copy()
    obj.scale = final * start
    obj.keyframe_insert("scale", frame=t0)
    obj.scale = final
    obj.keyframe_insert("scale", frame=t1)
    _ease(obj, "SINE", "EASE_IN_OUT", "scale")
    _hide_until(obj, t0)


def assemble(steps, start, step_frames, centre, style="tech", order=None, stagger=0.55, kind="EXPO", hold=0):
    """Anima el armado paso a paso. Devuelve {paso: (inicio, fin)} y el cuadro final.

    hold deja cuadros quietos tras cada paso para leer el rótulo con el paso ya armado.
    """
    marks = {}
    f = start
    for step in order or STEPS:
        objs = steps.get(step, [])
        if not objs:
            continue
        frames = step_frames.get(step, 30) if isinstance(step_frames, dict) else step_frames
        objs = sorted(objs, key=lambda o: (round(o.matrix_world.translation.z, 2), o.matrix_world.translation.x))
        span = frames * stagger
        dur = max(6, frames - span)
        n = len(objs)
        for i, obj in enumerate(objs):
            t0 = int(round(f + (span * i / (n - 1) if n > 1 else 0)))
            t1 = int(round(t0 + dur))
            if step == "plants":
                grow(obj, t0, t1)
            elif obj.type == "CURVE":
                draw(obj, t0, t1)
            else:
                fly(obj, _offset(step, obj, centre, style), t0, t1, kind)
        marks[step] = (int(f), int(f + frames))
        f += frames + hold
    return marks, int(f)


# --- Rayos X -------------------------------------------------------------------------


def _xray_copy(material, color, edge):
    key = material.name + "_xray"
    if key in bpy.data.materials:
        return bpy.data.materials[key]
    m = material.copy()
    m.name = key
    nt = m.node_tree
    out = next(n for n in nt.nodes if n.bl_idname == "ShaderNodeOutputMaterial")
    link = next((lk for lk in nt.links if lk.to_socket == out.inputs["Surface"]), None)
    if link is None:
        return m
    src = link.from_socket
    nt.links.remove(link)
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.32
    power = nt.nodes.new("ShaderNodeMath")
    power.operation = "POWER"
    power.inputs[1].default_value = 1.6
    nt.links.new(lw.outputs["Facing"], power.inputs[0])
    gain = nt.nodes.new("ShaderNodeMath")
    gain.operation = "MULTIPLY_ADD"
    gain.inputs[1].default_value = edge
    gain.inputs[2].default_value = 0.04
    nt.links.new(power.outputs[0], gain.inputs[0])
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = mat.srgb(color)
    nt.links.new(gain.outputs[0], em.inputs["Strength"])
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    add = nt.nodes.new("ShaderNodeAddShader")
    nt.links.new(tr.outputs[0], add.inputs[0])
    nt.links.new(em.outputs[0], add.inputs[1])
    attr = nt.nodes.new("ShaderNodeAttribute")
    attr.attribute_type = "OBJECT"
    attr.attribute_name = "xray"
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(attr.outputs["Fac"], mix.inputs["Fac"])
    nt.links.new(src, mix.inputs[1])
    nt.links.new(add.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    # Mezcla y no tramado: en tramado EEVEE descarta la cara transparente junto con su emisión.
    m.surface_render_method = "BLENDED"
    if hasattr(m, "use_transparency_overlap"):
        m.use_transparency_overlap = False
    if hasattr(m, "use_transparent_shadow"):
        m.use_transparent_shadow = True
    return m


def shells(build, extra=()):
    """Carcasas que se vuelven fantasma: depósitos, tapas, tubos, columna, maceta y caja de control."""
    out = []
    colls = [build.structure, build.hydraulics, build.electronics]
    for coll in colls:
        for obj in list(coll.all_objects):
            if obj.type != "MESH":
                continue
            b = _base(obj.name)
            if b.startswith(_SHELLS) or obj.name.startswith(extra):
                out.append(obj)
    return out


def xray_setup(objs, color="#5FE3FF", edge=2.3):
    for obj in objs:
        obj["xray"] = 0.0
        for slot in obj.material_slots:
            if slot.material is not None:
                slot.material = _xray_copy(slot.material, color, edge)


def xray_key(objs, frame, value, ramp=14):
    """Pasa las carcasas a value en ramp cuadros a partir de frame."""
    for obj in objs:
        obj.keyframe_insert('["xray"]', frame=frame)
        obj["xray"] = value
        obj.keyframe_insert('["xray"]', frame=frame + ramp)
        _ease(obj, "SINE", "EASE_IN_OUT", '["xray"]')


# --- Flujo y pulsos ------------------------------------------------------------------


def path_from_points(name, points_mm):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.use_path = True
    sp = cu.splines.new("POLY")
    sp.points.add(len(points_mm) - 1)
    for p, xyz in zip(sp.points, points_mm):
        p.co = (*geo.v3(xyz), 1.0)
    obj = bpy.data.objects.new(name, cu)
    bpy.context.scene.collection.objects.link(obj)
    obj.hide_render = True
    obj.hide_viewport = True
    return obj


def axis_path(obj, reverse=False):
    """Camino recto a lo largo del eje Z local de un tubo o varilla (de su base a su extremo)."""
    dims = obj.data.vertices
    zs = [v.co.z for v in dims]
    a = obj.matrix_world @ Vector((0, 0, min(zs)))
    b = obj.matrix_world @ Vector((0, 0, max(zs)))
    pts = [tuple(a / geo.MM), tuple(b / geo.MM)]
    return path_from_points(obj.name + "_path", pts[::-1] if reverse else pts)


def curve_length(obj):
    total = 0.0
    for sp in obj.data.splines:
        total += sp.calc_length()
    return total * obj.matrix_world.to_scale().x / geo.MM


def _particle_mesh(name, d, elong=1.0):
    if name in bpy.data.meshes:
        return bpy.data.meshes[name]
    import bmesh

    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=8, radius=geo.m(d / 2))
    if elong != 1.0:
        bmesh.ops.scale(bm, vec=Vector((1, 1, elong)), verts=bm.verts)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.shade_smooth()
    return me


def stream(paths, t0, t1, material, speed=280.0, spacing=70.0, d=8.0, fps=24, elong=1.0, coll=None):
    """Partículas emisivas que recorren cada camino en bucle entre t0 y t1."""
    mesh = _particle_mesh("particle_{}_{}".format(material.name, d), d, elong)
    if not mesh.materials:
        mesh.materials.append(material)
    made = []
    for path in paths:
        length = max(curve_length(path), 1.0)
        n = max(2, int(length / spacing))
        period = max(8.0, length / speed * fps)
        for i in range(n):
            p = bpy.data.objects.new("flow", mesh)
            (coll or bpy.context.scene.collection).objects.link(p)
            con = p.constraints.new("FOLLOW_PATH")
            con.target = path
            con.use_fixed_location = True
            con.use_curve_follow = elong != 1.0
            con.forward_axis = "FORWARD_Z" if elong != 1.0 else "FORWARD_Y"
            phase = period * i / n
            con.offset_factor = 0.0
            con.keyframe_insert("offset_factor", frame=t0 - phase)
            con.offset_factor = 1.0
            con.keyframe_insert("offset_factor", frame=t0 - phase + period)
            from .stage import _fcurves

            for fc in _fcurves(p.animation_data.action):
                for kp in fc.keyframe_points:
                    kp.interpolation = "LINEAR"
                fc.modifiers.new("CYCLES")
            _hide_until(p, t0, t1)
            made.append(p)
    return made


def water_paths(build):
    """Caminos del agua: mangueras (curvas) y tubos rectos con el sentido del flujo."""
    paths = []
    for coll in (build.hydraulics, build.internals):
        for obj in list(coll.all_objects):
            n = obj.name.split(".")[0]
            if obj.type == "CURVE" and not n.startswith(("air_hose",)):
                paths.append(obj)
            elif obj.type == "MESH":
                b = _base(n)
                if b.startswith(("riser", "return", "manifold")) and not b.startswith("return_foot"):
                    paths.append(axis_path(obj))
    for obj in list(build.structure.all_objects):
        b = _base(obj.name.split(".")[0])
        if obj.type == "MESH" and b.startswith("tube"):
            paths.append(axis_path(obj, reverse=True))  # el agua entra por el extremo alto (+X)
        if obj.type == "MESH" and b.startswith("column"):
            paths.append(axis_path(obj, reverse=True))  # la torre riega desde arriba
    return paths


def air_paths(build):
    paths = []
    for coll in (build.hydraulics, build.internals):
        for obj in list(coll.all_objects):
            n = obj.name.split(".")[0]
            if obj.type == "CURVE" and n.startswith("air_hose"):
                paths.append(obj)
            if n.startswith("air_stone"):
                c = obj.matrix_world.translation / geo.MM
                for dx in (-120, -40, 40, 120):
                    paths.append(
                        path_from_points(
                            "bubbles", [(c.x + dx, c.y, c.z + 15), (c.x + dx * 1.1, c.y + 10, spec.raft_water_z() - 6)]
                        )
                    )
    return paths


def data_paths(build):
    return [o for o in build.electronics.all_objects if o.type == "CURVE" and o.name.startswith("cable")]


def water_volume(build, lib_mat):
    """Volumen de agua dentro del depósito, visible cuando las carcasas se vuelven fantasma."""
    s = build.system
    t = s["tank"]
    geo.use(build.hydraulics)
    if "d" in t:
        obj = geo.cylinder(
            "water_volume", t["d"] - 2 * t["wall"] - 2, t["water"], (0, 0, t["wall"] + t["water"] / 2), lib_mat, 64
        )
    elif "cx" in t:
        obj = geo.box(
            "water_volume",
            (t["x"] - 2 * t["wall"] - 4, t["y"] - 2 * t["wall"] - 4, t["water"]),
            (t["cx"], 0, t["wall"] + t["water"] / 2),
            lib_mat,
            radius=t.get("radius", 20) * 0.7,
        )
    elif s["code"] == "SP-RFT":
        return None
    else:
        obj = geo.box(
            "water_volume",
            (t["x"] - 2 * t["wall"] - 4, t["y"] - 2 * t["wall"] - 4, t["water"]),
            (0, 0, t["wall"] + t["water"] / 2),
            lib_mat,
            radius=t.get("radius", 20) * 0.7,
        )
    return obj


# --- Encendido ------------------------------------------------------------------------


def power_on(materials, frame, ramp=10, flicker=True):
    """Enciende materiales emisivos (LED, LCD): intensidad de 0 a su valor con un parpadeo breve."""
    for m in materials:
        if m is None or m.node_tree is None:
            continue
        for node in m.node_tree.nodes:
            sock = None
            if node.bl_idname == "ShaderNodeEmission":
                sock = node.inputs["Strength"]
            elif node.bl_idname == "ShaderNodeBsdfPrincipled" and node.inputs["Emission Strength"].default_value > 0:
                sock = node.inputs["Emission Strength"]
            if sock is None:
                continue
            full = sock.default_value
            sock.default_value = 0.0
            sock.keyframe_insert("default_value", frame=frame - 1)
            if flicker:
                sock.default_value = full * 0.7
                sock.keyframe_insert("default_value", frame=frame + 2)
                sock.default_value = full * 0.15
                sock.keyframe_insert("default_value", frame=frame + 4)
            sock.default_value = full
            sock.keyframe_insert("default_value", frame=frame + ramp)
