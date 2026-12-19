"""Procedural crops: lettuce, spinach, basil, strawberry, tomato and bell pepper.

Each generator returns one mesh object (millimetres converted to metres) whose
local origin is the base of the plant and whose +Z is the growth axis. Leaves
carry the "age" and "leafrand" attributes and UVs that the leaf shader reads.
"""

import math
import random

import bpy
from mathutils import Matrix, Vector

from . import geo

TAU = 2 * math.pi
GOLDEN = math.radians(137.5)


class Builder:
    """Acumula piezas (en mm) con su material, UV y atributos, y arma una sola malla."""

    def __init__(self, materials):
        self.materials = materials
        self.index = {name: i for i, name in enumerate(materials)}
        self.verts, self.faces, self.uvs, self.mats = [], [], [], []
        self.age, self.rand = [], []

    def add(self, verts, faces, mat, uvs=None, matrix=None, age=0.0, rand=0.0):
        base = len(self.verts)
        for k, p in enumerate(verts):
            p = Vector(p)
            self.verts.append(matrix @ p if matrix is not None else p)
            self.age.append(age)
            self.rand.append(rand)
            self.uvs.append(uvs[k] if uvs else (0.5, 0.5))
        for f in faces:
            self.faces.append(tuple(base + i for i in f))
            self.mats.append(self.index[mat])

    def build(self, name, library, subdivide=True):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata([tuple(v * geo.MM) for v in self.verts], [], self.faces)
        mesh.update()
        uv = mesh.uv_layers.new(name="UVMap")
        loop_uv = []
        for poly in mesh.polygons:
            for li in poly.loop_indices:
                loop_uv.extend(self.uvs[mesh.loops[li].vertex_index])
        uv.data.foreach_set("uv", loop_uv)
        for attr, values in (("age", self.age), ("leafrand", self.rand)):
            a = mesh.attributes.new(attr, "FLOAT", "POINT")
            a.data.foreach_set("value", values)
        mesh.polygons.foreach_set("material_index", self.mats)
        for key in self.materials:
            mesh.materials.append(library[key])
        mesh.shade_smooth()
        obj = bpy.data.objects.new(name, mesh)
        geo.link(obj)
        if subdivide:
            sub = obj.modifiers.new("Subdivision", "SUBSURF")
            sub.levels = 0
            sub.render_levels = 1
        return obj


# --- Formas de hoja (semiancho normalizado en función de t de base a punta) ----


def shape_lettuce(t):
    if t <= 0.62:
        return 0.16 + 0.84 * math.sin(math.pi / 2 * t / 0.62) ** 1.3
    return math.sqrt(max(0.0, 1 - ((t - 0.62) / 0.38) ** 2))


def shape_ovate(t):
    return math.sin(math.pi * t**0.82) ** 0.85


def shape_spade(t):
    return math.sin(math.pi * t**0.62) ** 0.8


def shape_round(t):
    return math.sin(math.pi * t**0.9) ** 0.65


def shape_elliptic(t):
    return math.sin(math.pi * t) ** 0.9


def shape_lanceolate(t):
    return math.sin(math.pi * t**0.72) ** 1.1


def shape_petal(t):
    return math.sin(math.pi * t**1.4) ** 0.7


