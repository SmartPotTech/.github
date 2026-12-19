"""Physically based materials for the realistic renders and a flat one for drawings."""

import bpy

_CACHE = {}


def srgb(hex_color):
    """Convierte #RRGGBB (sRGB) a RGBA lineal, que es lo que esperan los nodos."""
    hex_color = hex_color.lstrip("#")
    out = []
    for i in (0, 2, 4):
        c = int(hex_color[i : i + 2], 16) / 255
        out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return (*out, 1.0)


def sock(node, name, output=False):
    """Primer socket habilitado con ese nombre (ShaderNodeMix repite nombres por tipo de dato)."""
    pool = node.outputs if output else node.inputs
    for s in pool:
        if s.name == name and s.enabled:
            return s
    raise KeyError(name)


def _new(name):
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (600, 0)
    return mat, nt, out


def _bsdf(nt, color, rough, metallic=0.0, coat=0.0, spec=0.5, sss=0.0, transmission=0.0, ior=1.45, sheen=0.0):
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    b.inputs["Base Color"].default_value = color
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metallic
    b.inputs["Coat Weight"].default_value = coat
    b.inputs["Specular IOR Level"].default_value = spec
    b.inputs["IOR"].default_value = ior
    b.inputs["Transmission Weight"].default_value = transmission
    b.inputs["Sheen Weight"].default_value = sheen
    if sss:
        b.inputs["Subsurface Weight"].default_value = sss
        b.inputs["Subsurface Radius"].default_value = (0.8, 0.3, 0.15)
        b.inputs["Subsurface Scale"].default_value = 0.004
    return b


