"""Export the four SmartPot systems from their .blend files as one OBJ per material, ready for Bob.

Usage (from docs/hardware):
  blender -b --factory-startup -P bob/tools/export_systems.py -- [pot nft tower raft]

Writes build/bob/systems/<key>/<material>.obj (Z up, 1 unit = 100 mm, base at z=0, centred in XY) and
system.json with the look of every material, its bounding box and the grow lamps.
"""

import json
import os
import sys

import bpy
from mathutils import Vector

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "build", "bob", "systems")
CODES = {"pot": "SP-POT", "nft": "SP-NFT", "tower": "SP-TWR", "raft": "SP-RFT"}
CROPS = {"pot": "TOMATO", "nft": "LETTUCE", "tower": "STRAWBERRY", "raft": "LETTUCE"}
SCALE = 10.0  # de metros de Blender a unidades de Bob (100 mm)
LAMPS = ("led_strip", "led_board")
HOUSING = "lamp_housing"  # carcasa de las barras y placas de LED
TONES = ("young", "mid", "old")
# Sistemas con el cultivo dentro de un tanque: material del agua (paredes interiores) y del tanque (borde).
TANKS = {"raft": ("water", "hdpe_black")}
# Objetivo del primer plano de crecimiento de cada sistema (unidades de Bob, el mismo de grow_<key>.pipe) y radio en
# que las plantas reciben un segundo nivel de subdivisión. Con uno solo, los rizos de la lechuga (unas tres filas de
# la malla base por onda) se veían como papel arrugado y las fresas como gemas talladas; con dos en todo el rack NFT
# pasaría de 8 millones de triángulos, así que solo se refinan las plantas que ese plano ve de cerca.
DETAIL = {
    "pot": ((-0.50, -0.85, 12.00), 99.0),
    "nft": ((-1.20, -0.60, 10.20), 4.5),
    "tower": ((0.25, -0.90, 12.00), 3.0),
    "raft": ((-0.40, -2.20, 9.70), 99.0),
}
CROP_PREFIXES = ("leaf_", "fruit_")


def linear_to_hex(rgb):
    out = []
    for c in rgb[:3]:
        c = min(max(c, 0.0), 1.0)
        s = c * 12.92 if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055
        out.append(int(round(s * 255)))
    return "#{:02x}{:02x}{:02x}".format(*out)


def socket_colour(socket, depth=0):
    """Color representativo de una entrada, siguiendo rampas y mezclas."""
    if not socket.is_linked or depth > 6:
        v = socket.default_value
        return tuple(v[:3]) if hasattr(v, "__len__") else (v, v, v)
    node = socket.links[0].from_node
    if node.bl_idname == "ShaderNodeValToRGB":
        els = node.color_ramp.elements
        return tuple(sum(e.color[i] for e in els) / len(els) for i in range(3))
    for inp in node.inputs:
        if inp.type == "RGBA" and inp.enabled:
            return socket_colour(inp, depth + 1)
    return (0.5, 0.5, 0.5)


