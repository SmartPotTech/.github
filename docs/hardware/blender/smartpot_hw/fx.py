"""Commercial effects: cutaway sweep, ghost shells, signal pulses, particles, streamlines, caustics and roots."""

import math
import random

import bmesh
import bpy
from mathutils import Matrix, Vector

from . import anim, geo, mat
from .stage import _fcurves

# Código de color de las señales (paleta SmartPot; el violeta representa la luz UV).
SIGNAL = {
    "input": "#00B074",  # lecturas de los sensores hacia el ESP32
    "tls": "#2D9CDB",  # telemetría MQTT sobre TLS
    "output": "#F2B632",  # órdenes del agente hacia los actuadores
    "uv": "#9B6BFF",  # luz de cultivo en modo UV
    "nutrient": "#D9734E",  # nutrientes disueltos
    "water": "#2D9CDB",
    "ghost": "#DDF5EA",  # bordes de las carcasas fantasma
    "cut": "#FFFFFF",  # línea del plano de corte
}


# --- Materiales ----------------------------------------------------------------------


def emissive(name, hex_color, strength, alpha=1.0):
    """Material emisivo; con alpha < 1 se mezcla con transparencia (tramada, para que el desenfoque la respete)."""
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    m, nt, out = mat._new(name)
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs["Color"].default_value = mat.srgb(hex_color)
    e.inputs["Strength"].default_value = strength
    if alpha < 1.0:
        tr = nt.nodes.new("ShaderNodeBsdfTransparent")
        mix = nt.nodes.new("ShaderNodeMixShader")
        mix.inputs["Fac"].default_value = alpha
        nt.links.new(tr.outputs[0], mix.inputs[1])
        nt.links.new(e.outputs[0], mix.inputs[2])
        nt.links.new(mix.outputs[0], out.inputs["Surface"])
    else:
        nt.links.new(e.outputs[0], out.inputs["Surface"])
    return m


def blended(m, overlap=True):
    """Transparencia por mezcla: en modo tramado EEVEE descarta las caras transparentes junto con su emisión."""
    m.surface_render_method = "BLENDED"
    if hasattr(m, "use_transparency_overlap"):
        m.use_transparency_overlap = overlap
    if hasattr(m, "use_transparent_shadow"):
        m.use_transparent_shadow = True
    return m


def emission_socket(material):
    for node in material.node_tree.nodes:
        if node.bl_idname == "ShaderNodeEmission":
            return node.inputs["Strength"]
    return None


def colour_socket(material):
    for node in material.node_tree.nodes:
        if node.bl_idname == "ShaderNodeEmission":
            return node.inputs["Color"]
    return None


def key_value(socket, frames_values, interpolation="BEZIER"):
    """Anima un valor de nodo: [(cuadro, valor), ...]."""
    for f, v in frames_values:
        socket.default_value = v
        socket.keyframe_insert("default_value", frame=f)
    nt = socket.id_data
    if nt.animation_data and nt.animation_data.action:
        for fc in _fcurves(nt.animation_data.action):
            for kp in fc.keyframe_points:
                kp.interpolation = interpolation


