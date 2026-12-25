"""Run inside a clean Blender background instance."""
from pathlib import Path
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from pack_scene import sample_translations, pack, read_camera

scene = bpy.context.scene
scene.frame_start, scene.frame_end = 10, 12
a = bpy.data.objects['Cube']
a['part'] = 'Body'
a['v2u_translate'] = True
b = a.copy()
b.data = a.data.copy()
b.location.x = 5
del b['v2u_translate']
scene.collection.objects.link(b)
ctrl = bpy.data.objects.new('Controller', None)
scene.collection.objects.link(ctrl)
a.parent = b.parent = ctrl
for i in range(3):
    ctrl.location = (i*.5, -i, .25*i)
    ctrl.keyframe_insert(data_path='location', frame=i+10)
parts = {'Body': [a,b]}
expected = [[0,0,0],[.5,-1,.25],[1,-2,.5]]
data = pack(Path(sys.argv[-1]), read_camera(scene))
assert data['version'] == 2 and len(data['parts']) == 1
assert data['parts'][0]['translation'] == expected
assert data['parts'][0]['p'] == [2.5,0.,0.]
assert sample_translations(scene, {'Still':[b]}, 3, None) == {}


def reject(reason, weights=None):
    try:
        sample_translations(scene,parts,3,weights)
    except ValueError as exc:
        assert reason in str(exc), exc
        assert scene.frame_current == 10
    else:
        raise AssertionError(reason)


reject('dynamic lighting', {'vertex':{'scale':2.}})
b.parent = None
reject('different translations')
b.parent = ctrl
for i in range(3):
    ctrl.rotation_euler.z = .2*i
    ctrl.keyframe_insert(data_path='rotation_euler', frame=10+i)
reject('Rotation/scale')

# Cap UVs need real area. Neither length nor perimeter seams should fold back.
from scene_kit import tube
from uv_check import collapsed
for closed in (True,False):
    obj=tube("Loop",[(0,0,0),(1,0,0),(1,2,0),(0,0,1)],.045,None,closed=closed)
    assert collapsed(obj.data)==[]
    uvs=obj.data.uv_layers.active.data
    assert abs(uvs[31].uv.x - .875)<1e-5 and uvs[30].uv.x==1.
    for p in obj.data.polygons[:24]:
        us=[uvs[i].uv.x for i in p.loop_indices]
        assert 0<max(us)-min(us)<.126

# A lower slab and a hidden filler must not cover a gap between two visible slabs.
from blockout_readback import coverage
from scene_kit import box, mat
left = box("Left", [-.5,0,-.1], [1,2,.2], None)
right = box("Right", [.5,0,-.1], [1,2,.2], None)
box("Below", [0,0,-1], [3,3,.1], None)
recipe = dict(objects=['Left','Right','Below'], spacing_m=.08, tolerance_m=.003,
              sections=[[[-.8,-.8,0],[.8,-.8,0]],[[-.7,.8,0],[.85,.8,0]]])
bpy.context.view_layer.update()
assert coverage(recipe)['ok']
right.location.x += .17
bpy.context.view_layer.update()
gap = coverage(recipe)
assert not gap['ok'] and 0 < gap['missed'] < gap['samples'] and gap['examples_m']
right.hide_render = True
try:
    coverage(recipe)
except ValueError as exc:
    assert 'hidden' in str(exc)
else:
    raise AssertionError("Hidden surface counted")

# One file can serve two material roles without changing the original colour space.
from pack_scene import export_material
folder = Path(sys.argv[-1]).parent
image = bpy.data.images.new("Blue", width=8, height=8)
image.filepath_raw = str(folder/'Blue.png')
image.file_format = 'PNG'
image.save()
bpy.data.images.remove(image)
path = str(folder/'Blue.png')
m = mat('Shared', 'FFFFFF', tex=path, rough_tex=path)
maps = [n.image for n in m.node_tree.nodes if n.type == 'TEX_IMAGE']
assert len(maps) == 2 and {i.colorspace_settings.is_data for i in maps} == {False, True}
textures = {}
meta = export_material(m, folder, textures)
assert meta['rough_tex'] != meta['tex'] and len(textures) == 2
assert export_material(m, folder, textures) == meta and len(textures) == 2
