"""Read a reopened Blender blockout. Check evaluated geometry and probe each cut in world space."""
import argparse
import json
from pathlib import Path
import sys

import bpy
from mathutils import Euler, Vector
import numpy as np


def axes(item):
    return Euler(np.radians(item['rot']).tolist(), 'XYZ').to_matrix()


def measure(data):
    scene = bpy.context.scene
    dg = bpy.context.evaluated_depsgraph_get()
    found = {o.name: o for o in scene.objects if o.type == 'MESH' and not o.hide_render}
    expected = {item['name'] for item in data['objects']}
    errors = []
    for item in data['objects']:
        obj = found.get(item['name'])
        if obj is None:
            continue
        current = obj.evaluated_get(dg)
        mesh = current.to_mesh()
        try:
            if not mesh.polygons:
                errors.append(dict(name=obj.name, error='empty'))
                continue
            xyz = np.empty(len(mesh.vertices)*3, dtype='f')
            mesh.vertices.foreach_get('co', xyz)
            mat = np.array(current.matrix_world)
            pts = xyz.reshape(-1, 3) @ mat[:3, :3].T + mat[:3, 3]
            coords = (pts-item['p']) @ np.asarray(axes(item))
            half = np.asarray(item['size'])/2
            deviation = float(np.max(np.abs([coords.max(0)-half, coords.min(0)+half])))
            if deviation > .001:
                errors.append(dict(name=obj.name, max_extent_error_m=deviation))
        finally:
            current.to_mesh_clear()
    cuts = []
    for cut in data.get('apertures', []):
        x, y, z = axes(cut).col
        width, depth, height = cut['size']
        hits = []
        for sx in (-.48, -.25, 0., .25, .48):
            for sz in (-.48, -.25, 0., .25, .48):
                p = Vector(cut['p']) + x*(width*sx) + z*(height*sz) - y*(depth*.5)
                hit, _, _, _, obj, _ = scene.ray_cast(dg, p, y, distance=depth)
                if hit:
                    hits.append(dict(x=sx, z=sz, object=obj.name))
        cuts.append(dict(name=cut['name'], samples=25, obstructions=hits))
    ok = expected == set(found) and not errors and not any(v['obstructions'] for v in cuts)
    return dict(ok=ok, checked=len(expected & found.keys()), tolerance_m=.001, changes=errors,
                missing=sorted(expected-found.keys()), extra=sorted(found.keys()-expected), openings=cuts)


def coverage(data):
    """Sample the expected strip between ordered pairs of world points, in metres."""
    from mathutils.bvhtree import BVHTree
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from closeup_mesh import mesh
    scene, dg = bpy.context.scene, bpy.context.evaluated_depsgraph_get()
    names, rows = data['objects'], np.asarray(data['sections'], dtype=float)
    step, tol = data['spacing_m'], data['tolerance_m']
    if (not isinstance(names, list) or not names or not all(isinstance(n, str) and n for n in names)
            or rows.shape[1:] != (2, 3) or len(rows) < 2 or not np.isfinite(rows).all()
            or not all(type(v) in (int, float) and np.isfinite(v) and v > 0 for v in (step, tol))):
        raise ValueError('Specify meshes, at least two 3D point pairs, positive spacing_m and tolerance_m')
    trees = []
    for name in names:
        obj = scene.objects.get(name)
        if obj is None or obj.hide_render:
            raise ValueError('Missing or hidden surface '+name)
        v, f = mesh(name, scene, dg, scene.unit_settings.scale_length)
        trees.append(BVHTree.FromPolygons(v.tolist(), f.tolist(), all_triangles=True))
    def centers(edges):
        n = max(1, int(np.ceil(np.linalg.norm(edges, axis=1).max()/step)))
        return (np.arange(n)+.5)/n
    missed, samples, examples = 0, 0, []
    for a, b in zip(rows, rows[1:]):
        # The strip can turn and change width. A lower storey must not hide a hole.
        for t in centers(b-a):
            left, right = a+t*(b-a)
            for u in centers([right-left]):
                p = left+u*(right-left)
                normal = np.cross(right-left, (1-u)*(b[0]-a[0])+u*(b[1]-a[1]))
                length = np.linalg.norm(normal)
                if length <= 1.e-12:
                    raise ValueError('Degenerate strip. Order each pair from the same side.')
                normal /= length
                samples += 1
                if not any(tree.ray_cast(p+tol*normal, -normal, 2*tol)[0] is not None for tree in trees):
                    missed += 1
                    if len(examples) < 10:
                        examples.append(p.tolist())
    return dict(ok=missed == 0, samples=samples, missed=missed, examples_m=examples,
                objects=names, spacing_m=step, tolerance_m=tol)


def verify(data, path, *, surface=False):
    if not bpy.app.background:
        raise ValueError('Inspect a saved scene in background Blender')
    result = coverage(data) if surface else measure(data)
    with Path(path).open('x', encoding='utf8') as out:
        json.dump(result, out, indent=2, allow_nan=False)
    if not result['ok']:
        raise ValueError('Geometry check failed. Inspect '+str(path))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scene', type=Path, help='Blockout scene or coverage recipe')
    parser.add_argument('--coverage', action='store_true', help='Only probe a specified strip of surface')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    verify(json.loads(args.scene.read_text(encoding='utf8')), args.out, surface=args.coverage)