def _bump(nt, bsdf, scale=60.0, strength=0.08, detail=6.0, distance=0.0005, kind="noise"):
    coord = nt.nodes.new("ShaderNodeTexCoord")
    if kind == "voronoi":
        tex = nt.nodes.new("ShaderNodeTexVoronoi")
        tex.inputs["Scale"].default_value = scale
        height = tex.outputs["Distance"]
    else:
        tex = nt.nodes.new("ShaderNodeTexNoise")
        tex.inputs["Scale"].default_value = scale
        tex.inputs["Detail"].default_value = detail
        height = tex.outputs["Fac"]
    nt.links.new(coord.outputs["Object"], tex.inputs["Vector"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = strength
    bump.inputs["Distance"].default_value = distance
    nt.links.new(height, bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return tex


def simple(
    name,
    hex_color,
    rough=0.5,
    metallic=0.0,
    coat=0.0,
    spec=0.5,
    bump=None,
    sss=0.0,
    transmission=0.0,
    ior=1.45,
    sheen=0.0,
    alpha=1.0,
):
    if name in _CACHE:
        return _CACHE[name]
    mat, nt, out = _new(name)
    b = _bsdf(nt, srgb(hex_color), rough, metallic, coat, spec, sss, transmission, ior, sheen)
    if alpha < 1.0:
        b.inputs["Alpha"].default_value = alpha
    if bump:
        _bump(nt, b, **bump)
    nt.links.new(b.outputs["BSDF"], out.inputs["Surface"])
    _CACHE[name] = mat
    return mat


def emission(name, hex_color, strength):
    if name in _CACHE:
        return _CACHE[name]
    mat, nt, out = _new(name)
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs["Color"].default_value = srgb(hex_color)
    e.inputs["Strength"].default_value = strength
    nt.links.new(e.outputs["Emission"], out.inputs["Surface"])
    _CACHE[name] = mat
    return mat


def speckled(name, base_hex, speck_hex, rough=0.85, scale=180.0, threshold=0.62, bump_strength=0.6):
    """Sustratos: coco con perlita, arcilla expandida, poliestireno."""
    if name in _CACHE:
        return _CACHE[name]
    mat, nt, out = _new(name)
    b = _bsdf(nt, srgb(base_hex), rough)
    coord = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = scale / 6
    noise.inputs["Detail"].default_value = 8
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = scale
    nt.links.new(coord.outputs["Object"], noise.inputs["Vector"])
    nt.links.new(coord.outputs["Object"], vor.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = threshold
    ramp.color_ramp.elements[0].color = srgb(base_hex)
    ramp.color_ramp.elements[1].position = min(threshold + 0.08, 0.99)
    ramp.color_ramp.elements[1].color = srgb(speck_hex)
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = bump_strength
    bump.inputs["Distance"].default_value = 0.002
    nt.links.new(vor.outputs["Distance"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])
    nt.links.new(b.outputs["BSDF"], out.inputs["Surface"])
    _CACHE[name] = mat
    return mat


def leaf(
    name,
    young_hex,
    old_hex,
    rough=0.45,
    translucency=0.3,
    vein_hex=None,
    bump_strength=0.15,
    sheen=0.0,
    coat=0.0,
    vein_density=9.0,
):
    """Hoja: color por edad (atributo «age»), variación por hoja («leafrand»), nervaduras por UV y
    translucidez para que la luz atraviese el limbo."""
    if name in _CACHE:
        return _CACHE[name]
    mat, nt, out = _new(name)
    age = nt.nodes.new("ShaderNodeAttribute")
    age.attribute_name = "age"
    rnd = nt.nodes.new("ShaderNodeAttribute")
    rnd.attribute_name = "leafrand"
    mix_in = nt.nodes.new("ShaderNodeMath")
    mix_in.operation = "MULTIPLY_ADD"
    mix_in.inputs[1].default_value = 0.25
    nt.links.new(rnd.outputs["Fac"], mix_in.inputs[0])
    nt.links.new(age.outputs["Fac"], mix_in.inputs[2])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = srgb(young_hex)
    ramp.color_ramp.elements[1].color = srgb(old_hex)
    nt.links.new(mix_in.outputs["Value"], ramp.inputs["Fac"])

    # Nervadura central: |u - 0.5| pequeño. Laterales: franjas oblicuas fract(v*k - |u-0.5|*k2).
    uv = nt.nodes.new("ShaderNodeUVMap")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(uv.outputs["UV"], sep.inputs["Vector"])
    du = nt.nodes.new("ShaderNodeMath")
    du.operation = "SUBTRACT"
    du.inputs[1].default_value = 0.5
    nt.links.new(sep.outputs["X"], du.inputs[0])
    adu = nt.nodes.new("ShaderNodeMath")
    adu.operation = "ABSOLUTE"
    nt.links.new(du.outputs["Value"], adu.inputs[0])
    midmask = nt.nodes.new("ShaderNodeMapRange")
    midmask.inputs["From Min"].default_value = 0.0
    midmask.inputs["From Max"].default_value = 0.03
    midmask.inputs["To Min"].default_value = 1.0
    midmask.inputs["To Max"].default_value = 0.0
    nt.links.new(adu.outputs["Value"], midmask.inputs["Value"])
    slant = nt.nodes.new("ShaderNodeMath")
    slant.operation = "MULTIPLY_ADD"
    slant.inputs[1].default_value = -1.6
    nt.links.new(adu.outputs["Value"], slant.inputs[0])
    nt.links.new(sep.outputs["Y"], slant.inputs[2])
    freq = nt.nodes.new("ShaderNodeMath")
    freq.operation = "MULTIPLY"
    freq.inputs[1].default_value = vein_density
    nt.links.new(slant.outputs["Value"], freq.inputs[0])
    frac = nt.nodes.new("ShaderNodeMath")
    frac.operation = "FRACT"
    nt.links.new(freq.outputs["Value"], frac.inputs[0])
    lateral = nt.nodes.new("ShaderNodeMapRange")
    lateral.inputs["From Min"].default_value = 0.0
    lateral.inputs["From Max"].default_value = 0.09
    lateral.inputs["To Min"].default_value = 0.6
    lateral.inputs["To Max"].default_value = 0.0
    nt.links.new(frac.outputs["Value"], lateral.inputs["Value"])
    veins = nt.nodes.new("ShaderNodeMath")
    veins.operation = "MAXIMUM"
    nt.links.new(midmask.outputs["Result"], veins.inputs[0])
    nt.links.new(lateral.outputs["Result"], veins.inputs[1])
    vein_col = nt.nodes.new("ShaderNodeMix")
    vein_col.data_type = "RGBA"
    sock(vein_col, "B").default_value = srgb(vein_hex or young_hex)
    vein_fac = nt.nodes.new("ShaderNodeMath")
    vein_fac.operation = "MULTIPLY"
    vein_fac.inputs[1].default_value = 0.55
    nt.links.new(veins.outputs["Value"], vein_fac.inputs[0])
    nt.links.new(vein_fac.outputs["Value"], sock(vein_col, "Factor"))
    nt.links.new(ramp.outputs["Color"], sock(vein_col, "A"))

    b = _bsdf(nt, (0.1, 0.3, 0.05, 1), rough, coat=coat, spec=0.5, sheen=sheen)
    nt.links.new(sock(vein_col, "Result", output=True), b.inputs["Base Color"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = bump_strength
    bump.inputs["Distance"].default_value = 0.0008
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 140
    noise.inputs["Detail"].default_value = 4
    height = nt.nodes.new("ShaderNodeMath")
    height.operation = "MULTIPLY_ADD"
    height.inputs[1].default_value = -0.8
    nt.links.new(veins.outputs["Value"], height.inputs[0])
    nt.links.new(noise.outputs["Fac"], height.inputs[2])
    nt.links.new(height.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])

    trans = nt.nodes.new("ShaderNodeBsdfTranslucent")
    tint = nt.nodes.new("ShaderNodeHueSaturation")
    tint.inputs["Hue"].default_value = 0.47
    tint.inputs["Saturation"].default_value = 1.25
    tint.inputs["Value"].default_value = 1.35
    nt.links.new(sock(vein_col, "Result", output=True), tint.inputs["Color"])
    nt.links.new(tint.outputs["Color"], trans.inputs["Color"])
    nt.links.new(bump.outputs["Normal"], trans.inputs["Normal"])
    mix = nt.nodes.new("ShaderNodeMixShader")
    mix.inputs["Fac"].default_value = translucency
    nt.links.new(b.outputs["BSDF"], mix.inputs[1])
    nt.links.new(trans.outputs["BSDF"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    _CACHE[name] = mat
    return mat


def strawberry():
    """Fresa: rojo con aquenios amarillos en relieve (Voronoi)."""
    name = "fruit_strawberry"
    if name in _CACHE:
        return _CACHE[name]
    mat, nt, out = _new(name)
    b = _bsdf(nt, srgb("#B3121B"), 0.28, coat=0.35, sss=0.25)
    coord = nt.nodes.new("ShaderNodeTexCoord")
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 260
    nt.links.new(coord.outputs["Object"], vor.inputs["Vector"])
    seeds = nt.nodes.new("ShaderNodeMapRange")
    seeds.inputs["From Min"].default_value = 0.08
    seeds.inputs["From Max"].default_value = 0.2
    seeds.inputs["To Min"].default_value = 1.0
    seeds.inputs["To Max"].default_value = 0.0
    nt.links.new(vor.outputs["Distance"], seeds.inputs["Value"])
    col = nt.nodes.new("ShaderNodeMix")
    col.data_type = "RGBA"
    sock(col, "A").default_value = srgb("#B3121B")
    sock(col, "B").default_value = srgb("#E8C15A")
    nt.links.new(seeds.outputs["Result"], sock(col, "Factor"))
    nt.links.new(sock(col, "Result", output=True), b.inputs["Base Color"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.6
    bump.inputs["Distance"].default_value = 0.0006
    inv = nt.nodes.new("ShaderNodeMath")
    inv.operation = "MULTIPLY"
    inv.inputs[1].default_value = -1.0
    nt.links.new(vor.outputs["Distance"], inv.inputs[0])
    nt.links.new(inv.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])
    nt.links.new(b.outputs["BSDF"], out.inputs["Surface"])
    _CACHE[name] = mat
    return mat


def led_dots(name, pitch_mm=12.0, dot_mm=3.4):
    """PCB blanca de un panel LED con diodos emisivos en rejilla (quantum board)."""
    if name in _CACHE:
        return _CACHE[name]
    mat, nt, out = _new(name)
    coord = nt.nodes.new("ShaderNodeTexCoord")
    scale = nt.nodes.new("ShaderNodeVectorMath")
    scale.operation = "SCALE"
    scale.inputs["Scale"].default_value = 1000.0 / pitch_mm
    nt.links.new(coord.outputs["Object"], scale.inputs[0])
    frac = nt.nodes.new("ShaderNodeVectorMath")
    frac.operation = "FRACTION"
    nt.links.new(scale.outputs["Vector"], frac.inputs[0])
    sub = nt.nodes.new("ShaderNodeVectorMath")
    sub.operation = "SUBTRACT"
    sub.inputs[1].default_value = (0.5, 0.5, 0.5)
    nt.links.new(frac.outputs["Vector"], sub.inputs[0])
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(sub.outputs["Vector"], sep.inputs["Vector"])
    hyp = nt.nodes.new("ShaderNodeMath")
    hyp.operation = "MAXIMUM"
    ax = nt.nodes.new("ShaderNodeMath")
    ax.operation = "ABSOLUTE"
    ay = nt.nodes.new("ShaderNodeMath")
    ay.operation = "ABSOLUTE"
    nt.links.new(sep.outputs["X"], ax.inputs[0])
    nt.links.new(sep.outputs["Y"], ay.inputs[0])
    nt.links.new(ax.outputs["Value"], hyp.inputs[0])
    nt.links.new(ay.outputs["Value"], hyp.inputs[1])
    mask = nt.nodes.new("ShaderNodeMath")
    mask.operation = "LESS_THAN"
    mask.inputs[1].default_value = dot_mm / pitch_mm / 2
    nt.links.new(hyp.outputs["Value"], mask.inputs[0])
    pcb = _bsdf(nt, srgb("#EDEDE8"), 0.4)
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = srgb("#FFE7CF")
    em.inputs["Strength"].default_value = 60.0
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(mask.outputs["Value"], mix.inputs["Fac"])
    nt.links.new(pcb.outputs["BSDF"], mix.inputs[1])
    nt.links.new(em.outputs["Emission"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    _CACHE[name] = mat
    return mat


def library():
    """Materiales de la escena con colores de la paleta SmartPot donde aplica."""
    return {
        "pvc": simple("pvc_white", "#EEEEEA", 0.32, coat=0.15),
        "pvc_grey": simple("pvc_grey", "#8E9493", 0.4),
        "hdpe": simple("hdpe_black", "#121413", 0.62, bump={"scale": 400, "strength": 0.05}),
        "hdpe_lid": simple("hdpe_lid", "#191C1B", 0.55, bump={"scale": 300, "strength": 0.04}),
        "alu": simple("alu_black", "#1B1D1F", 0.32, metallic=1.0),
        "alu_raw": simple("alu_raw", "#C9CDD0", 0.42, metallic=1.0),
        "steel": simple("steel_galv", "#A9ADB0", 0.38, metallic=1.0, bump={"scale": 900, "strength": 0.08}),
        "rubber": simple("rubber_black", "#0F1010", 0.7),
        "hose": simple("pe_hose", "#101211", 0.3, coat=0.4),
        "silicone": simple("silicone_clear", "#E9EFEA", 0.15, transmission=0.75, ior=1.41),
        "netcup": simple("netcup_black", "#141615", 0.45),
        "clay": speckled("clay_pebbles", "#8A4A2A", "#5E2E19", rough=0.9, scale=90, threshold=0.55, bump_strength=0.9),
        "coco": speckled(
            "coco_perlite", "#3A2317", "#E9E6DF", rough=0.95, scale=220, threshold=0.66, bump_strength=0.8
        ),
        "terracotta": simple("terracotta_pp", "#D9734E", 0.55, bump={"scale": 500, "strength": 0.03}),
        "foam": speckled("foam_white", "#F1F1EC", "#E2E3DC", rough=0.92, scale=320, threshold=0.5, bump_strength=0.3),
        "phenolic": simple("phenolic_ply", "#3C2A22", 0.45, coat=0.2, bump={"scale": 60, "strength": 0.03}),
        "water": simple("water", "#BFD6CF", 0.02, transmission=1.0, ior=1.333),
        "led": emission("led_strip", "#FFF1E2", 22.0),
        "led_dots": led_dots("led_board"),
        "abs": simple("abs_grey", "#D9DDDA", 0.42),
        "brand": simple("brand_leaf700", "#067A52", 0.38, coat=0.3),
        "brand_dark": simple("brand_leaf900", "#0B3D2B", 0.4),
        "lcd": emission("lcd_backlight", "#1E5FD0", 2.2),
        "lcd_text": emission("lcd_text", "#F2F6FF", 4.0),
        "status_green": emission("status_green", "#00B074", 8.0),
        "status_amber": emission("status_amber", "#F2B632", 6.0),
        "pcb_green": simple("pcb_green", "#1F5E3A", 0.35, coat=0.3),
        "pcb_blue": simple("pcb_blue", "#1D4C9C", 0.35, coat=0.3),
        "pcb_black": simple("pcb_black", "#16181A", 0.35, coat=0.3),
        "chip": simple("chip_black", "#151617", 0.3),
        "gold": simple("pin_gold", "#D8B25C", 0.25, metallic=1.0),
        "fan": simple("fan_black", "#1A1B1C", 0.5),
        "white_plastic": simple("white_plastic", "#F2F2EE", 0.35, coat=0.2),
        "bottle": simple("bottle_hdpe", "#F4F3EE", 0.4, sss=0.35, transmission=0.15),
        "cap_red": simple("cap_red", "#C8372D", 0.4),
        "cap_blue": simple("cap_blue", "#2D9CDB", 0.4),
        "label": simple("label_paper", "#FAFAF7", 0.6),
        "glass": simple("probe_glass", "#E8F0EE", 0.05, transmission=0.95, ior=1.5),
        "epoxy": simple("probe_epoxy", "#202325", 0.35),
        "air_stone": simple("air_stone", "#7C8A93", 0.95, bump={"scale": 600, "strength": 0.5}),
        "ink": simple("ink_black", "#141414", 0.5),
        "white_ink": simple("ink_white", "#F5F5F0", 0.5),
        "floor": simple("studio_floor", "#BEB9B1", 0.42, bump={"scale": 6, "strength": 0.02}),
        "wall": simple("studio_wall", "#D6D2CB", 0.8),
        "floor_dark": simple("studio_floor_dark", "#0E1311", 0.48),
        "wall_dark": simple("studio_wall_dark", "#090C0B", 0.9),
        "flow_water": emission("flow_water", "#46C2FF", 10.0),
        "flow_air": emission("flow_air", "#E9FBFF", 7.0),
        "pulse": emission("data_pulse", "#14F0A0", 14.0),
        "water_core": simple("water_core", "#2D9CDB", 0.1),
        "shadow_catcher": simple("shadow_catcher", "#FFFFFF", 0.6),
    }


def plant_library():
    return {
        "lettuce": leaf(
            "leaf_lettuce",
            "#C9E27A",
            "#5F9E2E",
            rough=0.42,
            translucency=0.38,
            vein_hex="#EAF5C4",
            bump_strength=0.25,
            vein_density=7.0,
        ),
        "spinach": leaf(
            "leaf_spinach",
            "#3F7F24",
            "#1F4F16",
            rough=0.32,
            translucency=0.22,
            vein_hex="#7FB25A",
            bump_strength=0.2,
            coat=0.15,
            vein_density=8.0,
        ),
        "basil": leaf(
            "leaf_basil",
            "#7FC24A",
            "#3E8A24",
            rough=0.28,
            translucency=0.3,
            vein_hex="#A9DB7C",
            bump_strength=0.22,
            coat=0.2,
            vein_density=10.0,
        ),
        "strawberry_leaf": leaf(
            "leaf_strawberry",
            "#5E9A35",
            "#2F5F1E",
            rough=0.5,
            translucency=0.22,
            vein_hex="#86B861",
            bump_strength=0.35,
            sheen=0.3,
            vein_density=12.0,
        ),
        "tomato_leaf": leaf(
            "leaf_tomato",
            "#5D9A36",
            "#33652A",
            rough=0.55,
            translucency=0.25,
            vein_hex="#8DBF66",
            bump_strength=0.3,
            sheen=0.4,
            vein_density=10.0,
        ),
        "pepper_leaf": leaf(
            "leaf_pepper",
            "#4F8F2E",
            "#24561B",
            rough=0.25,
            translucency=0.22,
            vein_hex="#7DB35B",
            bump_strength=0.15,
            coat=0.25,
            vein_density=9.0,
        ),
        "stem": simple("stem_green", "#5E8C3A", 0.55, sss=0.2, sheen=0.3),
        "stem_pale": simple("stem_pale", "#C8D9A0", 0.5, sss=0.3),
        "tomato_red": simple("fruit_tomato_red", "#C7261A", 0.18, coat=0.6, sss=0.25),
        "tomato_orange": simple("fruit_tomato_orange", "#E0701E", 0.2, coat=0.6, sss=0.25),
        "tomato_green": simple("fruit_tomato_green", "#7DAE3C", 0.2, coat=0.6, sss=0.2),
        "pepper_red": simple("fruit_pepper_red", "#B5140E", 0.12, coat=0.8, sss=0.15),
        "pepper_green": simple("fruit_pepper_green", "#2E6E18", 0.12, coat=0.8, sss=0.1),
        "pepper_yellow": simple("fruit_pepper_yellow", "#E6B416", 0.12, coat=0.8, sss=0.15),
        "strawberry": strawberry(),
        "strawberry_unripe": simple("fruit_strawberry_unripe", "#E9EBC4", 0.35, coat=0.3, sss=0.3),
        "calyx": simple("calyx_green", "#4C8A2C", 0.5, sss=0.2),
        "petal": simple("petal_white", "#FBFBF6", 0.45, sss=0.4),
        "petal_yellow": simple("petal_yellow", "#F4D21E", 0.45, sss=0.3),
        "flower_center": simple("flower_center", "#E2B81C", 0.6, bump={"scale": 900, "strength": 0.4}),
        "root": simple("root_white", "#EEE6CF", 0.5, sss=0.3),
    }


def flat_white():
    """Material de los planos: blanco plano, sin sombras."""
    return emission("plan_white", "#FFFFFF", 1.0)