def leaf(
    length,
    width,
    shape,
    nu=9,
    nv=16,
    fold=0.0,
    droop=0.0,
    ruffle=0.0,
    ruffle_freq=6.0,
    phase=0.0,
    serration=0.0,
    teeth=0,
    crinkle=0.0,
    twist=0.0,
):
    """Lámina a lo largo de +Y local con la cara hacia +Z. Devuelve (verts, faces, uvs) en mm.

    fold > 0 levanta los bordes (cuenco); droop curva la punta hacia abajo; ruffle riza el
    margen (lechuga); serration y teeth dentan el borde; crinkle abolla el limbo (espinaca)."""
    verts, uvs = [], []
    pos = Vector((0.0, 0.0, 0.0))
    ds = length / (nv - 1)
    centre = []
    for i in range(nv):
        t = i / (nv - 1)
        a = -droop * t**1.3
        tangent = Vector((0.0, math.cos(a), math.sin(a)))
        normal = Vector((0.0, -math.sin(a), math.cos(a)))
        centre.append((pos.copy(), tangent, normal, t))
        pos += tangent * ds
    for p, tangent, normal, t in centre:
        hw = max(width / 2 * shape(t), width * 0.012)
        if teeth and serration:
            hw *= 1 - serration * ((t * teeth) % 1.0)
        tw = twist * t
        for j in range(nu):
            s = -1 + 2 * j / (nu - 1)
            x = s * hw
            z = fold * hw * s * s
            edge = abs(s) ** 2.6
            z += ruffle * edge * math.sin(TAU * (ruffle_freq * t + 0.35 * s) + phase) * min(1.0, 2 * hw / width + 0.2)
            z += crinkle * math.sin(t * 31 + s * 3) * math.sin(s * 9 + t * 5) * hw * 0.06
            side = Vector((math.cos(tw), 0.0, math.sin(tw)))
            verts.append(p + side * x + normal * z)
            uvs.append(((s + 1) / 2, t))
    faces = []
    for i in range(nv - 1):
        for j in range(nu - 1):
            a = i * nu + j
            faces.append((a, a + 1, a + nu + 1, a + nu))
    return verts, faces, uvs


def tube(points, radii, sides=8, cap=True):
    """Tubo por una polilínea (mm) con transporte paralelo del marco para no torcerse."""
    pts = [Vector(p) for p in points]
    n = len(pts)
    if isinstance(radii, (int, float)):
        radii = [radii] * n
    elif len(radii) != n:
        # Radio inicial y final: se interpola a lo largo del tubo.
        r0, r1 = radii[0], radii[-1]
        radii = [r0 + (r1 - r0) * i / max(1, n - 1) for i in range(n)]
    tangents = []
    for i in range(n):
        d = pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]
        tangents.append(d.normalized() if d.length > 1e-9 else Vector((0, 0, 1)))
    ref = Vector((1, 0, 0)) if abs(tangents[0].x) < 0.9 else Vector((0, 1, 0))
    normal = (ref - tangents[0] * ref.dot(tangents[0])).normalized()
    verts, uvs = [], []
    for i in range(n):
        if i:
            normal = normal - tangents[i] * normal.dot(tangents[i])
            normal = normal.normalized() if normal.length > 1e-9 else normal
        binormal = tangents[i].cross(normal)
        for k in range(sides):
            a = TAU * k / sides
            verts.append(pts[i] + (normal * math.cos(a) + binormal * math.sin(a)) * radii[i])
            uvs.append((k / sides, i / (n - 1)))
    faces = []
    for i in range(n - 1):
        for k in range(sides):
            k2 = (k + 1) % sides
            faces.append((i * sides + k, i * sides + k2, (i + 1) * sides + k2, (i + 1) * sides + k))
    if cap:
        verts.append(pts[-1] + tangents[-1] * radii[-1] * 0.5)
        uvs.append((0.5, 1.0))
        tip = len(verts) - 1
        for k in range(sides):
            faces.append(((n - 1) * sides + k, (n - 1) * sides + (k + 1) % sides, tip))
    return verts, faces, uvs


def sphere(radius, squash=1.0, nu=18, nv=12, deform=None):
    """Esfera paramétrica (mm); deform(theta, phi, r, z) -> (r, z) permite lóbulos y costillas."""
    verts, uvs = [], []
    for i in range(1, nv):
        phi = math.pi * i / nv
        for j in range(nu):
            theta = TAU * j / nu
            r = radius * math.sin(phi)
            z = radius * squash * math.cos(phi)
            if deform:
                r, z = deform(theta, phi, r, z)
            verts.append(Vector((r * math.cos(theta), r * math.sin(theta), z)))
            uvs.append((j / nu, i / nv))
    top = Vector((0, 0, radius * squash))
    bottom = Vector((0, 0, -radius * squash))
    if deform:
        top.z = deform(0, 0, 0, top.z)[1]
        bottom.z = deform(0, math.pi, 0, bottom.z)[1]
    verts += [top, bottom]
    uvs += [(0.5, 0.0), (0.5, 1.0)]
    t, b = len(verts) - 2, len(verts) - 1
    faces = []
    for i in range(nv - 2):
        for j in range(nu):
            j2 = (j + 1) % nu
            faces.append((i * nu + j, i * nu + j2, (i + 1) * nu + j2, (i + 1) * nu + j))
    for j in range(nu):
        j2 = (j + 1) % nu
        faces.append((t, j2, j))
        faces.append((b, (nv - 2) * nu + j, (nv - 2) * nu + j2))
    return verts, faces, uvs


