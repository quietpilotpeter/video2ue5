"""Reproject a static landmark clicked in multiple output frames. Requires NumPy and SciPy."""
import argparse
from itertools import combinations
import json
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares


def fit(motion, marks, size=(960, 540), ref_width=960, z=None, prior=None, center=None, scale=3.0):
    if len(marks) < 2 or len(marks) != len({m[0] for m in marks}):
        raise ValueError("Use at least two distinct frame numbers")
    w, h = size
    if min(w, h, ref_width, scale) <= 0:
        raise ValueError("Invalid intrinsics or loss scale")
    if any(len(m) != 3 or type(m[0]) is not int or not 0 <= m[0] < len(motion)
           or not 0 <= m[1] < w or not 0 <= m[2] < h for m in marks):
        raise ValueError("Use [zero-based pose index, u, v] inside the specified frame")
    missing = [m[0] for m in marks if motion[m[0]] is None]
    if missing:
        raise ValueError(f"No registered pose at output indices {missing}. Use frames from the same solved part.")
    cs, rs, fs = zip(*(motion[m[0]] for m in marks))
    c, r, f = map(lambda x: np.asarray(x, dtype=float), (cs, rs, fs))
    if c.shape != (len(marks), 3) or r.shape != (len(marks), 3, 3) or f.shape != (len(marks),):
        raise ValueError("Expected motion records [xyz, camera_to_world_3x3, focal_px]")
    if (not all(np.isfinite(t).all() for t in (c, r, f)) or np.min(f) <= 0
            or not np.allclose(r.transpose(0, 2, 1) @ r, np.eye(3), atol=1e-3)
            or (np.linalg.det(r) < .999).any()):
        raise ValueError("Check camera positions, orientation convention and focal lengths")
    uv = np.asarray(marks, dtype=float)[:, 1:]
    principal = np.array(center if center is not None else (w/2, h/2))
    focal = f[:, None] * (w / ref_width)
    rays = np.c_[(uv-principal)/focal, np.ones(len(uv))]
    rays = (r @ rays[..., None])[..., 0]
    rays /= np.linalg.norm(rays, axis=1, keepdims=True)
    baseline = float(np.max(np.linalg.norm(c-c[0], axis=1)))
    if z is None and baseline < 1e-8:
        raise ValueError("Rotation alone cannot recover depth. Use translated views or a known plane.")

    def project(x):
        v = ((x-c)[:, None, :] @ r)[:, 0, :]
        if np.any(v[:, 2] <= 1e-8):
            raise ValueError("Point behind camera. Check correspondences and camera convention.")
        return principal + focal*v[:, :2]/v[:, 2:]

    def errors(x):
        return np.linalg.norm(project(x)-uv, axis=1)

    def quality(x):
        e = errors(x)
        return dict(xyz=x.round(5).tolist(), median_px=round(float(np.median(e)), 3),
                    rms_px=round(float(np.sqrt(np.mean(e**2))), 3),
                    per_frame_px={str(m[0]): round(float(t), 3) for m, t in zip(marks, e)})

    if z is None:
        # Use pair hypotheses so one misidentified feature does not determine the seed.
        seeds = []
        for i, j in combinations(range(len(c)), 2):
            mat = np.stack([rays[i], -rays[j]], axis=1)
            ts, _, rank, _ = np.linalg.lstsq(mat, c[j]-c[i], rcond=None)
            if rank == 2 and min(ts) > 0:
                seeds.append((c[i]+ts[0]*rays[i]+c[j]+ts[1]*rays[j])/2)
    else:
        seeds = [p + d*((z-p[2])/d[2]) for p, d in zip(c, rays) if abs(d[2]) > 1e-8]
    weights = []
    for seed in seeds:
        try:
            weights.append((np.median(errors(seed)), seed))
        except ValueError:
            continue
    if not weights:
        raise ValueError("No forward intersections. Need more parallax or consistent clicks.")
    seed = min(weights, key=lambda v: v[0])[1]
    def unpack(x):
        return x if z is None else np.r_[x, z]
    result = least_squares(lambda x: (project(unpack(x))-uv).ravel(),
                           seed if z is None else seed[:2], loss="soft_l1", f_scale=scale)
    if not result.success or np.linalg.matrix_rank(result.jac) < len(result.x):
        raise ValueError("Unconstrained fit. Review views, orientation and scale.")
    x = unpack(result.x)
    directions = x-c
    directions /= np.linalg.norm(directions, axis=1, keepdims=True)
    angle = float(np.degrees(np.arccos(np.clip(np.min(directions @ directions.T), -1., 1.))))
    warnings = []
    if angle < 1:
        warnings.append("Weak parallax. Depth is sensitive to clicks or to the assumed plane.")
    if len(c) < 3:
        warnings.append("Two views only. Check another view before trusting this depth.")
    if np.max(errors(x)) > 3*scale:
        warnings.append("Large residual. Inspect the worst views for a mismatch or pose drift.")
    report = dict(fitted=quality(x), fixed_z=z, max_parallax_deg=round(angle, 3), warnings=warnings)
    if prior is not None:
        report["prior"] = quality(np.asarray(prior, dtype=float))
    return report


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("motion", type=Path)
    a.add_argument("marks", type=Path, help="JSON array of [output frame, u, v] for one point")
    a.add_argument("--size", nargs=2, type=int, default=(960, 540))
    a.add_argument("--ref-width", type=int, default=960, help="Pixel width at which motion focal length is measured")
    a.add_argument("--z", type=float, help="Optional world height constraint, in camera position units")
    a.add_argument("--prior", nargs=3, type=float)
    a.add_argument("--center", nargs=2, type=float)
    a.add_argument("--scale", type=float, default=3, help="Soft-L1 pixel loss scale")
    args = a.parse_args()
    data = [json.loads(p.read_text(encoding="utf-8-sig")) for p in (args.motion, args.marks)]
    print(json.dumps(fit(*data, args.size, args.ref_width, args.z, args.prior, args.center, args.scale),
                     indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
