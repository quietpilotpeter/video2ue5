"""Report collapsed UV faces on authoring meshes. Optionally repair selected assemblies into a new blend."""
import argparse
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector
import numpy as np


def collapsed(mesh):
    """A whole face counts only if all its loop triangles have negligible texture area."""
    if not mesh.uv_layers.active:
        return None
    mesh.calc_loop_triangles()
    nt=len(mesh.loop_triangles)
    polys=np.empty(nt,'i')
    loops=np.empty(3*nt,'i')
    coords=np.empty(len(mesh.loops)*2,'f')
    mesh.loop_triangles.foreach_get('polygon_index',polys)
    mesh.loop_triangles.foreach_get('loops',loops)
    mesh.uv_layers.active.data.foreach_get('uv',coords)
    if not np.isfinite(coords).all():
        raise ValueError('Non-finite UVs on '+mesh.name)
    uv=coords.reshape(-1,2)[loops.reshape(-1,3)]
    a,b=uv[:,1]-uv[:,0],uv[:,2]-uv[:,0]
    twice=np.abs(a[:,0]*b[:,1]-a[:,1]*b[:,0])
    areas=np.bincount(polys,weights=twice,minlength=len(mesh.polygons))
    return np.flatnonzero(areas<1e-12).tolist()


def restore(mesh,indices):
    uv=mesh.uv_layers.active.data
    repaired=0
    for i in indices:
        face=mesh.polygons[i]
        if face.area<1.e-12:
            continue
        corners=list(face.loop_indices)
        xyz=[mesh.vertices[mesh.loops[j].vertex_index].co.copy() for j in corners]
        st=[uv[j].uv.copy() for j in corners]
        # Keep the longest non-zero UV edge fixed. Unfold perpendicular to this line.
        k=max(range(len(st)),key=lambda j:(st[j]-st[j-1]).length)
        x=xyz[k]-xyz[k-1]
        u=st[k]-st[k-1]
        if x.length<1e-9 or u.length<1e-8:
            # No preserved line. Use a face-local metric projection, with one repeat per metre.
            k=max(range(len(xyz)),key=lambda j:(xyz[j]-xyz[j-1]).length)
            x=(xyz[k]-xyz[k-1]).normalized()
            y=face.normal.cross(x)
            if min(x.length,y.length)<1e-9:
                continue
            for pt,j in zip(xyz,corners):
                pt=pt-xyz[k-1]
                uv[j].uv=(pt.dot(x),pt.dot(y))
            repaired+=1
            continue
        per_world=face.normal.cross(x).normalized()
        per_uv=Vector((-u.y,u.x))/x.length
        for pt,tex,j in zip(xyz,st,corners):
            uv[j].uv=tex+per_uv*(pt-xyz[k]).dot(per_world)
        repaired+=1
    mesh.update()
    return repaired


def run(report,parts=(),dest=None):
    if not bpy.app.background:
        raise RuntimeError('Run on a background copy')
    if report.exists() or (dest and (dest.exists() or dest.suffix.lower()!='.blend')):
        raise ValueError('Choose fresh destinations, including a new .blend for any repairs')
    if bool(parts)!=bool(dest):
        raise ValueError('Repairs require explicit --part names and --out')
    seen=set()
    rows=[]
    for obj in bpy.context.scene.objects:
        if obj.type!='MESH' or obj.hide_render:
            continue
        part=obj.get('part') or obj.name
        if parts and part not in parts:
            continue
        seen.add(part)
        bad=collapsed(obj.data)
        if bad==[]:
            continue
        item=dict(name=obj.name,assembly=part,before=len(bad) if bad is not None else None)
        if dest and (bad or bad is None):
            if obj.data.users>1 or obj.data.library:
                obj.data=obj.data.copy()
            if bad is None:
                obj.data.uv_layers.new(name='UVMap',do_init=False)
                bad=range(len(obj.data.polygons))
            item['fixed']=restore(obj.data,bad)
            item['after']=len(collapsed(obj.data))
        rows.append(item)
    if set(parts)-seen:
        raise ValueError('Some assembly names do not exist')
    if dest:
        dest.parent.mkdir(parents=True,exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(dest),copy=True,compress=True)
    report.parent.mkdir(parents=True,exist_ok=True)
    with report.open('x',encoding='utf8') as stream:
        json.dump(dict(assemblies=len(seen),issues=rows),stream,indent=2,allow_nan=False)
    print('Assemblies',len(seen),'meshes with missing or collapsed mapping',len(rows),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report',type=Path,required=True)
    parser.add_argument('--part',action='append',default=[])
    parser.add_argument('--out',type=Path)
    a=parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    run(a.report.resolve(),a.part,a.out.resolve() if a.out else None)
