"""Geometry helpers. Every public function takes millimetres and builds metres."""

import math

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

MM = 0.001


def m(value):
    return value * MM


def v3(point):
    return Vector((m(point[0]), m(point[1]), m(point[2])))


class Scene:
    """Colección activa donde se enlazan los objetos nuevos."""

    collection = None


def use(collection):
    Scene.collection = collection


def collection(name, parent=None, hide_render=False):
    coll = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    target = parent or bpy.context.scene.collection
    if coll.name not in target.children:
        target.children.link(coll)
    coll.hide_render = hide_render
    return coll


def link(obj, coll=None):
    (coll or Scene.collection or bpy.context.scene.collection).objects.link(obj)
    return obj


def assign(obj, *materials):
    for mat in materials:
        obj.data.materials.append(mat)
    return obj


def place(obj, loc=(0, 0, 0), rot=(0, 0, 0), scale=None):
    """Ubica en mm con rotación en grados (XYZ)."""
    obj.location = v3(loc)
    obj.rotation_euler = Euler([math.radians(a) for a in rot], "XYZ")
    if scale is not None:
        obj.scale = scale if isinstance(scale, (tuple, list)) else (scale, scale, scale)
    return obj


def mesh_object(name, bm, mat=None, smooth=False, sharp_angle=None):
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    if mat is not None:
        assign(obj, *(mat if isinstance(mat, (list, tuple)) else [mat]))
    if smooth:
        mesh.shade_smooth()
        if sharp_angle is not None:
            mesh.set_sharp_from_angle(angle=math.radians(sharp_angle))
    return link(obj)


def from_data(name, verts, faces, mat=None, smooth=False, sharp_angle=None):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(v) for v in verts], [], [tuple(f) for f in faces])
    mesh.validate()
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    if mat is not None:
        assign(obj, *(mat if isinstance(mat, (list, tuple)) else [mat]))
    if smooth:
        mesh.shade_smooth()
        if sharp_angle is not None:
            mesh.set_sharp_from_angle(angle=math.radians(sharp_angle))
    return link(obj)


def bevel(obj, width, segments=3, angle=35):
    """Bisel suave; se nombra «Bevel» para apagarlo en los planos."""
    mod = obj.modifiers.new("Bevel", "BEVEL")
    mod.width = m(width)
    mod.segments = segments
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(angle)
    mod.harden_normals = True
    obj.data.shade_smooth()
    return obj


def box(name, size, center=(0, 0, 0), mat=None, radius=0.0, segments=3, rot=(0, 0, 0)):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector((m(size[0]), m(size[1]), m(size[2]))), verts=bm.verts)
    obj = mesh_object(name, bm, mat)
    place(obj, center, rot)
    if radius > 0:
        bevel(obj, radius, segments)
    return obj


def box_from(name, lo, hi, mat=None, radius=0.0, segments=3):
    size = [hi[i] - lo[i] for i in range(3)]
    center = [(hi[i] + lo[i]) / 2 for i in range(3)]
    return box(name, size, center, mat, radius, segments)


def cylinder(name, d, h, center=(0, 0, 0), mat=None, segments=48, rot=(0, 0, 0), d2=None, cap=True):
    """Cilindro (o tronco de cono con d2) centrado en su eje local Z."""
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=cap,
        cap_tris=False,
        segments=segments,
        radius1=m(d / 2),
        radius2=m((d2 if d2 is not None else d) / 2),
        depth=m(h),
    )
    obj = mesh_object(name, bm, mat, smooth=True, sharp_angle=40)
    return place(obj, center, rot)


def lathe(name, profile, mat=None, segments=48, closed=False, center=(0, 0, 0), rot=(0, 0, 0), sharp=40):
    """Revoluciona un perfil [(r, z), ...] en mm alrededor del eje Z local."""
    verts, faces = [], []
    n = len(profile)
    for r, z in profile:
        for j in range(segments):
            a = 2 * math.pi * j / segments
            verts.append((m(r) * math.cos(a), m(r) * math.sin(a), m(z)))
    rows = n if closed else n - 1
    for i in range(rows):
        i2 = (i + 1) % n
        for j in range(segments):
            j2 = (j + 1) % segments
            faces.append((i * segments + j, i * segments + j2, i2 * segments + j2, i2 * segments + j))
    bm = bmesh.new()
    bm_verts = [bm.verts.new(v) for v in verts]
    for f in faces:
        try:
            bm.faces.new([bm_verts[k] for k in f])
        except ValueError:
            pass
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-7)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    obj = mesh_object(name, bm, mat, smooth=True, sharp_angle=sharp)
    return place(obj, center, rot)


