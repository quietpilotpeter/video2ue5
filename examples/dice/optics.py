"""Procedural coating, resin scattering and a packed light cache for the paper."""

import bpy
import numpy as np


def node(tree, cls, x, y, desc=None):
    a = tree.nodes.new("ShaderNode" + cls)
    a.location = x, y
    if desc:
        a.label = desc
    return a


def paper():
    t = bpy.data.materials["Paper"].node_tree
    bs = t.nodes["Principled BSDF"]
    link = t.links.new
    uv = node(t, "TexCoord", -1160, 0)
    grain = node(t, "TexNoise", -936, -94, "Fine paper fibres")
    grain.inputs["Scale"].default_value = 8500
    grain.inputs["Detail"].default_value = 2.2
    grain.inputs["Roughness"].default_value = 0.67
    link(uv.outputs["Object"], grain.inputs[0])
    bump = node(t, "Bump", -355, -30, "Fibre relief")
    bump.inputs["Distance"].default_value = 0.000029
    bump.inputs["Strength"].default_value = 0.76
    link(grain.outputs["Fac"], bump.inputs["Height"])
    link(bump.outputs[0], bs.inputs["Normal"])
    ramp = node(t, "ValToRGB", -620, 265, "Warm, uncoated paper")
    a, b = ramp.color_ramp.elements
    a.position = 0.155
    a.color = (0.365, 0.34, 0.34, 1)
    b.position = 0.846
    b.color = (1.025, 1.016, 1.046, 1)
    link(grain.outputs["Fac"], ramp.inputs[0])
    depth = node(t, "SeparateXYZ", -925, 575, "Across paper")
    link(uv.outputs["Object"], depth.inputs[0])
    table = node(t, "MapRange", -694, 612, "Subtle fill falloff")
    link(depth.outputs["Y"], table.inputs[0])
    table.inputs[1].default_value = -0.065
    table.inputs[2].default_value = 0.064
    table.inputs[3].default_value = 0.892
    table.inputs[4].default_value = 0.98
    tint = node(t, "MixRGB", -342, 549, "Paper response")
    tint.blend_type = "MULTIPLY"
    tint.inputs[0].default_value = 1.0
    link(ramp.outputs[0], tint.inputs[1])
    link(table.outputs[0], tint.inputs[2])
    link(tint.outputs[0], bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = 0.89
    bs.inputs["Specular IOR Level"].default_value = 0.18


def focus_map(path):
    # This is an irradiance cache in millimetres on the receiver, calculated from the geometry.
    b = np.load(path, allow_pickle=False)
    if b.shape != (1372, 1372, 3) or not np.isfinite(b).all():
        raise ValueError("Invalid paper irradiance grid")
    sz = len(b)
    img = bpy.data.images.new(
        "Key | Refracted irradiance - 112 mm square", width=sz, height=sz, alpha=False, float_buffer=True
    )
    img.colorspace_settings.name = "Non-Color"
    arr = np.ones((sz, sz, 4), np.float32)
    arr[:, :, :3] = b
    img.pixels.foreach_set(arr.ravel())
    img.update()
    img.pack()
    mat = bpy.data.materials["Paper"]
    t = mat.node_tree
    bs = t.nodes["Principled BSDF"]
    link = t.links.new
    uv = node(t, "TexCoord", -1160, -685, "Paper space")
    coord = node(t, "VectorMath", -936, -688, "Width 112 mm")
    coord.operation = "MULTIPLY_ADD"
    coord.inputs[1].default_value = (1 / 0.112, 1 / 0.112, 1)
    coord.inputs[2].default_value = (0.5, 0.5, 0)
    link(uv.outputs["Object"], coord.inputs[0])
    tx = node(t, "TexImage", -681, -691, "Mesh-traced irradiance")
    tx.image = img
    tx.extension = "CLIP"
    tx.interpolation = "Linear"
    link(coord.outputs[0], tx.inputs[0])
    mult = node(t, "VectorMath", -348, -682, "Caustics | set to zero for relighting")
    mult.name = "Key energy correction"
    mult.operation = "MULTIPLY"
    mult.inputs[1].default_value = (0.146, 0.151, 0.133)
    link(tx.outputs["Color"], mult.inputs[0])
    link(mult.outputs[0], bs.inputs["Emission Color"])
    bs.inputs["Emission Strength"].default_value = 1.0
    mat.cycles.emission_sampling = "NONE"
    mat["Recompute"] = (
        "Set Emission Strength to zero if you move the key or dice. Rebuild the light cache for a new setup."
    )


def finish_dice():
    # Each dark fleck lives in cup material coordinates and rotates with its own die.
    for label in ("Ivory light", "Ivory enamel"):
        t = bpy.data.materials[label].node_tree
        link = t.links.new
        bs = t.nodes["Principled BSDF"]
        knot = next(x for x in t.nodes if x.type == "VALTORGB")
        grain = next(x for x in t.nodes if x.type == "TEX_NOISE")
        grain.inputs["Scale"].default_value = 147.0
        bs.inputs["Specular IOR Level"].default_value = 0.42
        bs.inputs["Roughness"].default_value = 0.305
        knot.color_ramp.elements[0].position = 0.185
        knot.color_ramp.elements[1].position = 0.255
        knot.color_ramp.elements[2].position = 0.945
        t.nodes["Bump"].inputs["Strength"].default_value = 0.205
        dust = node(t, "TexVoronoi", -1280, 825, "Pinholes in enamel")
        dust.inputs["Scale"].default_value = 59
        dust.inputs["Randomness"].default_value = 1.0
        dramp = node(t, "ValToRGB", -1040, 825, "Dust size")
        dramp.color_ramp.elements[0].position = 0.077
        dramp.color_ramp.elements[0].color = (0.045, 0.024, 0.01, 1)
        dramp.color_ramp.elements[1].position = 0.164
        link(dust.outputs[0], dramp.inputs[0])
        pigment = node(t, "MixRGB", -280, 930, "Pigment with surface wear")
        pigment.blend_type = "MULTIPLY"
        pigment.inputs[0].default_value = 1.0
        link(knot.outputs[0], pigment.inputs[1])
        link(dramp.outputs[0], pigment.inputs[2])
        # A few thin, irregular scratches on the recessed enamel.
        scratch = node(t, "TexVoronoi", -1580, 1285, "Fine abrasions")
        scratch.feature = "DISTANCE_TO_EDGE"
        scratch.inputs["Scale"].default_value = 12.0
        narrow = node(t, "MapRange", -1290, 1310, "Hairline")
        link(scratch.outputs[0], narrow.inputs[0])
        narrow.inputs[1].default_value = 0.001
        narrow.inputs[2].default_value = 0.019
        narrow.inputs[3].default_value = 0.82
        narrow.inputs[4].default_value = 0.0
        g = node(t, "TexNoise", -1580, 1650, "Intermittent marks")
        g.inputs["Scale"].default_value = 16.0
        g.inputs["Detail"].default_value = 2.0
        scuff = node(t, "MapRange", -1290, 1670, "Sparse mask")
        link(g.outputs["Fac"], scuff.inputs[0])
        scuff.inputs[1].default_value = 0.63
        scuff.inputs[2].default_value = 0.735
        blend = node(t, "Math", -1000, 1380)
        blend.operation = "MULTIPLY"
        link(scuff.outputs[0], blend.inputs[0])
        link(narrow.outputs[0], blend.inputs[1])
        worn = node(t, "MixRGB", 8, 1036, "Abraded paint")
        link(blend.outputs[0], worn.inputs[0])
        link(pigment.outputs[0], worn.inputs[1])
        worn.inputs[2].default_value = (0.023, 0.015, 0.008, 1.0)
        link(worn.outputs[0], bs.inputs["Base Color"])
    bpy.data.materials["Green"].diffuse_color = (0.01, 0.82, 0.02, 1.0)
    # Approximate the reverse side of the paint as seen through each dye.
    for label, factor in [
        ("Green", 0.475),
        ("Lemon", 0.676),
        ("Violet", 0.122),
        ("Plum", 0.10),
        ("Blue", 0.159),
        ("Red", 0.583),
    ]:
        obj = bpy.data.objects[label]
        m = obj.data.materials[1].copy()
        m.name = label + " | Pip paint"
        obj.data.materials[1] = m
        next(x for x in m.node_tree.nodes if x.type == "EMISSION").inputs[1].default_value = factor
        ramp = next(x for x in m.node_tree.nodes if x.type == "VALTORGB")
        if label == "Blue":
            ramp.color_ramp.elements[1].color = (0.407, 0.366, 0.326, 1.0)
        if label == "Green":
            ramp.color_ramp.elements[1].color = (0.398, 0.411, 0.374, 1.0)
        if label == "Plum":
            ramp.color_ramp.elements[1].color = (0.423, 0.351, 0.332, 1.0)


def scatter():
    for label, thickness, tint in [
        ("Lemon", 0.128, (1.0, 0.761, 0.071, 1.0)),
        ("Violet", 0.028, (0.54, 0.025, 0.72, 1.0)),
        ("Green", 0.024, (0.002, 0.5, 0.001, 1.0)),
        ("Plum", 0.033, (0.53, 0.002, 0.058, 1.0)),
        ("Blue", 0.030, (0.002, 0.083, 0.72, 1.0)),
    ]:
        m = bpy.data.materials[label]
        t = m.node_tree
        link = t.links.new
        bs = t.nodes["Principled BSDF"]
        output = next(x for x in t.nodes if x.type == "MIX_SHADER")
        bs.location = (-50, 0)
        output.location = (740, 100)
        t.nodes["Material Output"].location = (990, 100)
        scatter = node(t, "BsdfTranslucent", 282, -300, "Pigment scattering")
        scatter.inputs[0].default_value = tint
        mix = node(t, "MixShader", 525, 6, "Subtle colour through dyed resin")
        mix.inputs[0].default_value = thickness
        link(bs.outputs[0], mix.inputs[1])
        link(scatter.outputs[0], mix.inputs[2])
        link(mix.outputs[0], output.inputs[1])
        if label in ("Lemon", "Plum", "Blue"):
            add = node(t, "AddShader", 710, -244, "Diffuse through-colour")
            output.location = (900, 100)
            t.nodes["Material Output"].location = (1129, 150)
            total = {"Lemon": 0.078, "Plum": 0.024, "Blue": 0.014}[label]
            spill = node(t, "BsdfTranslucent", 282, -530, "Indirect light in resin")
            spill.inputs[0].default_value = (*(v * total for v in tint[:3]), 1.0)
            link(mix.outputs[0], add.inputs[0])
            link(spill.outputs[0], add.inputs[1])
            link(add.outputs[0], output.inputs[1])
        bump = t.nodes["Bump"]
        bump.inputs["Strength"].default_value = 0.22
