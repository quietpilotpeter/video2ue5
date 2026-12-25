"""Background-only fixture for the optional Blender integration test."""
from pathlib import Path
import sys

import bpy


def cube(name, x, z, size=2.):
    bpy.ops.mesh.primitive_cube_add(size=size, location=(x, 0, z))
    obj = bpy.context.object
    obj.name = name
    return obj


if not bpy.app.background:
    raise RuntimeError("Background Blender only")
target = Path(sys.argv[sys.argv.index("--")+1]).resolve()
if target.exists():
    raise FileExistsError(target)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'
scene.unit_settings.scale_length = .001
bpy.ops.mesh.primitive_plane_add(size=50.)
bpy.context.object.name = "Base"
cube("Grounded", 0., 1.)
cube("Stack", 0., 3.)
cube("Gap", 5., 1.2)
cube("Piercing", -5., .9)
a = cube("Pair", -9., 1.)
b = cube("Other", -13., 1.)
for part in (a,b):
    part.scale = (.8, 1.8, 1.)
    part.rotation_euler.z = .36
    part.select_set(True)
bpy.context.view_layer.objects.active = a
bpy.ops.object.join()
bpy.ops.object.camera_add(location=(0, 0, 40))
scene.camera = bpy.context.object
scene.camera.data.type = 'ORTHO'
scene.camera.data.ortho_scale = 48
scene.render.resolution_x = 960
scene.render.resolution_y = 540
scene.render.resolution_percentage = 100
bpy.ops.wm.save_as_mainfile(filepath=str(target))