def pipe(name, d, wall, length, mat=None, segments=48):
    """Tubo hueco a lo largo de Z local, de 0 a length."""
    ro, ri = d / 2, d / 2 - wall
    return lathe(name, [(ri, 0), (ro, 0), (ro, length), (ri, length)], mat, segments, closed=True, sharp=60)


def orient(obj, start, end):
    """Orienta un objeto construido a lo largo de +Z local desde start hacia end."""
    a, b = v3(start), v3(end)
    direction = b - a
    obj.location = a
    obj.rotation_mode = "QUATERNION"
    obj.rotation_quaternion = direction.to_track_quat("Z", "Y")
    return obj


def pipe_between(name, d, wall, start, end, mat=None, segments=48):
    length = (v3(end) - v3(start)).length / MM
    return orient(pipe(name, d, wall, length, mat, segments), start, end)


def rod_between(name, d, start, end, mat=None, segments=24):
    length = (v3(end) - v3(start)).length / MM
    obj = cylinder(name, d, length, (0, 0, 0), mat, segments)
    obj.data.transform(Matrix.Translation((0, 0, m(length / 2))))
    return orient(obj, start, end)


def _profile_2020():
    """Sección de un perfil 2020 con ranura de 6,2 mm en cada cara (sentido antihorario)."""
    side = [(10, 10), (3.1, 10), (3.1, 8.2), (4.5, 8.2), (4.5, 5.0), (-4.5, 5.0), (-4.5, 8.2), (-3.1, 8.2), (-3.1, 10)]
    pts = []
    for k in range(4):
        c, s = math.cos(k * math.pi / 2), math.sin(k * math.pi / 2)
        pts += [(x * c - y * s, x * s + y * c) for x, y in side]
    return pts


def _profile_2040():
    """Perfil 2040: dos secciones 2020 unidas a lo largo de Y local."""
    top = [
        (10, 20),
        (3.1, 20),
        (3.1, 18.2),
        (4.5, 18.2),
        (4.5, 15.0),
        (-4.5, 15.0),
        (-4.5, 18.2),
        (-3.1, 18.2),
        (-3.1, 20),
    ]
    left = []
    for cy in (10, -10):
        left += [
            (-10, cy + 10),
            (-10, cy + 3.1),
            (-8.2, cy + 3.1),
            (-8.2, cy + 4.5),
            (-5.0, cy + 4.5),
            (-5.0, cy - 4.5),
            (-8.2, cy - 4.5),
            (-8.2, cy - 3.1),
            (-10, cy - 3.1),
        ]
    bottom = [(-x, -y) for x, y in top]
    right = [(-x, -y) for x, y in left]
    return top + left + bottom + right


def extrusion(name, start, end, mat=None, kind="2020", roll=0):
    """Perfil de aluminio entre dos puntos (mm). roll gira la sección en grados."""
    section = _profile_2020() if kind == "2020" else _profile_2040()
    length = (v3(end) - v3(start)).length
    bm = bmesh.new()
    cr, sr = math.cos(math.radians(roll)), math.sin(math.radians(roll))
    low = [bm.verts.new((m(x * cr - y * sr), m(x * sr + y * cr), 0)) for x, y in section]
    high = [bm.verts.new((v.co.x, v.co.y, length)) for v in low]
    n = len(low)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((low[i], low[j], high[j], high[i]))
    bm.faces.new(list(reversed(low)))
    bm.faces.new(high)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    obj = mesh_object(name, bm, mat)
    return orient(obj, start, end)


