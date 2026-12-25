"""Optional refracted-light bake for closed solids over a flat XY receiver at z=0.

Export evaluated meshes inside Blender. Call bake in normal Python with
requirements-bake.txt installed. No source image, camera or scene names are used.
"""

from concurrent.futures import ThreadPoolExecutor
from functools import partial

import numpy as np


def export_mesh(path, objects, sun, *, unit=1.0, opaque_slots=()):
    """Write the selected Blender meshes in world space. One distance unit spans unit Blender units."""
    if not np.isfinite(unit) or unit <= 0:
        raise ValueError("Use a positive scale")
    data = {"sun": np.asarray(sun, np.float32)}
    for ob in objects:
        me = ob.data
        me.calc_loop_triangles()
        matrix = ob.matrix_world
        normal_matrix = matrix.to_3x3().inverted().transposed()
        # Keep split normals at sharp edges. A fully smooth mesh can share vertices.
        if me.normals_domain == "POINT":
            coords = (v.co for v in me.vertices)
            normals = (v.normal for v in me.vertices)
            indices = (tuple(t.vertices) for t in me.loop_triangles)
        else:
            coords = (me.vertices[loop.vertex_index].co for loop in me.loops)
            normals = (item.vector for item in me.corner_normals)
            indices = (tuple(t.loops) for t in me.loop_triangles)
        data[ob.name + "_v"] = np.array([tuple(matrix @ v / unit) for v in coords], np.float32)
        data[ob.name + "_n"] = np.array(
            [tuple((normal_matrix @ n).normalized()) for n in normals], np.float32
        )
        data[ob.name + "_t"] = np.array(list(indices), np.int32)
        data[ob.name + "_p"] = np.array(
            [t.material_index in opaque_slots for t in me.loop_triangles], bool
        )
    with open(path, "xb") as stream:
        np.savez(stream, **data)


def _geometry(data, colours):
    from embreex.mesh_construction import TriangleMesh
    from embreex.rtcore_scene import EmbreeScene

    if not colours or set(colours) != {k[:-2] for k in data if k.endswith("_v")}:
        raise ValueError("Supply RGB transmission for each exported mesh")
    vertices, faces, normals, dye, opaque = [], [], [], [], []
    offset = 0
    for name, tint in colours.items():
        v, n, t, p = [data[name + "_" + k] for k in ("v", "n", "t", "p")]
        rgb = np.asarray(tint, np.float32)
        if rgb.shape != (3,) or not np.isfinite(rgb).all() or (rgb < 0).any() or (rgb > 1).any():
            raise ValueError("Linear transmission channels must be in [0, 1]")
        if (
            v.ndim != 2
            or v.shape[1] != 3
            or n.shape != v.shape
            or not len(v)
            or not np.isfinite(v).all()
            or not np.isfinite(n).all()
            or t.ndim != 2
            or t.shape[1] != 3
            or not len(t)
            or t.dtype.kind not in "iu"
            or t.min() < 0
            or t.max() >= len(v)
            or p.shape != (len(t),)
        ):
            raise ValueError("Invalid surface data for " + name)
        vertices.append(v.astype(np.float32, copy=False))
        normals.append(n.astype(np.float32, copy=False))
        faces.append(t.astype(np.int32, copy=False) + offset)
        offset += len(v)
        dye.append(np.broadcast_to(rgb, (len(t), 3)))
        opaque.append(p.astype(bool))
    scene = EmbreeScene()
    triangles = np.concatenate(faces)
    points = np.concatenate(vertices)
    mesh = TriangleMesh(scene, points, triangles)
    # Hold the mesh for the lifetime of the ray queries.
    return (
        scene,
        mesh,
        np.concatenate(normals)[triangles],
        np.concatenate(opaque),
        np.concatenate(dye),
    ), points


def _dot(a, b):
    return np.einsum("ij,ij->i", a, b)


def _unit(a):
    return a / np.maximum(np.sqrt(_dot(a, a))[:, None], 1.0e-12)


