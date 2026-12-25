"""Optional Blender-side static diffuse transfer to FBX vertex colors. Geometry in metres."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import bmesh
import numpy as np


def tessellate(data, step):
    bm=bmesh.new()
    try:
        bm.from_mesh(data)
        for it in range(8):
            edges=[e for e in bm.edges if e.calc_length()>step]
            if not edges:
                break
            if len(edges)>250000 or len(bm.verts)>400000:
                raise ValueError('Excess tessellation. Increase spacing or split large assemblies.')
            bmesh.ops.subdivide_edges(bm,edges=edges,cuts=1,use_grid_fill=True)
        bm.normal_update()
        bm.to_mesh(data)
        data.update()
    finally:
        bm.free()


def bake(objects,materials,light,python):
    """Run the optional CPU sampler in the caller's Python environment. No exec paths from a bundle."""
    opts=light['vertex']
    jobs=[]
    positions=[]
    triangles=[]
    normals=[]
    steps=opts.get('spacing',.064)
    total=0
    for ob in objects:
        data=ob.data
        active=[materials[m.name]['kind'] not in ('glass','sky','unlit','mirror','screen')
                for m in data.materials]
        if not any(active):
            continue
        if len(data.polygons)<4200 and max(ob.dimensions)>.15:
            tessellate(data,steps)
        nv,nl=len(data.vertices),len(data.loops)
        pts=np.empty(nv*3,np.float32)
        data.vertices.foreach_get('co',pts)
        pts=pts.reshape(-1,3)
        data.calc_loop_triangles()
        nt=len(data.loop_triangles)
        tri=np.empty(nt*3,'i')
        data.loop_triangles.foreach_get('vertices',tri)
        slots=np.empty(nt,'i')
        data.loop_triangles.foreach_get('material_index',slots)
        triangles.append(pts[tri.reshape(-1,3)[np.asarray(active)[slots]]])
        vi=np.empty(nl,'i')
        data.loops.foreach_get('vertex_index',vi)
        n=np.empty(nl*3,'f')
        data.corner_normals.foreach_get('vector',n)
        n=n.reshape(-1,3)
        # Preserve sharp edges without sampling every face corner independently.
        key=vi.astype('int64')
        for col in n.T:
            key=key*205+np.rint(col*100).astype('int64')
        _,idx,inv=np.unique(key,return_index=True,return_inverse=True)
        positions.append(pts[vi[idx]])
        normals.append(n[idx])
        jobs.append((data,total,inv.reshape(-1)))
        total+=len(idx)
    if not jobs:
        raise ValueError('No opaque meshes for the diffuse pass')
    print('Vertex samples',total,'triangles',sum(len(t) for t in triangles),flush=True)
    with tempfile.TemporaryDirectory(prefix='v2u_') as folder:
        folder=Path(folder)
        np.save(folder/'tri.npy',np.concatenate(triangles))
        np.save(folder/'p.npy',np.concatenate(positions))
        np.save(folder/'n.npy',np.concatenate(normals))
        (folder/'lights.json').write_text(json.dumps(light,allow_nan=False),encoding='utf8')
        env=dict(os.environ,OMP_NUM_THREADS='2',OPENBLAS_NUM_THREADS='1')
        for k in ('PYTHONHOME','PYTHONPATH'):
            env.pop(k,None)
        flags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0
        subprocess.run([str(Path(python).resolve(strict=True)), '-B', str(Path(__file__).with_name('sample_diffuse.py')),str(folder)],
                       check=True,env=env,creationflags=flags)
        irradiance=np.load(folder/'rgb.npy')
    for data,offset,inv in jobs:
        old=list(data.color_attributes)
        for attr in old:
            data.color_attributes.remove(attr)
        layer=data.color_attributes.new(name='Indirect',type='BYTE_COLOR',domain='CORNER')
        rgb=np.ones((len(inv),4),'f')
        rgb[:,:3]=irradiance[inv+offset]
        layer.data.foreach_set('color',rgb.ravel())
        data.color_attributes.active_color=layer
        data.update()