def _tint(material, color):
    """Color del fantasma: mitad blanco verdoso y mitad el color base de la pieza, para que siga reconociéndose."""
    ghost_rgb = mat.srgb(color)
    bsdf = next((n for n in material.node_tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled"), None)
    if bsdf is None or bsdf.inputs["Base Color"].is_linked:
        return ghost_rgb
    own = bsdf.inputs["Base Color"].default_value
    return tuple(0.55 * ghost_rgb[i] + 0.45 * own[i] for i in range(3)) + (1.0,)


def ghost_material(material, cut, color=SIGNAL["ghost"], edge=0.9, base=0.03, name=None, glow=1.6):
    """Rayos X por Fresnel con plano de corte.

    Por encima del vacío cut (su Z local > 0) la pieza se vuelve vidrio fantasma: caras frontales transparentes y solo
    la silueta iluminada. En la intersección queda una línea fina brillante. La propiedad "xray" del objeto fuerza el
    fantasma y "solid" lo anula (para mostrar una superficie opaca en un plano macro).
    """
    key = name or material.name + "_ghost"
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
    lw.inputs["Blend"].default_value = 0.3
    pw = nt.nodes.new("ShaderNodeMath")
    pw.operation = "POWER"
    pw.inputs[1].default_value = 3.5  # silueta fina: un plano visto de lado no debe velar la escena
    nt.links.new(lw.outputs["Facing"], pw.inputs[0])
    # Opacidad = silueta (Fresnel) + un velo mínimo. Mezcla y no suma: la emisión de la silueta pesa lo que su
    # opacidad, así que un fantasma casi transparente no se vuelve un halo brillante.
    gain = nt.nodes.new("ShaderNodeMath")
    gain.operation = "MULTIPLY_ADD"
    gain.use_clamp = True
    gain.inputs[1].default_value = edge
    gain.inputs[2].default_value = base
    nt.links.new(pw.outputs[0], gain.inputs[0])
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = _tint(material, color)
    em.inputs["Strength"].default_value = glow
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    add = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(gain.outputs[0], add.inputs["Fac"])
    nt.links.new(tr.outputs[0], add.inputs[1])
    nt.links.new(em.outputs[0], add.inputs[2])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.object = cut
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs["Vector"])
    side = nt.nodes.new("ShaderNodeMath")
    side.operation = "GREATER_THAN"
    side.inputs[1].default_value = 0.0
    nt.links.new(sep.outputs["Z"], side.inputs[0])
    xr = nt.nodes.new("ShaderNodeAttribute")
    xr.attribute_type = "OBJECT"
    xr.attribute_name = "xray"
    either = nt.nodes.new("ShaderNodeMath")
    either.operation = "MAXIMUM"
    nt.links.new(side.outputs[0], either.inputs[0])
    nt.links.new(xr.outputs["Fac"], either.inputs[1])
    solid = nt.nodes.new("ShaderNodeAttribute")
    solid.attribute_type = "OBJECT"
    solid.attribute_name = "solid"
    keep = nt.nodes.new("ShaderNodeMath")
    keep.operation = "SUBTRACT"
    keep.inputs[0].default_value = 1.0
    nt.links.new(solid.outputs["Fac"], keep.inputs[1])
    fac = nt.nodes.new("ShaderNodeMath")
    fac.operation = "MULTIPLY"
    fac.use_clamp = True
    nt.links.new(either.outputs[0], fac.inputs[0])
    nt.links.new(keep.outputs[0], fac.inputs[1])
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(fac.outputs[0], mix.inputs["Fac"])
    nt.links.new(src, mix.inputs[1])
    nt.links.new(add.outputs[0], mix.inputs[2])

    # Línea del corte: banda de 3 mm alrededor del plano.
    absz = nt.nodes.new("ShaderNodeMath")
    absz.operation = "ABSOLUTE"
    nt.links.new(sep.outputs["Z"], absz.inputs[0])
    band = nt.nodes.new("ShaderNodeMath")
    band.operation = "LESS_THAN"
    band.inputs[1].default_value = 0.002
    nt.links.new(absz.outputs[0], band.inputs[0])
    line = nt.nodes.new("ShaderNodeEmission")
    line.inputs["Color"].default_value = mat.srgb(SIGNAL["cut"])
    line.inputs["Strength"].default_value = 5.0
    mix2 = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(band.outputs[0], mix2.inputs["Fac"])
    nt.links.new(mix.outputs[0], mix2.inputs[1])
    nt.links.new(line.outputs[0], mix2.inputs[2])
    nt.links.new(mix2.outputs[0], out.inputs["Surface"])
    # Mezcla y no tramado: con las muestras de video el tramado deja grano en la carcasa y en lo que se ve detrás.
    # Con caras traseras: en las tomas macro la cámara queda dentro del agua y ve su superficie por detrás.
    return blended(m)


def ghost(objs, cut):
    for obj in objs:
        obj["xray"] = 0.0
        obj["solid"] = 0.0
        for slot in obj.material_slots:
            if slot.material is not None and not slot.material.name.endswith("_ghost"):
                slot.material = ghost_material(slot.material, cut)


def key_prop(obj, prop, frames_values, kind="SINE"):
    for f, v in frames_values:
        obj[prop] = v
        obj.keyframe_insert('["{}"]'.format(prop), frame=f)
    anim._ease(obj, kind, "EASE_IN_OUT", '["{}"]'.format(prop))


def root_material():
    """Raíz blanca que se ilumina (propiedad "glow") cuando absorbe nutrientes."""
    name = "fx_root"
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    m, nt, out = mat._new(name)
    b = mat._bsdf(nt, mat.srgb("#EDE5CF"), 0.55, sss=0.2)
    attr = nt.nodes.new("ShaderNodeAttribute")
    attr.attribute_type = "OBJECT"
    attr.attribute_name = "glow"
    gain = nt.nodes.new("ShaderNodeMath")
    gain.operation = "MULTIPLY"
    gain.inputs[1].default_value = 5.0
    nt.links.new(attr.outputs["Fac"], gain.inputs[0])
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = mat.srgb(SIGNAL["nutrient"])
    nt.links.new(gain.outputs[0], em.inputs["Strength"])
    add = nt.nodes.new("ShaderNodeAddShader")
    nt.links.new(b.outputs["BSDF"], add.inputs[0])
    nt.links.new(em.outputs[0], add.inputs[1])
    nt.links.new(add.outputs[0], out.inputs["Surface"])
    return m


def caustic_material(name="fx_caustics", hex_color="#8FD8FF", strength=0.7, scale=26.0):
    """Cáusticas: bordes de Voronoi animados (W) como luz que atraviesa el agua."""
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    m, nt, out = mat._new(name)
    coord = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 6.0
    noise.inputs["Detail"].default_value = 2.0
    warp = nt.nodes.new("ShaderNodeVectorMath")
    warp.operation = "MULTIPLY_ADD"
    warp.inputs[1].default_value = (0.04, 0.04, 0.04)
    nt.links.new(noise.outputs["Color"], warp.inputs[0])
    nt.links.new(coord.outputs["Object"], warp.inputs[2])
    nt.links.new(coord.outputs["Object"], noise.inputs["Vector"])
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.voronoi_dimensions = "4D"
    vor.feature = "DISTANCE_TO_EDGE"
    vor.inputs["Scale"].default_value = scale
    nt.links.new(warp.outputs["Vector"], vor.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeMapRange")
    ramp.inputs["From Min"].default_value = 0.0
    ramp.inputs["From Max"].default_value = 0.025
    ramp.inputs["To Min"].default_value = 0.55
    ramp.inputs["To Max"].default_value = 0.0
    nt.links.new(vor.outputs["Distance"], ramp.inputs["Value"])
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = mat.srgb(hex_color)
    em.inputs["Strength"].default_value = strength
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(ramp.outputs["Result"], mix.inputs["Fac"])
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(em.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    m["w_socket"] = vor.name
    return blended(m)


def beam_material(name, hex_color, strength=0.9):
    """Haz de luz suave: más denso en el eje y transparente en los bordes."""
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    m, nt, out = mat._new(name)
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.5
    inv = nt.nodes.new("ShaderNodeMath")
    inv.operation = "SUBTRACT"
    inv.inputs[0].default_value = 1.0
    nt.links.new(lw.outputs["Facing"], inv.inputs[1])
    sq = nt.nodes.new("ShaderNodeMath")
    sq.operation = "POWER"
    sq.inputs[1].default_value = 2.0
    nt.links.new(inv.outputs[0], sq.inputs[0])
    fac = nt.nodes.new("ShaderNodeMath")
    fac.operation = "MULTIPLY"
    fac.inputs[1].default_value = 0.12
    nt.links.new(sq.outputs[0], fac.inputs[0])
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = mat.srgb(hex_color)
    em.inputs["Strength"].default_value = strength
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(fac.outputs[0], mix.inputs["Fac"])
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(em.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    # Mezcla suave (sin tramado) para que el haz no se vea granulado.
    return blended(m)


def wet_material():
    """Mancha de humedad sobre el sustrato: más oscura en el centro y difusa en el borde."""
    name = "fx_wet"
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    m, nt, out = mat._new(name)
    coord = nt.nodes.new("ShaderNodeTexCoord")
    grad = nt.nodes.new("ShaderNodeTexGradient")
    grad.gradient_type = "SPHERICAL"
    scale = nt.nodes.new("ShaderNodeMapping")
    scale.inputs["Scale"].default_value = (40.0, 40.0, 40.0)
    nt.links.new(coord.outputs["Object"], scale.inputs["Vector"])
    nt.links.new(scale.outputs["Vector"], grad.inputs["Vector"])
    b = mat._bsdf(nt, mat.srgb("#1E120B"), 0.5)
    rim = nt.nodes.new("ShaderNodeEmission")
    rim.inputs["Color"].default_value = mat.srgb(SIGNAL["water"])
    rim.inputs["Strength"].default_value = 0.6
    add = nt.nodes.new("ShaderNodeAddShader")
    nt.links.new(b.outputs["BSDF"], add.inputs[0])
    nt.links.new(rim.outputs[0], add.inputs[1])
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(grad.outputs["Fac"], mix.inputs["Fac"])
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(add.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    return m


# --- Objetos de efecto -----------------------------------------------------------------


def fx_object(obj):
    """Los efectos no proyectan sombras ni se ven en reflejos."""
    obj.visible_shadow = False
    if hasattr(obj, "visible_glossy"):
        obj.visible_glossy = False
    return obj


def route(name, points, line=None, d=1.0):
    """Camino suave (Bézier) por points en mm; con line, también una línea tenue visible con ese material."""
    path = geo.sweep(name, points, 0.0, None, kind="BEZIER")
    path.data.use_path = True
    path.data.bevel_depth = 0.0
    path.hide_render = True
    visible = None
    if line is not None:
        visible = fx_object(geo.sweep(name + "_line", points, d, line, kind="BEZIER"))
    return path, visible


def reveal(obj, t0, t1, until=None):
    """Dibuja una curva de un extremo al otro y, si se da, la oculta desde until."""
    anim.draw(obj, t0, t1)
    if until is not None:
        obj.hide_render = False
        obj.keyframe_insert("hide_render", frame=0)
        obj.hide_render = True
        obj.keyframe_insert("hide_render", frame=until)
        obj.hide_render = False


def pulse(path, t0, frames, material, d=6.0, elong=3.2, count=3, gap=2, ease=True):
    """Un tren corto de pulsos que recorre el camino una vez (cabeza grande y estela que se achica)."""
    mesh = anim._particle_mesh("pulse_{}_{}_{}".format(material.name, d, elong), d, elong)
    if not mesh.materials:
        mesh.materials.append(material)
    made = []
    for i in range(count):
        p = fx_object(bpy.data.objects.new("pulse", mesh))
        geo.link(p)
        s = 1.0 - 0.28 * i
        p.scale = (s, s, s)
        con = p.constraints.new("FOLLOW_PATH")
        con.target = path
        con.use_fixed_location = True
        con.use_curve_follow = True
        con.forward_axis = "FORWARD_Z"
        a = t0 + i * gap
        con.offset_factor = 0.0
        con.keyframe_insert("offset_factor", frame=a)
        con.offset_factor = 1.0
        con.keyframe_insert("offset_factor", frame=a + frames)
        for fc in _fcurves(p.animation_data.action):
            for kp in fc.keyframe_points:
                kp.interpolation = "SINE" if ease else "LINEAR"
                kp.easing = "EASE_IN_OUT"
        anim._hide_until(p, a, a + frames + 1)
        made.append(p)
    return made


def flow(paths, t0, t1, material, speed=260.0, spacing=60.0, d=6.0, elong=1.0):
    made = anim.stream(paths, t0, t1, material, speed=speed, spacing=spacing, d=d, elong=elong)
    for p in made:
        fx_object(p)
    return made


def cloud(name, n, lo, hi, t0, t1, material, d=2.4, seed=1, drift=10.0, period=60.0):
    """Partículas suspendidas en una caja (mm) que derivan despacio."""
    rng = random.Random(seed)
    mesh = anim._particle_mesh("{}_{}".format(name, d), d)
    if not mesh.materials:
        mesh.materials.append(material)
    made = []
    for _ in range(n):
        p = fx_object(bpy.data.objects.new(name, mesh))
        geo.link(p)
        p.location = geo.v3([rng.uniform(lo[i], hi[i]) for i in range(3)])
        s = rng.uniform(0.6, 1.3)
        p.scale = (s, s, s)
        p.keyframe_insert("location", frame=t0)
        for fc in _fcurves(p.animation_data.action):
            mod = fc.modifiers.new("NOISE")
            mod.scale = period
            mod.strength = geo.m(drift)
            mod.phase = rng.uniform(0, 100)
        anim._hide_until(p, t0, t1)
        made.append(p)
    return made


def disperse(name, n, source, lo, hi, t0, t1, material, d=3.0, seed=2, stagger=30):
    """Partículas que salen de source (mm) y se reparten por la caja lo..hi con frenado suave."""
    rng = random.Random(seed)
    mesh = anim._particle_mesh("{}_{}".format(name, d), d)
    if not mesh.materials:
        mesh.materials.append(material)
    made = []
    for k in range(n):
        p = fx_object(bpy.data.objects.new(name, mesh))
        geo.link(p)
        a = t0 + int(stagger * k / max(1, n - 1))
        p.location = geo.v3(source)
        p.keyframe_insert("location", frame=a)
        p.location = geo.v3([rng.uniform(lo[i], hi[i]) for i in range(3)])
        p.keyframe_insert("location", frame=a + rng.randint(28, 46))
        anim._ease(p, "EXPO", "EASE_OUT", "location")
        for fc in _fcurves(p.animation_data.action):
            mod = fc.modifiers.new("NOISE")
            mod.scale = 50
            mod.strength = geo.m(5)
            mod.phase = rng.uniform(0, 100)
        anim._hide_until(p, a, t1)
        made.append(p)
    return made


def absorb(name, n, around, targets, t0, t1, material, roots, d=2.6, seed=3):
    """Partículas cerca de las raíces que llegan a ellas y desaparecen; cada raíz brilla al recibirlas."""
    rng = random.Random(seed)
    mesh = anim._particle_mesh("{}_{}".format(name, d), d)
    if not mesh.materials:
        mesh.materials.append(material)
    lo, hi = around
    for k in range(n):
        p = fx_object(bpy.data.objects.new(name, mesh))
        geo.link(p)
        a = t0 + rng.randint(0, max(1, (t1 - t0) // 2))
        b = a + rng.randint(18, 34)
        p.location = geo.v3([rng.uniform(lo[i], hi[i]) for i in range(3)])
        p.keyframe_insert("location", frame=a)
        p.keyframe_insert("scale", frame=b - 6)
        p.location = geo.v3(rng.choice(targets))
        p.keyframe_insert("location", frame=b)
        p.scale = (0.05, 0.05, 0.05)
        p.keyframe_insert("scale", frame=b)
        anim._ease(p, "SINE", "EASE_IN_OUT")
        anim._hide_until(p, a, b + 1)
    for k, r in enumerate(roots):
        a = t0 + 10 + (k * 7) % max(1, (t1 - t0) // 2)
        key_prop(r, "glow", [(t0, 0.0), (a, 0.0), (a + 14, 1.0), (t1, 0.65), (t1 + 30, 0.0)])


def streamlines(name, origin, direction, t0, t1, material, line=None, n=9, length=700.0, spread=24.0, seed=4):
    """Filamentos de aire curvos que salen de origin hacia direction, con partículas alargadas que los recorren."""
    rng = random.Random(seed)
    o = Vector(origin)
    fwd = Vector(direction).normalized()
    side = fwd.cross(Vector((0, 0, 1)))
    if side.length < 1e-6:
        side = Vector((1, 0, 0))
    side.normalize()
    up = side.cross(fwd).normalized()
    paths, lines = [], []
    for k in range(n):
        a = math.radians(-spread + 2 * spread * k / max(1, n - 1))
        b = math.radians(rng.uniform(-spread * 0.5, spread * 0.5))
        dir_k = (fwd * math.cos(a) + side * math.sin(a)) * math.cos(b) + up * math.sin(b)
        bend = up * rng.uniform(-60, 40) + side * rng.uniform(-50, 50)
        pts = [
            tuple(o + dir_k * 30),
            tuple(o + dir_k * length * 0.35 + bend * 0.3),
            tuple(o + dir_k * length * 0.7 + bend * 0.8),
            tuple(o + dir_k * length + bend * 1.4),
        ]
        path, vis = route("{}_{}".format(name, k), pts, line, 0.7)
        paths.append(path)
        if vis is not None:
            reveal(vis, t0 + k, t0 + 24 + k, t1)
            lines.append(vis)
    made = flow(paths, t0, t1, material, speed=520, spacing=90, d=3.2, elong=4.0)
    return made, lines


def ring(name, centre, radius, tube, material, rot=(0, 0, 0)):
    bm = bmesh.new()
    seg, sides = 48, 10
    verts = []
    for i in range(seg):
        a = math.tau * i / seg
        c = Vector((math.cos(a), math.sin(a), 0))
        row = []
        for j in range(sides):
            b = math.tau * j / sides
            p = c * (radius + tube * math.cos(b)) + Vector((0, 0, tube * math.sin(b)))
            row.append(bm.verts.new(p * geo.MM))
        verts.append(row)
    for i in range(seg):
        for j in range(sides):
            a, b = verts[i][j], verts[(i + 1) % seg][j]
            c, d = verts[(i + 1) % seg][(j + 1) % sides], verts[i][(j + 1) % sides]
            bm.faces.new((a, b, c, d))
    obj = fx_object(geo.mesh_object(name, bm, material, smooth=True))
    return geo.place(obj, centre, rot)


def halo(name, centre, radius, t_on, pulses, material, rot=(0, 0, 0), t_off=None):
    """Anillo que late alrededor de una sonda (halo cromático del pH)."""
    obj = ring(name, centre, radius, 1.2, material, rot)
    obj.scale = (0.6, 0.6, 0.6)
    obj.keyframe_insert("scale", frame=t_on)
    for f in pulses:
        obj.scale = (1.0, 1.0, 1.0)
        obj.keyframe_insert("scale", frame=f)
        obj.scale = (1.35, 1.35, 1.35)
        obj.keyframe_insert("scale", frame=f + 8)
        obj.scale = (1.0, 1.0, 1.0)
        obj.keyframe_insert("scale", frame=f + 16)
    anim._hide_until(obj, t_on, t_off)
    return obj


def beam(name, apex, base, radius, material, t0, t1):
    """Cono de luz de apex a base (mm) que aparece entre t0 y t1."""
    a, b = Vector(apex), Vector(base)
    length = (b - a).length
    obj = geo.cylinder(name, 2, length, (0, 0, 0), material, 32, d2=radius * 2, cap=False)
    obj.data.transform(Matrix.Translation((0, 0, geo.m(length / 2))))
    geo.orient(obj, apex, base)
    fx_object(obj)
    obj.scale = (1, 1, 0.02)
    obj.keyframe_insert("scale", frame=t0)
    obj.scale = (1, 1, 1)
    obj.keyframe_insert("scale", frame=t0 + 14)
    anim._ease(obj, "SINE", "EASE_OUT", "scale")
    anim._hide_until(obj, t0, t1)
    return obj


def caustics(name, centre, size, t0, t1, round_d=None):
    m = caustic_material()
    if round_d:
        obj = fx_object(geo.cylinder(name, round_d, 0.4, centre, m, 64))
    else:
        obj = fx_object(geo.box(name, (size[0], size[1], 0.4), centre, m))
    vor = m.node_tree.nodes[m["w_socket"]]
    key_value(vor.inputs["W"], [(t0, 0.0), (t1, (t1 - t0) / 60.0)], "LINEAR")
    anim._hide_until(obj, t0, t1)
    return obj


def packet(name, material, shell_material, size=1.0):
    """Paquete de telemetría: núcleo redondeado envuelto en una malla geométrica (el cifrado TLS)."""
    core = fx_object(geo.box(name, (14 * size, 3 * size, 9 * size), (0, 0, 0), material, radius=1.2))
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=geo.m(15 * size))
    shell = fx_object(geo.mesh_object(name + "_tls", bm, shell_material))
    wire = shell.modifiers.new("Wire", "WIREFRAME")
    wire.thickness = geo.m(0.7 * size)
    shell.parent = core
    return core, shell


def ride(obj, path, t0, frames, ease=True):
    con = obj.constraints.new("FOLLOW_PATH")
    con.target = path
    con.use_fixed_location = True
    con.offset_factor = 0.0
    con.keyframe_insert("offset_factor", frame=t0)
    con.offset_factor = 1.0
    con.keyframe_insert("offset_factor", frame=t0 + frames)
    for fc in _fcurves(obj.animation_data.action):
        if "offset_factor" in fc.data_path:
            for kp in fc.keyframe_points:
                kp.interpolation = "SINE" if ease else "LINEAR"
                kp.easing = "EASE_IN_OUT"


def spin(obj, axis_index, t0, t1, turns):
    """Giro continuo de un objeto sobre su eje local (rotación Euler)."""
    base = obj.rotation_euler[axis_index]
    obj.keyframe_insert("rotation_euler", index=axis_index, frame=t0)
    obj.rotation_euler[axis_index] = base + math.tau * turns
    obj.keyframe_insert("rotation_euler", index=axis_index, frame=t1)
    obj.rotation_euler[axis_index] = base
    for fc in _fcurves(obj.animation_data.action):
        if fc.data_path == "rotation_euler" and fc.array_index == axis_index:
            pts = fc.keyframe_points
            for kp in pts:
                kp.interpolation = "SINE"
                kp.easing = "EASE_IN_OUT"


def roots(plant, mode, material, seed, coll, scale=1.0):
    """Raíces procedurales de una planta (curvas finas), hijas de la planta para crecer con ella."""
    rng = random.Random(seed)
    base = plant.matrix_world.translation / geo.MM
    out = []
    count = {"pot": 9, "nft": 5, "tower": 5, "raft": 6}[mode]
    laterals = (-1, 1) if mode == "pot" else (1,)
    inward = Vector((-base.x, -base.y, 0))
    inward = inward.normalized() if inward.length > 1 else Vector((0, 1, 0))
    for k in range(count):
        a = math.tau * k / count + rng.uniform(-0.3, 0.3)
        dx, dy = math.cos(a), math.sin(a)
        if mode == "pot":
            r, depth = rng.uniform(40, 110) * scale, rng.uniform(150, 240) * scale
            pts = [
                (0, 0, -8),
                (dx * r * 0.3, dy * r * 0.3, -depth * 0.3),
                (dx * r * 0.75, dy * r * 0.75, -depth * 0.65),
                (dx * r, dy * r, -depth),
            ]
        elif mode == "nft":
            run = rng.uniform(90, 170) * (1 if k % 2 else -1)
            pts = [
                (0, 0, -20),
                (dx * 8, dy * 8, -60),
                (run * 0.5, dy * 18, -92),
                (run, dy * 26, -96),
            ]
        elif mode == "tower":
            # Las raíces entran por la bolsa hacia el eje de la columna y cuelgan dentro de ella.
            j = Vector((dx, dy, 0)) * 12
            pts = [
                tuple(inward * 20 + Vector((0, 0, -12))),
                tuple(inward * 60 + j + Vector((0, 0, -40))),
                tuple(inward * 90 + j * 1.6 + Vector((0, 0, -110))),
                tuple(inward * 100 + j * 2 + Vector((0, 0, -170 - rng.uniform(0, 70)))),
            ]
        else:
            r, depth = rng.uniform(15, 70), rng.uniform(160, 230)
            pts = [
                (0, 0, -30),
                (dx * r * 0.3, dy * r * 0.3, -depth * 0.4),
                (dx * r * 0.7, dy * r * 0.7, -depth * 0.75),
                (dx * r, dy * r, -depth),
            ]
        world = [tuple(base + Vector(p)) for p in pts]
        obj = geo.sweep("root", world, rng.uniform(1.4, 2.4), material, resolution=6, kind="BEZIER")
        for c in list(obj.users_collection):
            c.objects.unlink(obj)
        coll.objects.link(obj)
        obj["glow"] = 0.0
        # Raíces laterales cortas.
        mid = Vector(world[2])
        side = Vector((-dy, dx, 0))
        for j in laterals:
            tip = mid + side * j * rng.uniform(25, 45) + Vector((0, 0, -rng.uniform(10, 40)))
            lat = geo.sweep(
                "root",
                [tuple(mid), tuple((mid + tip) / 2 + Vector((0, 0, 6))), tuple(tip)],
                0.9,
                material,
                resolution=4,
            )
            for c in list(lat.users_collection):
                c.objects.unlink(lat)
            coll.objects.link(lat)
            lat["glow"] = 0.0
            out.append(lat)
        out.append(obj)
    for obj in out:
        world = obj.matrix_world.copy()
        obj.parent = plant
        obj.matrix_parent_inverse = plant.matrix_world.inverted()
        obj.matrix_world = world
    return out


def root_tips(objs):
    tips = []
    for obj in objs:
        sp = obj.data.splines[0]
        pts = sp.bezier_points if sp.type == "BEZIER" else sp.points
        last = pts[-1].co
        tips.append(tuple((obj.matrix_world @ Vector(last[:3])) / geo.MM))
    return tips