def _sample(seed, *, geometry, sun, span, dim, ior, spread, launch, distance, n=160000):
    scene, _mesh, normals, paint, transmission_rgb = geometry
    rng = np.random.default_rng(seed)
    ref = [0.0, 0.0, 1.0] if sun[2] < 0.99 else [1.0, 0.0, 0.0]
    a = np.cross(sun, np.array(ref, np.float32))
    a /= np.linalg.norm(a)
    b = np.cross(sun, a)
    angle = rng.random(n, dtype=np.float32) * 6.283185
    radius = spread * np.sqrt(rng.random(n, dtype=np.float32))
    d = _unit(-sun + (a * np.cos(angle)[:, None] + b * np.sin(angle)[:, None]) * radius[:, None])
    x, y, side = launch
    x0 = rng.random((n, 3), dtype=np.float32) * np.array([side, side, 0.0], np.float32) + np.array(
        [x, y, 0.0], np.float32
    )
    pos = x0 - d * distance
    pixels = dim / span
    f0 = ((ior - 1) / (ior + 1)) ** 2
    power = np.ones((n, 3), np.float32)
    inside = np.zeros(n, bool)
    dest = []
    values = []
    for bounce in range(11):
        if not len(d):
            break
        t = scene.run(pos, d, output=1)
        fi = t["primID"]
        miss = fi < 0
        # Only collect rays which have actually crossed the geometry.
        if bounce:
            ok = miss & (~inside) & (d[:, 2] < -1.0e-5)
            p = pos[ok]
            v = d[ok]
            xy = p[:, :2] - v[:, :2] * (p[:, 2:] / v[:, 2:])
            px = np.floor((xy + span / 2) * pixels).astype(np.int32)
            valid = (px.min(axis=1) >= 0) & (px.max(axis=1) < dim)
            dst = px[valid]
            dest.append(dst[:, 1] * dim + dst[:, 0])
            values.append(power[ok][valid])
        take = (~miss) & (~paint[fi])
        hit = fi[take]
        u = t["u"][take, None]
        v = t["v"][take, None]
        ray = d[take]
        length = t["tfar"][take, None]
        pos = pos[take] + length * ray
        pw = power[take]
        ins = inside[take]
        smooth = normals[hit]
        normal = _unit(smooth[:, 0] * (1 - u - v) + smooth[:, 1] * u + smooth[:, 2] * v)
        normal *= np.where(_dot(ray, normal) > 0, -1.0, 1.0).astype(np.float32)[:, None]
        cos = -_dot(ray, normal)
        # Snell refraction, total internal reflection and path-length attenuation.
        eta = np.where(ins, ior, 1 / ior).astype(np.float32)
        k = 1 - eta**2 * (1 - cos * cos)
        tir = k < 0
        nd = eta[:, None] * ray + ((eta * cos - np.sqrt(np.maximum(k, 0)))[:, None]) * normal
        nd[tir] = ray[tir] + 2 * cos[tir, None] * normal[tir]
        pw[ins] *= transmission_rgb[hit[ins]] ** length[ins]
        transmission = 1 - (f0 + (1 - f0) * (1 - cos) ** 5)
        pw[~tir] *= transmission[~tir, None]
        survive = (pw.max(axis=1) > 0.004) & (pos[:, 2] >= -1.0e-6 * span)
        inside = (ins ^ (~tir))[survive]
        power = pw[survive]
        d = _unit(nd[survive])
        pos = pos[survive] + d * (0.035 / pixels)
    if not dest:
        return np.empty(0, np.int32), np.empty((0, 3), np.float32), n
    return np.concatenate(dest), np.concatenate(values), n


def bake(path, transmission, *, span, resolution=512, ior=1.5, spread=0.05, batches=8, launch=None):
    """Return linear RGB energy on the centred span-wide square (row 0 is -Y).

    Supply linear RGB transmission through one distance unit per object. Use
    separate non-overlapping solids with one IOR. Optional launch=(x,y,side)
    selects the light's sampling square on the table, independent of the output.
    """
    import cv2

    if (
        not isinstance(resolution, int)
        or not 1 <= resolution <= 8192
        or not isinstance(batches, int)
        or batches < 1
        or not np.isfinite([span, ior, spread]).all()
        or span <= 0
        or ior < 1
        or spread < 0
    ):
        raise ValueError("Check resolution, batches, span, IOR and angular spread")
    with np.load(path, allow_pickle=False) as data:
        sun = np.asarray(data["sun"], np.float32)
        if sun.shape != (3,) or not np.isfinite(sun).all() or sun[2] <= 0:
            raise ValueError("The light must be above the table")
        sun = sun / np.linalg.norm(sun)
        if sun[2] <= spread:
            raise ValueError("The light cone grazes the table")
        geometry, points = _geometry(data, transmission)
    height = float(points[:, 2].max())
    if height <= 0 or points[:, 2].min() < -span * 1.0e-6:
        raise ValueError("Place meshes above the z=0 plane")
    if launch is None:
        # Bound the incoming footprint even if the key light is oblique.
        projected = points[:, :2] - points[:, 2:] * sun[:2] / sun[2]
        lo, hi = projected.min(axis=0), projected.max(axis=0)
        pad = 2 * height * spread / (sun[2] * (sun[2] - spread))
        side = float(max(hi - lo) + 2 * pad)
        launch = (*((lo + hi - side) / 2), side)
    if len(launch) != 3 or not np.isfinite(launch).all() or launch[2] <= 0:
        raise ValueError("Expected a finite sampling square with positive side length")
    distance = max(launch[2], 1.01 * height * np.hypot(1, spread) / (sun[2] - spread))
    trace = partial(
        _sample,
        geometry=geometry,
        sun=sun,
        span=span,
        dim=resolution,
        ior=ior,
        spread=spread,
        launch=launch,
        distance=float(distance),
    )
    hist = np.zeros((resolution**2, 3), np.float32)
    total = 0
    with ThreadPoolExecutor(max_workers=4) as pool:
        for target, colour, count in pool.map(trace, range(12341, 12341 + batches)):
            np.add.at(hist, target, colour)
            total += count
    energy = hist.reshape((resolution, resolution, 3)) * (
        (resolution * launch[2] / span) ** 2 / total
    )
    energy = cv2.GaussianBlur(energy, (0, 0), 1.75, borderType=cv2.BORDER_CONSTANT)
    if not np.isfinite(energy).all() or not np.any(energy > 0):
        raise RuntimeError("No valid illumination reached the receiver")
    return energy
