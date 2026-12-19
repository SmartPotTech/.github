"""Web-ready glTF export: meshes only, simple PBR materials, Draco compression and part extras."""

import os

import bpy

from . import mat

_KEEP = ("_web",)


def _colour(socket, depth=0):
    """Color representativo de una entrada (sigue rampas y mezclas) para un material PBR simple."""
    if not socket.is_linked or depth > 5:
        v = socket.default_value
        return tuple(v[:4]) if hasattr(v, "__len__") else (v, v, v, 1.0)
    node = socket.links[0].from_node
    if node.bl_idname == "ShaderNodeValToRGB":
        els = node.color_ramp.elements
        c = [sum(e.color[i] for e in els) / len(els) for i in range(4)]
        return tuple(c)
    if node.bl_idname == "ShaderNodeRGB":
        return tuple(node.outputs[0].default_value)
    for inp in node.inputs:
        if inp.type == "RGBA" and inp.enabled:
            return _colour(inp, depth + 1)
    return None


def simplify(material):
    nt = material.node_tree
    if nt is None or material.name.endswith(_KEEP):
        return
    bsdf = next((n for n in nt.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled"), None)
    em = next((n for n in nt.nodes if n.bl_idname == "ShaderNodeEmission"), None)
    base, rough, metal, trans, emit, emit_str = (0.8, 0.8, 0.8, 1.0), 0.6, 0.0, 0.0, None, 0.0
    if bsdf is not None:
        base = _colour(bsdf.inputs["Base Color"]) or tuple(material.diffuse_color)
        if not bsdf.inputs["Roughness"].is_linked:
            rough = bsdf.inputs["Roughness"].default_value
        if not bsdf.inputs["Metallic"].is_linked:
            metal = bsdf.inputs["Metallic"].default_value
        trans = bsdf.inputs["Transmission Weight"].default_value
        if bsdf.inputs["Emission Strength"].default_value > 0:
            emit = _colour(bsdf.inputs["Emission Color"])
            emit_str = min(bsdf.inputs["Emission Strength"].default_value, 3.0)
    elif em is not None:
        emit = _colour(em.inputs["Color"])
        base = emit
        emit_str = 1.0
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    p.inputs["Base Color"].default_value = base
    p.inputs["Roughness"].default_value = rough
    p.inputs["Metallic"].default_value = metal
    p.inputs["Transmission Weight"].default_value = trans
    if emit is not None:
        p.inputs["Emission Color"].default_value = emit
        p.inputs["Emission Strength"].default_value = emit_str
    nt.links.new(p.outputs[0], out.inputs["Surface"])
    material.name = material.name + "_web"


def _to_mesh(obj):
    dg = bpy.context.evaluated_depsgraph_get()
    mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(dg))
    conv = bpy.data.objects.new(obj.name, mesh)
    for c in obj.users_collection:
        c.objects.link(conv)
    conv.parent = obj.parent
    conv.matrix_world = obj.matrix_world.copy()
    if "smartpot" in obj:
        conv["smartpot"] = obj["smartpot"]
    for child in list(obj.children):
        world = child.matrix_world.copy()
        child.parent = conv
        child.matrix_world = world
    name = obj.name
    bpy.data.objects.remove(obj)
    conv.name = name
    return conv


def prepare(build):
    """Curvas y textos a malla, materiales PBR, plantas sin subdivisión y LCD sin padre."""
    for o in list(bpy.data.objects):
        if o.type in {"CURVE", "FONT"} and not o.hide_viewport:
            _to_mesh(o)
    for coll in build.plants.values():
        for o in coll.all_objects:
            for mod in list(o.modifiers):
                if mod.type == "SUBSURF":
                    o.modifiers.remove(mod)
            if o.parent is not None:
                world = o.matrix_world.copy()
                o.parent = None
                o.matrix_world = world
    for m in list(bpy.data.materials):
        simplify(m)
    _ = mat


def export(collections, path):
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    chosen = set()
    for coll in collections:
        for o in coll.all_objects:
            chosen.add(o)
            for c in o.children_recursive:
                chosen.add(c)
    for o in chosen:
        if o.name in bpy.context.view_layer.objects:
            o.hide_set(False)
            o.select_set(True)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=path,
        export_format="GLB",
        use_selection=True,
        export_apply=True,
        export_extras=True,
        export_yup=True,
        export_cameras=False,
        export_lights=False,
        export_animations=False,
        export_draco_mesh_compression_enable=True,
        export_draco_mesh_compression_level=6,
        export_draco_position_quantization=14,
        export_draco_normal_quantization=10,
    )
    print("GLB", path, round(os.path.getsize(path) / 1e6, 2), "MB")
    return path
