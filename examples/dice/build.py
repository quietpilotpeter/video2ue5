"""Create an editable Cycles macro study in a fresh directory. Run in Blender background mode."""

import argparse
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from shell import shell
import optics

# Approximate transmission colours for one face. All material inputs are authored.
RESIN = {
    "Violet": (0.711, 0.109, 0.917),
    "Green": (0.0001, 0.834, 0.00015),
    "Blue": (0.00008, 0.071, 0.732),
    "Lemon": (1.0, 0.942, 0.054),
    "Red": (1.0, 0.001, 0.009),
    "Plum": (0.715, 0.005, 0.639),
}
ROUGHNESS = {"Plum": 0.078, "Lemon": 0.093, "Blue": 0.075, "Violet": 0.087, "Green": 0.10, "Red": 0.076}
KEY_DIRECTION = (6.87, 6.79, 7.59)


def material(name, color, roughness):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1.0)
    mat.use_nodes = True
    bs = mat.node_tree.nodes.get("Principled BSDF")
    bs.inputs["Base Color"].default_value = (*color, 1.0)
    bs.inputs["Roughness"].default_value = roughness
    if name != "Paper":
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        grain = nodes.new("ShaderNodeTexNoise")
        grain.location = (-720, -140)
        grain.inputs["Scale"].default_value = 115 if name.startswith("Ivory") else 78
        grain.inputs["Detail"].default_value = 3.0
        bump = nodes.new("ShaderNodeBump")
        bump.location = (-400, -140)
        bump.inputs["Distance"].default_value = 0.000009
        bump.inputs["Strength"].default_value = 0.57 if name.startswith("Ivory") else 0.09
        links.new(grain.outputs["Fac"], bump.inputs["Height"])
        links.new(bump.outputs["Normal"], bs.inputs["Normal"])
    if name.startswith("Ivory"):
        speck = nodes.new("ShaderNodeValToRGB")
        speck.location = (-430, 440)
        low, mid = speck.color_ramp.elements
        low.position = 0.206
        low.color = (0.028, 0.019, 0.011, 1.0)
        mid.position = 0.289
        mid.color = (*color, 1.0)
        high = speck.color_ramp.elements.new(0.77)
        high.color = (0.82, 0.79, 0.73, 1.0)
        links.new(grain.outputs["Fac"], speck.inputs[0])
        links.new(speck.outputs[0], bs.inputs["Base Color"])
        geo = nodes.new("ShaderNodeNewGeometry")
        geo.location = (50, 570)
        back = nodes.new("ShaderNodeEmission")
        back.location = (30, -580)
        back.inputs[0].default_value = (0.665, 0.625, 0.58, 1.0)
        back.inputs[1].default_value = 0.56 if name.endswith("light") else 0.19
        mix = nodes.new("ShaderNodeMixShader")
        mix.location = (400, 100)
        nodes["Material Output"].location = (640, 120)
        links.new(geo.outputs["Backfacing"], mix.inputs[0])
        links.new(bs.outputs[0], mix.inputs[1])
        links.new(back.outputs[0], mix.inputs[2])
        links.new(mix.outputs[0], nodes["Material Output"].inputs["Surface"])
    return mat, bs


def resin(name, rgb):
    # A shadow-only transmission approximation lets coloured light reach the paper.
    mat, bs = material(name, rgb, ROUGHNESS[name])
    tree = mat.node_tree
    bs.inputs["Transmission Weight"].default_value = 1.0
    bs.inputs["IOR"].default_value = 1.48
    bs.inputs["Specular IOR Level"].default_value = 0.22
    bs.inputs["Coat Weight"].default_value = 0.012
    bs.inputs["Coat Roughness"].default_value = 0.067
    clear = tree.nodes.new("ShaderNodeBsdfTransparent")
    clear.inputs[0].default_value = (*[0.063 * c**0.28 for c in rgb], 1.0)
    clear.location = (20, -500)
    path = tree.nodes.new("ShaderNodeLightPath")
    path.location = (50, 430)
    mix = tree.nodes.new("ShaderNodeMixShader")
    mix.location = (380, 120)
    tree.nodes["Material Output"].location = (630, 110)
    tree.links.new(path.outputs["Is Shadow Ray"], mix.inputs[0])
    tree.links.new(bs.outputs[0], mix.inputs[1])
    tree.links.new(clear.outputs[0], mix.inputs[2])
    tree.links.new(mix.outputs[0], tree.nodes["Material Output"].inputs["Surface"])
    return mat