def frame(direction, up=Vector((0, 0, 1))):
    """Matriz de rotación: +Y local hacia direction y +Z local lo más cerca posible de up."""
    y = Vector(direction).normalized()
    z = Vector(up) - y * Vector(up).dot(y)
    if z.length < 1e-6:
        z = Vector((1, 0, 0)) - y * y.x
    z.normalize()
    x = y.cross(z)
    return Matrix((x, y, z)).transposed().to_4x4()


def placed(origin, yaw, pitch, roll=0.0):
    """Traslada a origin y orienta +Y local con rumbo yaw y elevación pitch (radianes)."""
    return (
        Matrix.Translation(Vector(origin))
        @ Matrix.Rotation(yaw, 4, "Z")
        @ Matrix.Rotation(pitch, 4, "X")
        @ Matrix.Rotation(roll, 4, "Y")
    )


def flower(b, origin, facing, size, rng, petal_mat="petal", centre_mat="flower_center", petals=5):
    m = Matrix.Translation(Vector(origin)) @ frame(facing, Vector((0, 0, 1))) @ Matrix.Rotation(-math.pi / 2, 4, "X")
    for k in range(petals):
        yaw = TAU * k / petals + rng.uniform(-0.1, 0.1)
        v, f, uv = leaf(size, size * 0.85, shape_round, nu=5, nv=6, fold=0.25, droop=-0.25)
        b.add(v, f, petal_mat, uv, m @ placed((0, 0, 0.5), yaw, math.radians(12)), age=0.0, rand=rng.random())
    v, f, uv = sphere(size * 0.32, 0.45, 10, 6)
    b.add(v, f, centre_mat, uv, m @ Matrix.Translation((0, 0, size * 0.12)))


def calyx(b, matrix, radius, sepals, rng, length=1.0, droop=0.6):
    for k in range(sepals):
        yaw = TAU * k / sepals + rng.uniform(-0.12, 0.12)
        v, f, uv = leaf(radius * length, radius * 0.38, shape_lanceolate, nu=5, nv=7, fold=0.2, droop=droop)
        b.add(
            v,
            f,
            "calyx",
            uv,
            matrix @ placed((0, 0, 0), yaw, math.radians(rng.uniform(5, 25))),
            age=0.6,
            rand=rng.random(),
        )


# --- Especies ----------------------------------------------------------------


def lettuce(name, seed, lib, scale=1.0):
    rng = random.Random(seed)
    b = Builder(["lettuce", "stem_pale"])
    v, f, uv = tube([(0, 0, -18), (0, 0, 6)], [9 * scale, 7 * scale], 10)
    b.add(v, f, "stem_pale", uv)
    n = 28
    for i in range(n):
        a = i / (n - 1)
        yaw = i * GOLDEN + rng.uniform(-0.15, 0.15)
        length = (52 + 118 * a**0.85) * scale * rng.uniform(0.9, 1.08)
        width = length * (1.0 - 0.18 * a) * rng.uniform(0.92, 1.05)
        pitch = math.radians(80 - 58 * a**0.9 + rng.uniform(-6, 6))
        v, f, uv = leaf(
            length,
            width,
            shape_lettuce,
            nu=13,
            nv=22,
            fold=0.95 - 0.75 * a,
            droop=0.35 + 1.0 * a,
            ruffle=(3.0 + 7.5 * a) * scale,
            ruffle_freq=rng.uniform(5.5, 8.5),
            phase=rng.uniform(0, TAU),
            crinkle=0.6,
            twist=rng.uniform(-0.15, 0.15),
        )
        r0 = (3 + 9 * a) * scale
        origin = (r0 * math.cos(yaw + math.pi / 2), r0 * math.sin(yaw + math.pi / 2), (2 + 6 * (1 - a)) * scale)
        b.add(v, f, "lettuce", uv, placed(origin, yaw, pitch), age=a, rand=rng.random())
    return b.build(name, lib)


