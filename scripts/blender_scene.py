"""Run in a factory-startup background Blender process via build_scene.py."""
import json
import math
import os
from pathlib import Path
import bpy
from mathutils import Matrix, Vector


def rgb(hexcode):
    def linear(v):
        return v / 12.92 if v <= .04045 else ((v + .055) / 1.055)**2.4
    return [linear(int(hexcode[i:i+2], 16)/255) for i in (0, 2, 4)] + [1.]


def aim(obj, direction):
    obj.rotation_euler = Vector(direction).to_track_quat('-Z', 'Y').to_euler()


def start(job):
    if not bpy.app.background:
        raise RuntimeError("Only run in a fresh background process")
    root = Path(job["out"])
    data = job["scene"]
    dest = root/"scene.blend"
    if dest.exists():
        raise FileExistsError(dest)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.unit_settings.system = 'METRIC'
    s.render.resolution_percentage = 100
    s.render.resolution_x, s.render.resolution_y = data['width'], data['height']
    s.render.fps = data['fps']
    s.frame_start, s.frame_end = 1, len(data['eyes'])
    s.render.engine = 'CYCLES'
    s.cycles.samples = job["samples"]
    s.cycles.use_denoising = True
    s.cycles.max_bounces = 4
    s.world = bpy.data.worlds.new("Skylight")
    s.world.use_nodes = True
    bg = s.world.node_tree.nodes['Background']
    bg.inputs['Color'].default_value = (.68, .78, 1., 1.)
    bg.inputs['Strength'].default_value = .53
    s.view_settings.view_transform = 'AgX'
    s.view_settings.exposure = -.15
    if job.get("optix"):
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = 'OPTIX'
        prefs.refresh_devices()
        for d in prefs.devices:
            d.use = d.type == 'OPTIX'
        if not any(d.use for d in prefs.devices):
            raise RuntimeError("No OptiX device available. Omit --optix for CPU.")
        s.cycles.device = 'GPU'
    mats = {}
    for ob in data["objects"]:
        color = ob["rgb"]
        if color not in mats:
            mat = bpy.data.materials.new("Paint_"+color)
            mat.use_nodes = True
            mat.diffuse_color = rgb(color)
            bsdf = mat.node_tree.nodes.get('Principled BSDF')
            bsdf.inputs['Base Color'].default_value = rgb(color)
            bsdf.inputs['Roughness'].default_value = .58
            mats[color] = mat
        if ob["shape"] == "box":
            bpy.ops.mesh.primitive_cube_add(size=1)
        elif ob["shape"] == "sphere":
            bpy.ops.mesh.primitive_uv_sphere_add(segments=40, ring_count=24, radius=.5)
        else:
            bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=.5, depth=1)
        obj = bpy.context.object
        obj.name = ob["name"]
        obj.scale = ob["size"]
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        obj.location = ob["p"]
        obj.rotation_euler = [math.radians(a) for a in ob["rot"]]
        obj.data.materials.append(mats[color])
        if ob["shape"] == "sphere":
            for f in obj.data.polygons:
                f.use_smooth = True
        else:
            bevel = obj.modifiers.new("Edge highlight", 'BEVEL')
            bevel.width = min(.009, min(ob["size"])*.095)
            bevel.segments = 3
            bevel.harden_normals = True
            obj.modifiers.new("Face normals", 'WEIGHTED_NORMAL')
    bpy.ops.object.light_add(type='SUN', location=(-3, -2, 4))
    key = bpy.context.object
    key.data.energy = 5.2
    key.data.angle = math.radians(2.1)
    key.data.color = (1., .79, .55)
    aim(key, (1, .61, -.56))
    bpy.ops.object.light_add(type='AREA', location=(1.4, -2., 3.1))
    fill = bpy.context.object
    fill.data.energy = 136
    fill.data.shape = 'DISK'
    fill.data.size = 4.
    aim(fill, (-1, 2.8, -1.7))
    bpy.ops.object.camera_add()
    cam = s.camera = bpy.context.object
    cam.data.sensor_fit = 'HORIZONTAL'
    cam.data.sensor_width = 36.
    cam.data.lens = 36. * data["focal"]/data["width"]
    for i, pos in enumerate(data["eyes"], 1):
        cam.location = pos
        if "fovs" in data:
            cam.data.lens = 18./math.tan(math.radians(data["fovs"][i-1])*.5)
            cam.data.keyframe_insert(data_path="lens", frame=i)
        if "rotations" in data:
            matrix = Matrix(data["rotations"][i-1]) @ Matrix.Diagonal((1., -1., -1.))
            cam.rotation_euler = matrix.to_euler("XYZ", cam.rotation_euler)
        else:
            aim(cam, Vector(data["target"])-Vector(pos))
        for key in ("location", "rotation_euler"):
            cam.keyframe_insert(data_path=key, frame=i)
    s.frame_set(1)
    s.render.image_settings.file_format = "PNG"
    s.render.filepath = "//frames/"
    bpy.ops.wm.save_as_mainfile(filepath=str(dest), check_existing=True)
    bpy.ops.wm.open_mainfile(filepath=str(dest))
    s = bpy.context.scene
    if s.frame_end != len(data["eyes"]) or not s.camera or any(
            s.objects.get(o["name"]) is None for o in data["objects"]):
        raise RuntimeError("Saved scene did not round trip")
    if 'apertures' in data:
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from blockout_readback import verify
        verify(data, root/'geometry.json')
    for k in job["frames"]:
        s.frame_set(k+1)
        s.render.filepath = str(root/"blender"/f"{k:04}.png")
        bpy.ops.render.render(write_still=True)
    (root/"blender.json").write_text(json.dumps(dict(version=bpy.app.version_string,
        reloaded=True, objects=len(data["objects"]), frames=job["frames"])), encoding="utf8")


if __name__ == "__main__":
    start(json.loads(Path(os.environ["V2U_JOB"]).read_text(encoding="utf8")))