def aim(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


def studio(scene, edge):
    scene.world = bpy.data.worlds.new("Studio")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.92, 0.95, 1.0, 1)
    scene.world.node_tree.nodes["Background"].inputs[1].default_value = 0.066

    def softbox(name, pos, side, strength, color, target=(0, 1, 1)):
        data = bpy.data.lights.new(name, "AREA")
        data.shape = "DISK"
        data.size = edge * side
        data.energy = strength * edge**2
        if name == "Sweep":
            data.diffuse_factor = 0.0
            data.transmission_factor = 0.0
            data.shape = "RECTANGLE"
            data.size = edge * 17
            data.size_y = edge * 5.8
        data.color = color
        if name == "Rim":
            data.diffuse_factor = data.transmission_factor = 0.0
            data.shape = "RECTANGLE"
            data.size_y = edge * 0.32
        obj = bpy.data.objects.new(name, data)
        scene.collection.objects.link(obj)
        obj.location = Vector(pos) * edge
        aim(obj, Vector(target) * edge)

    key = bpy.data.lights.new("Key", "SUN")
    key.energy = 4.453
    key.angle = 0.118
    key.color = (1.0, 0.999, 0.998)
    obj = bpy.data.objects.new(key.name, key)
    scene.collection.objects.link(obj)
    obj.location = (Vector(KEY_DIRECTION) + Vector((0, 1, 0))) * edge
    aim(obj, (0, edge, 0))
    softbox("Overhead", (-3.1, 2.7, 8.0), 6.0, 52, (1.0, 0.95, 0.95))
    softbox("Sweep", (-2.0, 13.0, 3.6), 6.0, 131, (1.0, 1.0, 1.0))
    softbox("Fill", (2.0, -4.0, 3.0), 3.0, 4.65, (1.0, 0.95, 0.91))

    softbox("Rim", (4.8, 1.9, 2.8), 3.5, 10.6, (1.0, 0.984, 0.93), (0.5, 1.0, 0.85))