def spinach(name, seed, lib, scale=1.0):
    rng = random.Random(seed)
    b = Builder(["spinach", "stem"])
    n = 17
    for i in range(n):
        a = i / (n - 1)
        yaw = i * GOLDEN + rng.uniform(-0.2, 0.2)
        elev = math.radians(78 - 30 * a + rng.uniform(-5, 5))
        plen = (38 + 42 * a) * scale
        d = Vector((math.cos(yaw + math.pi / 2), math.sin(yaw + math.pi / 2), 0))
        pts = []
        for k in range(6):
            s = k / 5
            e = elev - math.radians(18) * s
            pts.append(d * (plen * s * math.cos(e)) + Vector((0, 0, plen * s * math.sin(e) + 4)))
        v, f, uv = tube(pts, [2.4 * scale, 1.6 * scale], 6, cap=False)
        b.add(v, f, "stem", uv)
        length = (70 + 55 * a**0.8) * scale * rng.uniform(0.92, 1.08)
        v, f, uv = leaf(
            length,
            length * 0.64,
            shape_spade,
            nu=11,
            nv=18,
            fold=0.3,
            droop=0.25 + 0.55 * a,
            crinkle=1.8,
            twist=rng.uniform(-0.2, 0.2),
            ruffle=1.2 * scale,
            ruffle_freq=4,
        )
        b.add(v, f, "spinach", uv, placed(pts[-1], yaw, elev - math.radians(34)), age=0.4 + 0.6 * a, rand=rng.random())
    return b.build(name, lib)


def basil(name, seed, lib, scale=1.0):
    rng = random.Random(seed)
    b = Builder(["basil", "stem"])

    def shoot(base, direction, height, nodes, leaf0, depth):
        pts = [Vector(base)]
        d = Vector(direction).normalized()
        step = height / nodes
        node_pts = []
        for k in range(nodes):
            d = (d + Vector((rng.uniform(-0.08, 0.08), rng.uniform(-0.08, 0.08), 0.35))).normalized()
            pts.append(pts[-1] + d * step * (1.15 - 0.4 * k / nodes))
            node_pts.append((pts[-1].copy(), d.copy(), k))
        radii = [max(0.9, (3.2 - 2.0 * i / len(pts)) * scale * (0.8 if depth else 1.0)) for i in range(len(pts))]
        v, f, uv = tube(pts, radii, 7)
        b.add(v, f, "stem", uv)
        for p, d, k in node_pts:
            a = k / max(1, nodes - 1)
            for side in (0, math.pi):
                yaw = k * math.pi / 2 + side + rng.uniform(-0.15, 0.15)
                length = (leaf0 - (leaf0 - 26) * a**1.1) * scale * rng.uniform(0.9, 1.1)
                pitch = math.radians(18 + 40 * a + rng.uniform(-8, 8))
                petiole = Vector((math.cos(yaw + math.pi / 2), math.sin(yaw + math.pi / 2), 0.25)) * 10 * scale
                v, f, uv = tube([p, p + petiole], 1.0 * scale, 5, cap=False)
                b.add(v, f, "stem", uv)
                v, f, uv = leaf(
                    length,
                    length * 0.62,
                    shape_ovate,
                    nu=11,
                    nv=16,
                    fold=-0.42,
                    droop=0.35 + 0.2 * (1 - a),
                    crinkle=0.7,
                    twist=rng.uniform(-0.2, 0.2),
                )
                b.add(v, f, "basil", uv, placed(p + petiole, yaw, pitch), age=0.3 + 0.6 * (1 - a), rand=rng.random())
            if depth == 0 and k in (1, 2) and rng.random() < 0.85:
                yaw = k * math.pi / 2 + math.pi / 4 + rng.choice((0, math.pi))
                out = Vector((math.cos(yaw), math.sin(yaw), 1.4))
                shoot(p, out, height * 0.45, 3, leaf0 * 0.72, 1)
        tip = pts[-1]
        for k in range(4):
            yaw = k * math.pi / 2 + 0.4
            v, f, uv = leaf(18 * scale, 11 * scale, shape_ovate, nu=7, nv=8, fold=-0.3, droop=0.1)
            b.add(v, f, "basil", uv, placed(tip, yaw, math.radians(62)), age=0.0, rand=rng.random())

    shoot((0, 0, 0), (rng.uniform(-0.1, 0.1), rng.uniform(-0.1, 0.1), 1), 250 * scale, 5, 66, 0)
    return b.build(name, lib)


