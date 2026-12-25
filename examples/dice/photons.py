"""Trace the key light through the six meshes. This only writes local irradiance on the paper.
Input: exported vertices, normals and material slots. No photographs or cameras used."""

from concurrent.futures import ThreadPoolExecutor
from functools import partial

import cv2
import numpy as np
from embreex.rtcore_scene import EmbreeScene
from embreex.mesh_construction import TriangleMesh

# Transmission per unit distance, in nominal edge lengths.
colours = {
    "Blue": (0.00004, 0.29, 0.84),
    "Plum": (0.64, 0.012, 0.69),
    "Green": (0.0002, 0.97, 0.0004),
    "Red": (0.95, 0.0005, 0.02),
    "Violet": (0.74, 0.078, 0.89),
    "Lemon": (1.0, 0.88, 0.0005),
}


def prep(data):
    nv = 0
    vs = []
    fs = []
    ns = []
    ats = []
    ps = []
    for name, c in colours.items():
        v, n, t, p = [data[name + "_" + k] for k in ("v", "n", "t", "p")]
        vs.append(v)
        ns.append(n)
        fs.append(t + nv)
        nv += len(v)
        ats.append(np.tile(np.array(c, np.float32), (len(t), 1)))
        ps.append(p.astype(bool))
    scene = EmbreeScene()
    F = np.concatenate(fs)
    mesh = TriangleMesh(scene, np.concatenate(vs), F)
    return scene, mesh, np.concatenate(ns)[F], np.concatenate(ps), np.concatenate(ats)


def ip(a, b):
    return np.einsum("ij,ij->i", a, b)


def norm(a):
    return a / np.sqrt(ip(a, a))[:, None]


border = 3.5
P = 196
dim = int(border * 2 * P)


def sample(geometry, sun_direction, seed, n=160000):
    scene, mesh, normals, paint, transmission_rgb = geometry
    rng = np.random.default_rng(seed)
    sun = np.array(sun_direction, np.float32)
    sun /= np.linalg.norm(sun)
    a = np.cross(sun, np.array([0.0, 0.0, 1.0], np.float32))
    a /= np.linalg.norm(a)
    b = np.cross(sun, a)
    angle = rng.random(n, dtype=np.float32) * 6.283185
    radius = 0.05 * np.sqrt(rng.random(n, dtype=np.float32))
    d = norm(
        -sun
        + (a[None, :] * np.cos(angle)[:, None] + b[None, :] * np.sin(angle)[:, None]) * radius[:, None]
    )
    x0 = rng.random((n, 3), dtype=np.float32) * np.array([6.0, 6.0, 0], np.float32) + np.array(
        [-3.85, -3.15, 0], np.float32
    )
    pos = x0 - d * 6.0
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
            ok = miss & (~inside) & (d[:, 2] < -0.032)
            p = pos[ok]
            v = d[ok]
            xy = p[:, :2] - v[:, :2] * (p[:, 2:] / v[:, 2:])
            px = ((xy + border) * P).astype(np.int32)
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
        normal = norm(smooth[:, 0] * (1 - u - v) + smooth[:, 1] * u + smooth[:, 2] * v)
        normal *= np.where(ip(ray, normal) > 0, -1.0, 1.0).astype(np.float32)[:, None]
        cos = -ip(ray, normal)
        # Snell refraction, total internal reflection and path-length attenuation.
        eta = np.where(ins, 1.485, 1 / 1.485).astype(np.float32)
        k = 1 - eta**2 * (1 - cos * cos)
        tir = k < 0
        nd = eta[:, None] * ray + ((eta * cos - np.sqrt(np.maximum(k, 0)))[:, None]) * normal
        nd[tir] = ray[tir] + 2 * cos[tir, None] * normal[tir]
        pw[ins] *= np.maximum(transmission_rgb[hit[ins]], 0.00001) ** np.clip(
            length[ins] * 1.46, 0.04, 2.2
        )
        transmission = 1 - (0.038 + 0.962 * (1 - cos) ** 5)
        pw[~tir] *= transmission[~tir, None]
        survive = (pw.max(axis=1) > 0.004) & (pos[:, 2] > 0.0)
        inside = (ins ^ (~tir))[survive]
        power = pw[survive]
        d = norm(nd[survive])
        pos = pos[survive] + d * 0.00018
    if not dest:
        return np.empty(0, np.int32), np.empty((0, 3), np.float32), n
    return np.concatenate(dest), np.concatenate(values), n


def bake(geometry_path, output):
    """Cache only refracted key light on a 112 mm square. The input has no image data."""
    with np.load(geometry_path, allow_pickle=False) as data:
        trace = partial(sample, prep(data), data["sun"])
    hist = np.zeros((dim * dim, 3), np.float32)
    total = 0
    # Keep the seed sequence and reduction order fixed on machines with different thread counts.
    with ThreadPoolExecutor(max_workers=4) as pool:
        for target, colour, m in pool.map(trace, range(12341, 12341 + 176)):
            total += m
            np.add.at(hist, target, colour)
    energy = hist.reshape((dim, dim, 3)) * (P * P * 36.0 / total)
    energy = cv2.GaussianBlur(energy, (0, 0), 0.009 * P)
    if not np.isfinite(energy).all() or not np.any(energy > 0):
        raise RuntimeError("No valid illumination reached the receiver")
    np.save(output, energy, allow_pickle=False)
    print("Traced", total, "rays through the dice")
