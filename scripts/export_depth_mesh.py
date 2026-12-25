"""Write world-space triangles from a static Blender scene for camera-motion sampling."""
from pathlib import Path
import argparse
import sys

import bpy
import numpy as np


def export(path):
    if not bpy.app.background or path.suffix.lower()!='.npy' or path.exists():
        raise ValueError('Use background Blender and a new .npy file')
    scene=bpy.context.scene
    if abs(scene.unit_settings.scale_length-1)>1.e-6:
        raise ValueError('Use the same metre-scale scene as the camera')
    scene.frame_set(scene.frame_start)
    dg=bpy.context.evaluated_depsgraph_get()
    blocks=[]
    for ob in scene.objects:
        if ob.hide_render or ob.get('v2u_skip') or ob.type not in ('MESH','CURVE','FONT','SURFACE'):
            continue
        ev=ob.evaluated_get(dg)
        mesh=ev.to_mesh()
        if not mesh:
            continue
        try:
            mesh.transform(ev.matrix_world)
            active=[not m or (m.get('v2u_kind','solid') not in ('glass','sky') and
                               m.get('v2u_alpha',1.)>=.97) for m in mesh.materials] or [True]
            if not any(active):
                continue
            mesh.calc_loop_triangles()
            pts=np.empty(len(mesh.vertices)*3,'f')
            mesh.vertices.foreach_get('co',pts)
            tri=np.empty(len(mesh.loop_triangles)*3,'i')
            mesh.loop_triangles.foreach_get('vertices',tri)
            slot=np.empty(len(mesh.loop_triangles),'i')
            mesh.loop_triangles.foreach_get('material_index',slot)
            indices=tri.reshape(-1,3)[np.asarray(active)[slot]]
            if len(indices):
                blocks.append(pts.reshape(-1,3)[indices])
        finally:
            ev.to_mesh_clear()
    if not blocks:
        raise ValueError('No opaque triangles')
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('xb') as out:
        np.save(out,np.concatenate(blocks),allow_pickle=False)
    print(sum(len(a) for a in blocks),'triangles',path)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    export(parser.parse_args(sys.argv[sys.argv.index('--')+1:]).out.resolve())