def _strawberry_fruit(length, radius, rng):
    def deform(theta, phi, r, z):
        t = min(1.0, max(0.0, (z / (length / 2) + 1) / 2))
        prof = math.sin(math.pi / 2 * min(1.0, t / 0.8) ** 0.62) * (1 - 0.4 * max(0.0, (t - 0.8) / 0.2) ** 2)
        wobble = 1 + 0.03 * math.sin(3 * theta + rng.uniform(0, 0.01))
        return radius * prof * wobble, z

    return sphere(length / 2, 1.0, 16, 12, deform)


def strawberry(name, seed, lib, scale=1.0, down=(0, 0, -1)):
    rng = random.Random(seed)
    b = Builder(["strawberry_leaf", "stem", "strawberry", "strawberry_unripe", "calyx", "petal", "flower_center"])
    g = Vector(down).normalized()
    n = 10
    for i in range(n):
        a = i / (n - 1)
        yaw = i * GOLDEN + rng.uniform(-0.2, 0.2)
        L = (110 + 60 * a) * scale * rng.uniform(0.9, 1.1)
        d = Vector((math.cos(yaw + math.pi / 2), math.sin(yaw + math.pi / 2), 0))
        pts = []
        for k in range(8):
            s = k / 7
            pts.append(d * (L * (0.12 * s + 0.42 * s * s)) + Vector((0, 0, L * 0.78 * (s - 0.32 * s * s))))
        v, f, uv = tube(pts, [2.0 * scale, 1.4 * scale], 6, cap=False)
        b.add(v, f, "stem", uv)
        tip = pts[-1]
        size = (52 + 20 * a) * scale * rng.uniform(0.9, 1.1)
        for k, side in enumerate((-0.95, 0.0, 0.95)):
            ly = yaw + side
            pitch = math.radians(12 + rng.uniform(-6, 10) - (4 if side else 0))
            sz = size * (1.0 if side == 0 else 0.88)
            v, f, uv = leaf(
                sz, sz * 0.74, shape_round, nu=11, nv=14, fold=0.38, droop=0.18, serration=0.11, teeth=10, crinkle=1.0
            )
            b.add(v, f, "strawberry_leaf", uv, placed(tip, ly, pitch), age=0.4 + 0.6 * a, rand=rng.random())
    for k in range(rng.randint(4, 6)):
        yaw = rng.uniform(0, TAU)
        out = Vector((math.cos(yaw), math.sin(yaw), 0))
        L = rng.uniform(95, 140) * scale
        pts = []
        for j in range(8):
            s = j / 7
            pts.append(out * L * 0.55 * s + Vector((0, 0, L * 0.3 * s)) + g * L * 0.85 * s * s)
        v, f, uv = tube(pts, 1.3 * scale, 5, cap=False)
        b.add(v, f, "stem", uv)
        ripe = rng.random() < 0.72
        flen = rng.uniform(34, 44) * scale * (1 if ripe else 0.75)
        hang = Matrix.Translation(pts[-1] + g * (flen / 2 + 2)) @ frame(out, -g)
        v, f, uv = _strawberry_fruit(flen, flen * 0.4, rng)
        b.add(v, f, "strawberry" if ripe else "strawberry_unripe", uv, hang)
        calyx(b, Matrix.Translation(pts[-1] + g * 2.5) @ frame(out, -g), flen * 0.42, 9, rng, length=1.0, droop=0.5)
    for k in range(2):
        yaw = rng.uniform(0, TAU)
        out = Vector((math.cos(yaw), math.sin(yaw), 0))
        tip = out * 55 * scale + Vector((0, 0, 70 * scale))
        v, f, uv = tube([(0, 0, 0), out * 25 * scale + Vector((0, 0, 50 * scale)), tip], 1.1 * scale, 5, cap=False)
        b.add(v, f, "stem", uv)
        flower(b, tip, out + Vector((0, 0, 0.6)), 11 * scale, rng)
    return b.build(name, lib)