def look(material):
    data = {"color": "#808080", "rough": 0.6, "metal": 0.0, "transmission": 0.0, "emission": 0.0}
    nt = material.node_tree if material else None
    if nt is None:
        return data
    bsdf = next((n for n in nt.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled"), None)
    em = next((n for n in nt.nodes if n.bl_idname == "ShaderNodeEmission"), None)
    if bsdf is not None:
        data["color"] = linear_to_hex(socket_colour(bsdf.inputs["Base Color"]))
        data["rough"] = round(bsdf.inputs["Roughness"].default_value, 3)
        data["metal"] = round(bsdf.inputs["Metallic"].default_value, 3)
        data["transmission"] = round(bsdf.inputs["Transmission Weight"].default_value, 3)
    if em is not None:
        data["emission"] = round(em.inputs["Strength"].default_value, 2)
        if bsdf is None:
            data["color"] = linear_to_hex(socket_colour(em.inputs["Color"]))
    return data


def hidden_collections():
    return {c.name for c in bpy.data.collections if c.hide_render} | {"Studio"}


def visible(obj):
    if obj.type not in {"MESH", "CURVE", "FONT"} or obj.original.hide_render:
        return False
    hidden = hidden_collections()
    return not any(c.name in hidden for c in obj.original.users_collection)


def scene_offset():
    """Desplazamiento aproximado de la exportación (centro en XY y base en z=0), a partir de las cajas evaluadas."""
    dg = bpy.context.evaluated_depsgraph_get()
    points = []
    for inst in dg.object_instances:
        obj = inst.object
        # Solo mallas con caras: la caja de una curva evaluada (mangueras, cables) incluye sus asas y bajaba la base
        # casi un metro; las curvas nunca son el extremo del sistema.
        if visible(obj) and obj.type == "MESH" and len(obj.data.polygons):
            matrix = inst.matrix_world
            points += [matrix @ Vector(corner) * SCALE for corner in obj.bound_box]
    lo, hi = box_of(points)
    return Vector(((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2]))


def is_crop(obj):
    return any(s.material and s.material.name.startswith(CROP_PREFIXES) for s in obj.material_slots)


def smooth_plants(key):
    """Un nivel de subdivisión en el follaje y dos en las plantas cercanas al objetivo del primer plano."""
    subs = [(obj, mod) for obj in bpy.data.objects for mod in obj.modifiers if mod.type == "SUBSURF"]
    for _obj, mod in subs:
        mod.levels = 1
    target, radius = DETAIL[key]
    offset = scene_offset()
    fine = 0
    for obj, mod in subs:
        if not is_crop(obj) or not visible(obj):
            continue
        corners = [obj.matrix_world @ Vector(c) * SCALE - offset for c in obj.bound_box]
        centre = sum(corners, Vector()) / len(corners)
        if (centre - Vector(target)).length <= radius:
            mod.levels = 2
            fine += 1
    print(
        "SUBDIVIDED",
        key,
        fine,
        "crop plants at level 2 of",
        sum(is_crop(o) and visible(o) for o, _m in subs),
        flush=True,
    )


def instance_key(inst):
    """Objeto original y matriz en mundo: identifica una copia concreta de una geometría."""
    matrix = tuple(round(v, 6) for row in inst.matrix_world for v in row)
    return inst.object.original.name, matrix


def collect():
    """Triángulos en mundo agrupados por material; las hojas se separan en tres tonos por edad."""
    dg = bpy.context.evaluated_depsgraph_get()
    hidden = hidden_collections()
    groups, lamps, seen = {}, [], set()
    for inst in dg.object_instances:
        obj = inst.object
        if obj.type not in {"MESH", "CURVE", "FONT"} or obj.original.hide_render:
            continue
        if any(c.name in hidden for c in obj.original.users_collection):
            continue
        # En Blender 4 y 5 una curva o un texto evaluado aparece dos veces en object_instances: como el objeto
        # CURVE/FONT y como su propia malla instanciada (is_instance, con la curva de padre), en el mismo sitio.
        # Exportar las dos duplicaba cada cara de mangueras, cables, rótulos y textos del LCD.
        ident = instance_key(inst)
        if ident in seen:
            continue
        seen.add(ident)
        try:
            mesh = obj.to_mesh()
        except RuntimeError:
            continue
        if mesh is None or not mesh.polygons:
            obj.to_mesh_clear()
            continue
        matrix = inst.matrix_world.copy()
        points = [matrix @ v.co * SCALE for v in mesh.vertices]
        names = [s.material.name if s.material else "default" for s in obj.material_slots] or ["default"]
        mats = [s.material for s in obj.material_slots] or [None]
        mesh.calc_loop_triangles()
        uv = mesh.uv_layers.active.data if mesh.uv_layers.active else None
        age = mesh.attributes.get("age")
        rnd = mesh.attributes.get("leafrand")
        flip = matrix.determinant() < 0
        maps, boxes = {}, {}
        for name in set(names):
            if name in LAMPS:
                polys = [p for p in mesh.polygons if names[min(p.material_index, len(names) - 1)] == name]
                boxes[name] = box_of([points[i] for p in polys for i in p.vertices])
                lamps.append(boxes[name])
        for tri in mesh.loop_triangles:
            slot = min(tri.material_index, len(names) - 1)
            name = names[slot]
            if name in boxes and not emits(boxes[name], [points[i] for i in tri.vertices], flip):
                name = HOUSING
            value = None
            if name.startswith("leaf_") and age and rnd:
                value = sum(age.data[v].value + 0.25 * rnd.data[v].value for v in tri.vertices) / 3
            group = groups.setdefault(name, {"material": mats[slot], "verts": [], "uvs": [], "tris": [], "values": []})
            remap = maps.setdefault(name, {})
            face = []
            for loop, vert in zip(tri.loops, tri.vertices):
                coord = (round(uv[loop].uv.x, 4), round(uv[loop].uv.y, 4)) if uv else (0.0, 0.0)
                key = (vert, coord) if value is not None else (vert,)
                if key not in remap:
                    remap[key] = len(group["verts"])
                    group["verts"].append(points[vert])
                    group["uvs"].append(coord)
                face.append(remap[key])
            if flip:
                face.reverse()
            group["tris"].append(face)
            group["values"].append(value)
        obj.to_mesh_clear()
    return groups, lamps


def emits(box, tri, flip):
    """Cara emisora de una barra o placa de LED: la que mira a las plantas.

    Abajo en las barras y placas horizontales; hacia el eje de la torre en las barras verticales. El resto de la
    pieza es la carcasa: si brillara entera, la barra se vería como un tubo de neón y la placa encendida por arriba.
    """
    a, b, c = (Vector(p) for p in tri)
    n = (b - a).cross(c - a)
    if n.length == 0:
        return False
    n = n.normalized() * (-1 if flip else 1)
    size = [box[1][i] - box[0][i] for i in range(3)]
    if size[2] <= max(size[0], size[1]):
        return n.z < -0.5
    centre = Vector(((box[0][0] + box[1][0]) / 2, (box[0][1] + box[1][1]) / 2, 0))
    if centre.length == 0:
        return False
    return n.dot(-centre.normalized()) > 0.5


def box_of(points):
    lo = [min(p[i] for p in points) for i in range(3)]
    hi = [max(p[i] for p in points) for i in range(3)]
    return [lo, hi]


def split_tones(groups):
    for name in [n for n, g in groups.items() if g["values"] and g["values"][0] is not None]:
        group = groups.pop(name)
        order = sorted(group["values"])
        cuts = (order[len(order) // 3], order[2 * len(order) // 3])
        for k, tone in enumerate(TONES):
            tris = [t for t, v in zip(group["tris"], group["values"]) if (v > cuts[0]) + (v > cuts[1]) == k]
            if not tris:
                continue
            used = sorted({i for t in tris for i in t})
            remap = {old: new for new, old in enumerate(used)}
            groups[name + "_" + tone] = {
                "material": group["material"],
                "verts": [group["verts"][i] for i in used],
                "uvs": [group["uvs"][i] for i in used],
                "tris": [[remap[i] for i in t] for t in tris],
                "values": [],
            }


def contain(key, groups):
    """Recorta las hojas que atraviesan las paredes del tanque por debajo del borde.

    En la balsa las hojas exteriores de las lechugas de la orilla se modelaron más anchas que el tanque y, por
    debajo del borde, asomaban por fuera de la pared. Se quita cada triángulo de hoja cuyo centro queda por debajo
    del borde y fuera de las paredes interiores (la caja del agua); lo que cuelga por encima del borde se conserva.
    Los vértices que quedan sin uso los descarta clean().
    """
    if key not in TANKS:
        return 0
    water, tank = (groups.get(name) for name in TANKS[key])
    if not water or not tank:
        return 0
    lo, hi = box_of(water["verts"])
    rim = box_of(tank["verts"])[1][2]
    margin = 0.01
    dropped = 0
    for name, group in groups.items():
        if not name.startswith("leaf_"):
            continue
        keep = []
        for tri in group["tris"]:
            c = [sum(group["verts"][i][k] for i in tri) / 3 for k in range(3)]
            inside = all(lo[k] + margin <= c[k] <= hi[k] - margin for k in (0, 1))
            if inside or c[2] >= rim:
                keep.append(tri)
        dropped += len(group["tris"]) - len(keep)
        group["tris"] = keep
    return dropped


def clean(group, offset):
    """Quita caras repetidas (mismos tres puntos, en cualquier sentido) y triángulos sin área.

    Se compara con las coordenadas tal como se escriben en el OBJ (4 decimales tras restar el desplazamiento):
    así también caen las tapas de dos cables o mangueras que terminan en el mismo punto, que en Blender son
    objetos distintos y solo coinciden al redondear. Dos caras coincidentes se pelean en el render (z-fighting);
    una astilla sin área no se ve pero ensucia la malla.
    """
    verts = group["verts"]
    pos = [tuple(round(p[i] - offset[i], 4) for i in range(3)) for p in verts]
    keep, seen = [], set()
    for tri in group["tris"]:
        key = tuple(sorted(pos[i] for i in tri))
        if key in seen or len(set(key)) < 3:
            continue
        a, b, c = (Vector(verts[i]) for i in tri)
        if (b - a).cross(c - a).length < 1e-9:
            continue
        seen.add(key)
        keep.append(tri)
    dropped = len(group["tris"]) - len(keep)
    used = sorted({i for t in keep for i in t})
    remap = {old: new for new, old in enumerate(used)}
    group["verts"] = [verts[i] for i in used]
    group["uvs"] = [group["uvs"][i] for i in used]
    group["tris"] = [[remap[i] for i in t] for t in keep]
    return dropped


def write_obj(path, group, offset, with_uv):
    lines = ["v {:.4f} {:.4f} {:.4f}".format(*(Vector(p) - offset)) for p in group["verts"]]
    if with_uv:
        lines += ["vt {:.4f} {:.4f}".format(*c) for c in group["uvs"]]
        lines += ["f {0}/{0} {1}/{1} {2}/{2}".format(*(i + 1 for i in t)) for t in group["tris"]]
    else:
        lines += ["f {} {} {}".format(*(i + 1 for i in t)) for t in group["tris"]]
    with open(path, "w", encoding="ascii", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")


def export(key):
    bpy.ops.wm.open_mainfile(filepath=os.path.join(ROOT, "models", "SmartPot_{}.blend".format(CODES[key])))
    smooth_plants(key)
    groups, lamps = collect()
    split_tones(groups)
    trimmed = contain(key, groups)
    if trimmed:
        print("CONTAINED", key, trimmed, "leaf triangles outside the tank walls", flush=True)
    lo, hi = box_of([p for g in groups.values() for p in g["verts"]])
    offset = Vector(((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2]))
    for name, group in sorted(groups.items()):
        dropped = clean(group, offset)
        if dropped:
            print("CLEANED", key, name, dropped, "coincident or empty triangles", flush=True)
        if not group["tris"]:
            del groups[name]
    lo, hi = box_of([p for g in groups.values() for p in g["verts"]])

    def moved(box):
        return [[round(box[i][j] - offset[j], 3) for j in range(3)] for i in range(2)]

    folder = os.path.join(OUT, key)
    os.makedirs(folder, exist_ok=True)
    for old in os.listdir(folder):
        if old.endswith(".obj"):
            os.remove(os.path.join(folder, old))
    info = {"crop": CROPS[key], "bbox": moved([lo, hi]), "lamps": [moved(b) for b in lamps], "materials": {}}
    for name, group in sorted(groups.items()):
        leafy = name.startswith("leaf_")
        write_obj(os.path.join(folder, name + ".obj"), group, offset, leafy)
        entry = look(group["material"])
        entry["triangles"] = len(group["tris"])
        entry["bbox"] = moved(box_of(group["verts"]))
        info["materials"][name] = entry
    info["triangles"] = sum(m["triangles"] for m in info["materials"].values())
    with open(os.path.join(folder, "system.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(info, fh, indent=1)
    print("EXPORTED", key, "triangles", info["triangles"], "bbox", info["bbox"], flush=True)


def main():
    keys = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    for key in keys or list(CODES):
        export(key)


if __name__ == "__main__":
    main()