def build(scene, layout):
    edge = layout["edge_mm_assumed"] * 0.001
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.length_unit = "MILLIMETERS"
    bpy.ops.mesh.primitive_plane_add(size=12.0)
    floor = bpy.context.object
    floor.name = "Paper"
    floor.data.materials.append(material("Paper", (0.68, 0.665, 0.70), 0.85)[0])
    # Approximate the diffuse colour seen through the resin on the reverse of the paint.
    enamel = material("Ivory enamel", (0.433, 0.381, 0.343), 0.305)[0]
    pale = material("Ivory light", (0.548, 0.514, 0.494), 0.305)[0]
    for part in layout["parts"]:
        label = part["name"]
        verts, faces, paint = shell(label, layout["pitch"], edge, part["offsets"])
        mesh = bpy.data.meshes.new(label)
        mesh.from_pydata(verts, [], faces)
        if mesh.validate():
            raise ValueError("Invalid mesh " + label)
        mesh.materials.append(resin(label, RESIN[label]))
        mesh.materials.append(pale if label in ("Green", "Lemon") else enamel)
        mesh.polygons.foreach_set("material_index", paint)
        mesh.polygons.foreach_set("use_smooth", [True] * len(paint))
        mesh.update()
        obj = bpy.data.objects.new(label, mesh)
        scene.collection.objects.link(obj)
        obj.location = Vector((part["x"], part["y"], part["layer"] + 0.5 * part["height"])) * edge
        obj.scale = (part["width"], part["width"], part["height"])
        obj.color = (*RESIN[label], 1.0)
        obj.rotation_euler.z = part["yaw"]
        if label == "Violet":
            # Small inclusion visible through the front face. Its depth is an estimate.
            bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=0.022 * edge)
            air = bpy.context.object
            air.name = "Inclusion"
            air.parent = obj
            air.location = Vector((0.166, -0.435, 0.044)) * edge
            air.rotation_euler.y = 0.46
            air.scale = (0.86, 1.0, 1.25)
            air.data.flip_normals()
            air.data.polygons.foreach_set("use_smooth", [True] * len(air.data.polygons))
            bubble, glass = material("Air interface", (1.0, 1.0, 1.0), 0.025)
            glass.inputs["Transmission Weight"].default_value = 1.0
            glass.inputs["IOR"].default_value = 1.49
            air.data.materials.append(bubble)
    studio(scene, edge)
    s = layout["camera"]
    target = Vector((0.0, 0.0, edge * s["target"]))
    a = s["elevation"]
    lens = bpy.data.cameras.new("Match")
    lens.clip_start = 0.001
    lens.lens = lens.sensor_width * s["focal_px"] / layout["frame"][0]
    lens.dof.use_dof = True
    lens.dof.aperture_fstop = 19.3
    lens.dof.focus_distance = (s["distance"] + 0.53) * edge
    cam = bpy.data.objects.new("Match", lens)
    scene.collection.objects.link(cam)
    cam.location = target + Vector((0, -math.cos(a), math.sin(a))) * edge * s["distance"]
    aim(cam, target)
    cam.rotation_euler.rotate_axis("Z", s["roll"])
    scene.camera = cam
    other = bpy.data.objects.new("Low angle", lens.copy())
    scene.collection.objects.link(other)
    other.location = Vector((-10.0, -17.0, 3.1)) * edge
    other.data.dof.focus_distance = 20.4 * edge
    other.data.lens = 135
    aim(other, Vector((0.1, 0.9, 1.0)) * edge)
    bpy.context.view_layer.update()
    return other