def _tomato_fruit(radius, rng):
    def deform(theta, phi, r, z):
        rib = 1 + 0.035 * math.cos(6 * theta) * max(0.0, math.cos(phi))
        return r * rib * rng.uniform(0.995, 1.005), z

    return sphere(radius, 0.82, 20, 12, deform)


def tomato(name, seed, lib, scale=1.0):
    rng = random.Random(seed)
    b = Builder(
        ["tomato_leaf", "stem", "tomato_red", "tomato_orange", "tomato_green", "calyx", "petal_yellow", "flower_center"]
    )
    height = 1020 * scale
    pts = []
    for k in range(25):
        z = height * k / 24
        pts.append(Vector((18 * math.sin(k * 0.55) * scale, 14 * math.cos(k * 0.4) * scale, z)))
    radii = [(7.5 - 4.0 * k / 24) * scale for k in range(25)]
    v, f, uv = tube(pts, radii, 9)
    b.add(v, f, "stem", uv)

    def stem_point(z):
        k = min(23, int(z / height * 24))
        t = z / height * 24 - k
        return pts[k].lerp(pts[k + 1], t)

    leaf_z = [180 + 82 * k for k in range(11)]
    for i, z in enumerate(leaf_z):
        z *= scale
        if z > height - 40:
            break
        a = i / len(leaf_z)
        yaw = i * GOLDEN + rng.uniform(-0.2, 0.2)
        base = stem_point(z)
        out = Vector((math.cos(yaw), math.sin(yaw), 0))
        length = (290 - 120 * a) * scale * rng.uniform(0.9, 1.08)
        rach = []
        for k in range(9):
            s = k / 8
            rach.append(base + out * length * s * 0.92 + Vector((0, 0, length * (0.42 * s - 0.48 * s * s))))
        v, f, uv = tube(rach, [2.6 * scale, 1.2 * scale], 6, cap=False)
        b.add(v, f, "stem", uv)
        for frac, size, paired in (
            (0.3, 0.78, True),
            (0.45, 0.35, True),
            (0.58, 0.92, True),
            (0.72, 0.4, True),
            (0.84, 0.95, True),
            (1.0, 1.1, False),
        ):
            idx = frac * 8
            k = min(7, int(idx))
            p = rach[k].lerp(rach[k + 1], idx - k)
            tangent = (rach[min(8, k + 1)] - rach[k]).normalized()
            side = tangent.cross(Vector((0, 0, 1))).normalized()
            L = 62 * size * scale * rng.uniform(0.88, 1.1)
            sides = (1, -1) if paired else (0,)
            for sgn in sides:
                direction = (
                    (side * sgn * math.cos(math.radians(50)) + tangent * math.sin(math.radians(50))) if sgn else tangent
                )
                direction = (direction + Vector((0, 0, rng.uniform(-0.15, 0.2)))).normalized()
                v, f, uv = leaf(
                    L,
                    L * 0.52,
                    shape_ovate,
                    nu=9,
                    nv=14,
                    fold=0.22,
                    droop=0.35,
                    serration=0.14,
                    teeth=7,
                    crinkle=1.6,
                    twist=rng.uniform(-0.3, 0.3),
                )
                b.add(
                    v,
                    f,
                    "tomato_leaf",
                    uv,
                    Matrix.Translation(p) @ frame(direction),
                    age=0.4 + 0.6 * (1 - a),
                    rand=rng.random(),
                )
    trusses = [(300, "tomato_red"), (520, "tomato_red"), (720, "tomato_orange"), (900, "tomato_green")]
    for t_index, (z, colour) in enumerate(trusses):
        z *= scale
        yaw = t_index * 2.1 + rng.uniform(-0.3, 0.3)
        out = Vector((math.cos(yaw), math.sin(yaw), 0))
        base = stem_point(z)
        stalk = [
            base,
            base + out * 45 * scale + Vector((0, 0, 10 * scale)),
            base + out * 95 * scale - Vector((0, 0, 25 * scale)),
        ]
        v, f, uv = tube(stalk, 2.4 * scale, 6, cap=False)
        b.add(v, f, "stem", uv)
        count = rng.randint(4, 6)
        for k in range(count):
            s = (k + 0.5) / count
            p = stalk[1].lerp(stalk[2], s) if s > 0.5 else stalk[0].lerp(stalk[1], s * 2)
            zig = out.cross(Vector((0, 0, 1))) * (1 if k % 2 else -1) * 22 * scale
            r = rng.uniform(22, 28) * scale * (0.8 if colour == "tomato_green" else 1.0)
            centre = p + zig - Vector((0, 0, r + 14 * scale))
            v, f, uv = tube([p, p + zig * 0.6, centre + Vector((0, 0, r * 0.8))], 1.4 * scale, 5, cap=False)
            b.add(v, f, "stem", uv)
            col = colour
            if colour == "tomato_orange" and rng.random() < 0.4:
                col = "tomato_red"
            if colour == "tomato_red" and t_index == 1 and rng.random() < 0.3:
                col = "tomato_orange"
            v, f, uv = _tomato_fruit(r, rng)
            b.add(v, f, col, uv, Matrix.Translation(centre) @ Matrix.Rotation(rng.uniform(0, TAU), 4, "Z"))
            calyx(b, Matrix.Translation(centre + Vector((0, 0, r * 0.78))), r * 0.7, 6, rng, length=1.0, droop=0.35)
    for k in range(3):
        z = (980 + 15 * k) * scale
        yaw = 4.0 + k * 0.9
        out = Vector((math.cos(yaw), math.sin(yaw), 0))
        base = stem_point(min(z, height - 5))
        tip = base + out * 45 * scale - Vector((0, 0, 10 * scale))
        v, f, uv = tube([base, tip], 1.3 * scale, 5, cap=False)
        b.add(v, f, "stem", uv)
        flower(b, tip, out - Vector((0, 0, 0.7)), 10 * scale, rng, petal_mat="petal_yellow", petals=5)
    return b.build(name, lib)