def sweep(name, points, d, mat=None, smooth=True, resolution=12, kind="POLY"):
    """Manguera o cable: curva con bisel circular por los puntos dados (mm)."""
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions = "3D"
    curve.bevel_depth = m(d / 2)
    curve.bevel_resolution = 4
    curve.use_fill_caps = True
    curve.resolution_u = resolution
    if kind == "BEZIER":
        spline = curve.splines.new("BEZIER")
        spline.bezier_points.add(len(points) - 1)
        pts = [v3(p) for p in points]
        n = len(pts)
        # Tiradores tipo Catmull-Rom calculados aquí: los AUTO no se recalculan al crear la curva por la API.
        for i, bp in enumerate(spline.bezier_points):
            prev_p, next_p = pts[max(i - 1, 0)], pts[min(i + 1, n - 1)]
            tangent = (next_p - prev_p) / (2 if 0 < i < n - 1 else 1)
            bp.handle_left_type = bp.handle_right_type = "FREE"
            bp.co = pts[i]
            seg_l = (pts[i] - prev_p).length if i else 0.0
            seg_r = (next_p - pts[i]).length if i < n - 1 else 0.0
            direction = tangent.normalized() if tangent.length > 1e-9 else tangent
            bp.handle_left = pts[i] - direction * seg_l / 3
            bp.handle_right = pts[i] + direction * seg_r / 3
    else:
        spline = curve.splines.new("POLY")
        spline.points.add(len(points) - 1)
        for sp, p in zip(spline.points, points):
            sp.co = (*v3(p), 1.0)
    obj = bpy.data.objects.new(name, curve)
    if mat is not None:
        curve.materials.append(mat)
    return link(obj)


def text(name, body, size, loc=(0, 0, 0), rot=(0, 0, 0), mat=None, font=None, align="CENTER", extrude=0.0):
    curve = bpy.data.curves.new(name, "FONT")
    curve.body = body
    curve.size = m(size)
    curve.align_x = align
    curve.align_y = "CENTER"
    curve.extrude = m(extrude)
    if font is not None:
        curve.font = font
    obj = bpy.data.objects.new(name, curve)
    if mat is not None:
        curve.materials.append(mat)
    link(obj)
    return place(obj, loc, rot)


def join(name, objects):
    """Une objetos de malla en uno solo (para instanciar)."""
    meshes = [o for o in objects if o.type == "MESH"]
    others = [o for o in objects if o.type != "MESH"]
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for o in others:
        evaluated = o.evaluated_get(depsgraph)
        mesh = bpy.data.meshes.new_from_object(evaluated)
        conv = bpy.data.objects.new(o.name + "_m", mesh)
        conv.matrix_world = o.matrix_world
        link(conv, o.users_collection[0])
        meshes.append(conv)
        bpy.data.objects.remove(o)
    bm = bmesh.new()
    materials = []
    for o in meshes:
        depsgraph = bpy.context.evaluated_depsgraph_get()
        evaluated = o.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        mesh.transform(o.matrix_world)
        remap = []
        # Materiales del objeto original: los de la malla evaluada son copias temporales del depsgraph.
        originals = [slot.material for slot in o.material_slots] or list(o.data.materials)
        for mat in originals:
            if mat not in materials:
                materials.append(mat)
            remap.append(materials.index(mat))
        offset = len(bm.faces)
        bm.from_mesh(mesh)
        bm.faces.ensure_lookup_table()
        for f in bm.faces[offset:]:
            if remap:
                f.material_index = remap[min(f.material_index, len(remap) - 1)]
        evaluated.to_mesh_clear()
    for o in meshes:
        bpy.data.objects.remove(o)
    obj = mesh_object(name, bm, materials)
    obj.data.shade_smooth()
    obj.data.set_sharp_from_angle(angle=math.radians(40))
    return obj


def instance(source, name, loc=(0, 0, 0), rot=(0, 0, 0), scale=None, coll=None):
    """Copia enlazada: comparte malla, así el .blend no crece."""
    obj = source.copy()
    obj.name = name
    link(obj, coll)
    obj.rotation_mode = "XYZ"
    return place(obj, loc, rot, scale)


def mark_internal(obj, internals):
    """Mueve el objeto a la colección de piezas internas (líneas ocultas en los planos)."""
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    internals.objects.link(obj)
    return obj
