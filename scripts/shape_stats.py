"""Measure connected pieces in a saved Blender scene, including optional screen coverage."""
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from closeup_mesh import arguments, load, mesh, pieces, save


def camera(scene, graph, scale):
    if not scene.camera or scene.camera.data.type not in {"PERSP", "ORTHO"}:
        return None, None
    r = scene.render
    w, h = [max(1, n * r.resolution_percentage // 100) for n in (r.resolution_x, r.resolution_y)]
    cam = scene.camera.evaluated_get(graph)
    p = cam.calc_matrix_camera(graph, x=w, y=h, scale_x=r.pixel_aspect_x, scale_y=r.pixel_aspect_y)
    pv = np.asarray(p @ cam.matrix_world.normalized().inverted(), dtype=float)
    pv[:, :3] /= scale
    return pv, dict(name=scene.camera.name, full_frame_px=[w, h], ignores_occlusion=True)


def projected(v, pv, size):
    clip = v @ pv[:, :3].T + pv[:, 3]
    if np.any(clip[:, 3] <= 0):
        return None
    ndc = clip[:, :3] / clip[:, 3:4]
    if ndc[:, 2].min() < -1 or ndc[:, 2].max() > 1:
        return None
    px = (ndc[:, :2] * [0.5, -0.5] + 0.5) * size
    low, high = px.min(axis=0), px.max(axis=0)
    if (low >= size).any() or (high <= 0).any():
        return None
    return np.r_[np.maximum(0, low), np.minimum(size, high)].round(3).tolist()


def quantiles(rows, key):
    values = [(r[key], r["part"]) for r in rows if r.get(key) is not None]
    if not values:
        return None
    numbers = [v for v, _ in values]
    return dict(p10_p50_p90=np.percentile(numbers, [10, 50, 90]).round(6).tolist(),
                min_value_part=min(values), max_value_part=max(values), count=len(values))


def spacing(rows):
    """Spacing within one object. Compare axes only when both directions are distinct."""
    if len(rows) < 2:
        return
    from mathutils.kdtree import KDTree
    index = KDTree(len(rows))
    for i, row in enumerate(rows):
        index.insert(row["center_mm"], i)
    index.balance()
    for i, row in enumerate(rows):
        _, j, dist = next(r for r in index.find_n(row["center_mm"], 2) if r[1] != i)
        row["neighbor"] = rows[j]["part"]
        row["spacing_mm"] = round(dist, 5)
        a, b = row["long_axis_xyz"], rows[j]["long_axis_xyz"]
        row["axis_similarity"] = (min(1., round(abs(float(np.dot(a, b))), 5))
                                  if a is not None and b is not None else None)


def dimensions(v, triangles, basis):
    """Use area moments so denser tessellation on one face cannot tilt a principal axis."""
    tri = np.asarray(v, dtype=float)[triangles]
    weight = np.linalg.norm(np.cross(tri[:, 1]-tri[:, 0], tri[:, 2]-tri[:, 0]), axis=1)
    if not weight.sum() > 0:
        raise ValueError("Triangle island has no measurable surface")
    weight /= weight.sum()
    center = weight @ tri.mean(axis=1)
    tri -= center
    # Exact second moment of a uniform triangle about the common surface centroid.
    sums = tri.sum(axis=1)
    cov = (sums.T @ (weight[:, None]*sums) +
           np.einsum("i,ijk,ijl->kl", weight, tri, tri, optimize=True)) / 12
    eig, axes = np.linalg.eigh(cov)
    distinct = eig[-1] > 1.05*eig[-2]
    local = v-center
    obj_spans = np.ptp(local @ basis, axis=0)
    # A near-cube or disk has no reliable long direction. Use its object-aligned frame.
    frame = axes if distinct else basis
    length, width, height = sorted(map(float, np.ptp(local @ frame, axis=0)), reverse=True)
    return dict(center_mm=center.round(6).tolist(), object_axes_mm=obj_spans.round(6).tolist(),
                measurement_frame="surface_pca" if distinct else "object",
                length_mm=round(length, 6), width_mm=round(width, 6), thickness_mm=round(height, 6),
                aspect=round(length / width, 6) if width > 1e-10 else None,
                long_axis_xyz=axes[:, -1].round(7).tolist() if distinct else None)


def main():
    a = arguments(__doc__)
    scene, graph, report = load(a)
    pv, info = camera(scene, graph, a.scale)
    report.update(camera=info, objects={})
    for name in a.objects:
        rows = []
        obj = scene.objects[name].evaluated_get(graph)
        basis = np.asarray(obj.matrix_world.to_quaternion().to_matrix(), dtype=float)
        for part, v, f in pieces(*mesh(name, scene, graph, a.scale)):
            row = dict(part=part, **dimensions(v, f, basis))
            if info:
                box = projected(v, pv, info["full_frame_px"])
                row["frame_box_px"] = box
                if box:
                    w, h = box[2]-box[0], box[3]-box[1]
                    row["span_px"] = round(max(w, h), 3)
                    row["frame_box_pct"] = round(100*w*h / np.prod(info["full_frame_px"]), 6)
            rows.append(row)
        spacing(rows)
        stats = {k:quantiles(rows, k) for k in
                 ("length_mm", "width_mm", "thickness_mm", "aspect", "span_px",
                  "frame_box_pct", "spacing_mm", "axis_similarity")}
        report["objects"][name] = dict(count=len(rows), stats=stats, parts=rows)
        print(name, len(rows), "aspect", stats["aspect"])
    save(a, report)


if __name__ == "__main__":
    main()
