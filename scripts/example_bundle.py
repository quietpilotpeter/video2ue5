"""Create a small original three-dimensional lens and mirror test. Run in factory Blender background."""
import argparse
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector

sys.path.insert(0,str(Path(__file__).resolve().parent))
from scene_kit import ball, box, group, mat, rod, tube
from pack_scene import pack, read_camera


def make(folder,bake_python):
    if not bpy.app.background:
        raise RuntimeError('Use Blender in background mode')
    folder.mkdir(parents=True,exist_ok=False)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    ivory=mat('Limestone','DAD3C2',.66)
    blue=mat('Cobalt','15486A',.32,.24)
    ochre=mat('Ochre','DF8A31',.41)
    silver=mat('Silver','D3D9DE',.05,1,kind='mirror')
    brass=mat('Brass','AB8259',.28,.58)
    group('Bay')
    box('Base',(0,0,-.06),(5,6,.12),ivory)
    box('Rear',(0,1.6,1.42),(5,.08,2.84),ivory)
    group('Mirror')
    box('Frame',(.45,1.47,1.16),(1.6,.07,1.81),brass,.018)
    box('Silver',(.45,1.421,1.16),(1.50,.03,1.71),silver,.004)
    group('Study')
    rod('Plinth',(-.25,.31,0),(-.25,.31,.64),.34,blue,.30,seg=48,bevel=.02)
    ball('Glaze',(-.25,.31,.925),(.57,.57,.57),ochre,seg=42,rings=26)
    tube('Ring',[(.03+.5*math.cos(i*math.tau/88),.38,1.15+.5*math.sin(i*math.tau/88))
                 for i in range(88)],.034,brass,True,14)
    scene.render.resolution_x=1280
    scene.render.resolution_y=720
    scene.render.fps=24
    scene.frame_start=1
    scene.frame_end=48
    bpy.ops.object.camera_add(location=(0,-2.9,1.21))
    cam=scene.camera=bpy.context.object
    cam.data.sensor_fit='HORIZONTAL'
    cam.data.sensor_width=36
    for i in range(1,49):
        t=(i-1)/47.
        cam.location.x=-.65+t*1.5
        cam.rotation_euler=(Vector((.14,.54,.93))-cam.location).to_track_quat('-Z','Y').to_euler()
        cam.data.lens=31.+7.*t
        cam.keyframe_insert('location',frame=i)
        cam.keyframe_insert('rotation_euler',frame=i)
        cam.data.keyframe_insert('lens',frame=i)
    bpy.ops.object.light_add(type='AREA',location=(-.9,-.53,2.7))
    key=bpy.context.object
    key.rotation_euler=(Vector((0,.21,.32))-key.location).to_track_quat('-Z','Y').to_euler()
    key.data.energy=128.
    key.data.size=1.3
    light=dict(bounce=.18,lights=[dict(type='rect',name='Softbox',p=list(key.location),aim=[0,.21,.32],
                    size=[1.3,1.3],power=15.,color='FFF3DF')],
               planes=[dict(material='Silver',normal=[0,-1,0],p=[.45,1.406,1.16],width=640,gain=.78)])
    if bake_python:
        light['vertex']=dict(spacing=.07,scale=3.,dynamic=.11)
    (folder/'lights.json').write_text(json.dumps(light,indent=2),encoding='utf8')
    scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(folder/'study.blend'))
    pack(folder/'bundle',read_camera(scene),light,bake_python)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--bake-python',type=Path)
    args=parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    make(args.out.resolve(),args.bake_python)