def _pepper_fruit(height, radius, rng):
    lobes = rng.choice((3, 4))

    def deform(theta, phi, r, z):
        t = phi / math.pi
        lobe = 1 + 0.11 * math.cos(lobes * theta) * (0.4 + 0.6 * t)
        shoulder = 0.55 + 0.45 * math.sin(math.pi / 2 * min(1.0, t / 0.3))
        taper = 1 - 0.12 * t
        z2 = z
        if t > 0.75:
            z2 -= height * 0.07 * max(0.0, math.cos(lobes * theta)) * (t - 0.75) / 0.25
        if t < 0.15:
            z2 -= height * 0.12 * (0.15 - t) / 0.15
        return radius * math.sin(phi) ** 0.55 * lobe * shoulder * taper, z2

    return sphere(height / 2, 1.0, 24, 16, deform)


def pepper(name, seed, lib, scale=1.0):
    rng = random.Random(seed)
    b = Builder(["pepper_leaf", "stem", "pepper_red", "pepper_green", "calyx"])
    forks = []

    def branch(base, direction, length, depth, radius):
        d = Vector(direction).normalized()
        pts = [Vector(base)]
        for k in range(5):
            d = (d + Vector((rng.uniform(-0.06, 0.06), rng.uniform(-0.06, 0.06), 0.12))).normalized()
            pts.append(pts[-1] + d * length / 5)
        v, f, uv = tube(pts, [radius, radius * 0.75], 8, cap=depth >= 2)
        b.add(v, f, "stem", uv)
        for k in range(1, 5):
            p = pts[k]
            yaw = rng.uniform(0, TAU)
            L = rng.uniform(70, 105) * scale * (1.0 - 0.15 * depth)
            pet = Vector((math.cos(yaw), math.sin(yaw), 0.35)).normalized() * 22 * scale
            v, f, uv = tube([p, p + pet], 1.4 * scale, 5, cap=False)
            b.add(v, f, "stem", uv)
            v, f, uv = leaf(
                L,
                L * 0.44,
                shape_elliptic,
                nu=9,
                nv=15,
                fold=0.18,
                droop=0.45,
                crinkle=0.5,
                ruffle=1.6 * scale,
                ruffle_freq=3,
                twist=rng.uniform(-0.25, 0.25),
            )
            b.add(
                v,
                f,
                "pepper_leaf",
                uv,
                placed(p + pet, yaw - math.pi / 2, math.radians(rng.uniform(8, 32))),
                age=0.3 + 0.2 * depth,
                rand=rng.random(),
            )
        tip = pts[-1]
        if depth < 2:
            forks.append(tip)
            spread = math.radians(28)
            yaw = math.atan2(d.y, d.x) + rng.uniform(0, math.pi)
            for sgn in (1, -1):
                side = Vector((math.cos(yaw), math.sin(yaw), 0)) * math.sin(spread) * sgn
                branch(tip, d * math.cos(spread) + side + Vector((0, 0, 0.15)), length * 0.82, depth + 1, radius * 0.72)
        else:
            forks.append(pts[3])
            for k in range(3):
                yaw = k * 2.1
                v, f, uv = leaf(34 * scale, 16 * scale, shape_elliptic, nu=7, nv=8, fold=0.2, droop=0.1)
                b.add(v, f, "pepper_leaf", uv, placed(tip, yaw, math.radians(50)), age=0.0, rand=rng.random())

    branch((0, 0, 0), (0, 0, 1), 190 * scale, 0, 7.0 * scale)
    colours = ["pepper_red", "pepper_red", "pepper_green", "pepper_red", "pepper_green", "pepper_red"]
    for k, p in enumerate(forks[:6]):
        yaw = rng.uniform(0, TAU)
        out = Vector((math.cos(yaw), math.sin(yaw), 0))
        h = rng.uniform(82, 96) * scale
        r = rng.uniform(36, 42) * scale
        stalk_end = p + out * 30 * scale - Vector((0, 0, 18 * scale))
        v, f, uv = tube([p, p + out * 20 * scale + Vector((0, 0, 6 * scale)), stalk_end], 3.2 * scale, 7, cap=False)
        b.add(v, f, "stem", uv)
        centre = stalk_end - Vector((0, 0, h / 2 + 2))
        v, f, uv = _pepper_fruit(h, r, rng)
        tilt = Matrix.Rotation(rng.uniform(-0.15, 0.15), 4, "X") @ Matrix.Rotation(rng.uniform(0, TAU), 4, "Z")
        b.add(v, f, colours[k % len(colours)], uv, Matrix.Translation(centre) @ tilt)
        calyx(b, Matrix.Translation(stalk_end + Vector((0, 0, -4))), r * 0.45, 6, rng, length=0.9, droop=1.2)
    return b.build(name, lib)


GENERATORS = {
    "LETTUCE": lettuce,
    "SPINACH": spinach,
    "BASIL": basil,
    "STRAWBERRY": strawberry,
    "TOMATO": tomato,
    "PEPPER": pepper,
}


def variants(crop, lib, count=3, scale=1.0, **kwargs):
    """Crea count variantes de una especie (cada una con semilla distinta) en la colección activa."""
    gen = GENERATORS[crop]
    out = []
    for k in range(count):
        obj = gen("{}_{}".format(crop.lower(), k), 1000 + 37 * k + sum(map(ord, crop)), lib, scale, **kwargs)
        out.append(obj)
    return out