def export_mesh(layout, path):
    import numpy as np

    edge = layout["edge_mm_assumed"] * 0.001
    data = {"sun": np.array(KEY_DIRECTION, dtype=np.float32)}
    for item in layout["parts"]:
        ob = bpy.data.objects[item["name"]]
        me = ob.data
        me.calc_loop_triangles()
        mat = ob.matrix_world
        data[ob.name + "_v"] = np.array([tuple(mat @ v.co / edge) for v in me.vertices], np.float32)
        normalmat = mat.to_3x3().inverted().transposed()
        data[ob.name + "_n"] = np.array(
            [tuple((normalmat @ v.normal).normalized()) for v in me.vertices], np.float32
        )
        data[ob.name + "_t"] = np.array([tuple(t.vertices) for t in me.loop_triangles], np.int32)
        data[ob.name + "_p"] = np.array([t.material_index for t in me.loop_triangles], np.int32)

    with path.open("xb") as stream:
        np.savez(stream, **data)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--layout", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--width", type=int, default=5413)
    ap.add_argument("--samples", type=int, default=384)
    ap.add_argument("--optix", action="store_true")
    ap.add_argument("--side", action="store_true")
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--export-mesh", action="store_true", help="Write the intermediate mesh for the light bake"
    )
    mode.add_argument("--irradiance", type=Path, help="Light cache computed by run.py")
    args = ap.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    if not bpy.app.background or not 96 <= args.width <= 8192 or not 1 <= args.samples <= 4096:
        ap.error("Use background mode with valid resolution and sample count")
    if args.width != 5413 and args.width % 3:
        ap.error("Use 5413 or a width divisible by three")
    layout = json.loads(args.layout.read_text(encoding="utf-8"))
    folder = args.out.resolve()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    build(sc, layout)
    if args.export_mesh:
        export_mesh(layout, folder)
        return
    folder.mkdir(parents=True, exist_ok=False)
    optics.paper()
    optics.finish_dice()
    optics.scatter()
    optics.focus_map(args.irradiance)
    w, n = args.width, args.samples
    sc.render.engine = "CYCLES"
    sc.render.resolution_x = w
    sc.render.resolution_y = round(w * 2 / 3)
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.use_curve_mapping = True
    curve = sc.view_settings.curve_mapping
    curve.initialize()
    curve.black_level = (0.028, 0.027, 0.028)
    curve.white_level = (0.984, 0.984, 0.988)
    curve.update()
    c = sc.cycles
    c.samples = n
    c.max_bounces = 16
    c.transmission_bounces = 13
    c.glossy_bounces = 7
    c.diffuse_bounces = 4
    c.sample_clamp_indirect = 6
    c.use_denoising = True
    c.use_adaptive_sampling = True
    c.adaptive_threshold = 0.0095 if n >= 256 else (0.012 if n >= 128 else 0.035)
    c.adaptive_min_samples = min(n, 72) if n >= 256 else min(n, 24)
    sc.render.use_stamp = False
    sc.render.filepath = "//match.png"
    sc.render.image_settings.compression = 20
    sc.render.use_file_extension = True
    sc.render.image_settings.color_depth = "8"
    sc.render.resolution_y = 3609 if w == 5413 else round(w * 2 / 3)
    sc.cycles.denoising_use_gpu = False
    c.use_auto_tile = True
    c.tile_size = 2048
    sc["Scale"] = "Nominal 16 mm. Lens and hidden faces estimated from one view."
    sc["Caustics"] = (
        "The Paper material has packed, mesh-traced irradiance for this setup. Disable its Emission Strength when relighting. See the rebuild instructions."
    )
    sc.render.use_persistent_data = False
    for area in bpy.context.screen.areas:
        if area.type == "VIEW_3D":
            v = area.spaces.active
            v.shading.color_type = "MATERIAL"
            v.overlay.show_overlays = False
            v.clip_start = 0.0001
            v.clip_end = 100.0
            v.region_3d.view_distance = 0.115
            v.region_3d.view_location = Vector((0.0, 0.016, 0.016))
            v.region_3d.view_perspective = "CAMERA"
            v.region_3d.view_camera_zoom = 16.0
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = bpy.data.objects["Violet"]
    sc.cycles.device = "GPU" if args.optix else "CPU"
    bpy.ops.wm.save_as_mainfile(filepath=str(folder / "dice.blend"), compress=True)
    bpy.ops.wm.open_mainfile(filepath=str(folder / "dice.blend"), load_ui=False)
    sc = bpy.context.scene
    if not any(im.packed_file for im in bpy.data.images if im.name.startswith("Key |")):
        raise RuntimeError("Missing packed caustics")
    if args.optix:
        pref = bpy.context.preferences.addons["cycles"].preferences
        pref.compute_device_type = "OPTIX"
        pref.refresh_devices()
        for dev in pref.devices:
            dev.use = dev.type == "OPTIX"
        if not any(d.use for d in pref.devices):
            raise RuntimeError("OptiX unavailable. Retry in a fresh folder without --optix.")
        sc.cycles.device = "GPU"

    for name in ["match", "side"] if args.side else ["match"]:
        if name == "side":
            sc.camera = bpy.data.objects["Low angle"]
            sc.render.resolution_x = min(w, 2100)
            sc.render.resolution_y = round(sc.render.resolution_x * 2 / 3)
            sc.cycles.samples = min(n, 144)
            sc.cycles.adaptive_min_samples = min(n, 24)
            sc.cycles.adaptive_threshold = 0.016
        sc.render.filepath = str(folder / (name + ".png"))
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
