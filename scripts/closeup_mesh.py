"""Read evaluated Blender triangle meshes in world mm. Shared by the two close-up checks."""
import argparse
import json
import math
from pathlib import Path
import sys

import numpy as np


def arguments(description, contacts=False):
    p = argparse.ArgumentParser(description=description)
    p.add_argument("--blend", type=Path, required=True, help="saved Blender scene (background only)")
    p.add_argument("--object", dest="objects", action="append", required=True, help="mesh name, repeatable")
    p.add_argument("--mm-per-unit", type=float, help="override scene scale")
    p.add_argument("--out", type=Path, required=True, help="JSON report")
    if contacts:
        p.add_argument("--support", action="append", required=True, help="fixed supporting mesh, repeatable")
        p.add_argument("--tolerance-mm", type=float, required=True, help="maximum sampled gap for a link")
        p.add_argument("--fail-on-unconfirmed", action="store_true",
                       help="write the report, then fail if a link is missing")
        p.add_argument("--height-check", action="store_true", help="sample from +Z above a height field")
    a = p.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else None)
    if not a.blend.is_file() or a.blend.suffix.lower() != ".blend":
        p.error("--blend must be an existing .blend file")
    if a.out.suffix.lower() != ".json" or a.out.resolve() == a.blend.resolve():
        p.error("use a separate .json report")
    if a.out.exists() or a.out.is_symlink():
        p.error("choose a fresh output report")
    names = a.objects + getattr(a, "support", [])
    if not all(n.strip() for n in names) or len(names) != len(set(names)):
        p.error("each object or support must be specified once")
    if contacts and not (0 <= a.tolerance_mm < math.inf):
        p.error("invalid contact tolerance")
    if a.mm_per_unit is not None and not 0 < a.mm_per_unit < math.inf:
        p.error("invalid physical scale")
    return a


def load(a):
    import bpy
    if not bpy.app.background:
        raise RuntimeError("Use background Blender or Python with bpy. Cannot replace an interactive session.")
    result = bpy.ops.wm.open_mainfile(filepath=str(a.blend.resolve()), load_ui=False, use_scripts=False)
    if "FINISHED" not in result:
        raise RuntimeError("Cannot open blend")
    context = bpy.context
    scene = context.scene
    graph = context.evaluated_depsgraph_get()
    a.scale = a.mm_per_unit or 1000 * scene.unit_settings.scale_length
    meta = dict(file=a.blend.name, scene=scene.name, frame=scene.frame_current,
                mm_per_unit=a.scale, unit_system=scene.unit_settings.system,
                scale_override=a.mm_per_unit is not None)
    return scene, graph, meta


def mesh(name, scene, graph, scale):
    src = scene.objects.get(name)
    if src is None or src.type != "MESH":
        raise ValueError(f"Expected a mesh in the active scene: {name}")
    obj = src.evaluated_get(graph)
    data = obj.to_mesh()
    try:
        data.calc_loop_triangles()
        v = np.empty((len(data.vertices), 3), np.float32)
        f = np.empty((len(data.loop_triangles), 3), np.int32)
        data.vertices.foreach_get("co", v.ravel())
        data.loop_triangles.foreach_get("vertices", f.ravel())
        matrix = np.asarray(obj.matrix_world, dtype=float)
        points = (v @ matrix[:3, :3].T + matrix[:3, 3]) * scale
        if not len(f) or not np.isfinite(points).all():
            raise ValueError(f"No triangles or invalid vertices: {name}")
        tris = points[f]
        area = np.linalg.norm(np.cross(tris[:, 1]-tris[:, 0], tris[:, 2]-tris[:, 0]), axis=1)
        good = area > 0
        if not np.any(good):
            raise ValueError(f"No non-degenerate triangles: {name}")
        if not np.all(good):
            print(f"{name}: ignoring {int((~good).sum())} zero-area faces")
        return points, f[good]
    finally:
        obj.to_mesh_clear()


def pieces(v, f):
    """Union triangle vertices, number islands by the lowest evaluated vertex index."""
    parent = np.arange(len(v), dtype=np.int32)
    todo = f
    while len(todo):
        ids = parent[todo]
        keep = (ids[:, 0] != ids[:, 1]) | (ids[:, 0] != ids[:, 2])
        todo = todo[keep]
        ids = ids[keep]
        if not len(ids):
            break
        np.minimum.at(parent, ids, ids.min(axis=1, keepdims=True))
        while not np.array_equal(parent, parent[parent]):
            parent = parent[parent]
    label = parent[f[:, 0]]
    order = label.argsort(kind="stable")
    split = np.flatnonzero(np.diff(label[order])) + 1
    for part, idx in enumerate(np.split(order, split)):
        ix, local = np.unique(f[idx], return_inverse=True)
        yield part, v[ix], local.reshape(-1, 3)


def save(a, report):
    data = json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2)
    a.out.parent.mkdir(exist_ok=True, parents=True)
    with a.out.open("x", encoding="utf-8") as fp:
        print(data, file=fp)
    print("Report", a.out)
