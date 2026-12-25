"""Fit a fixed upright edge from clicks at different heights in a Z-up camera solve."""
import argparse
import json
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares


def fit(motion, marks, size, ref_width=960, prior=None, scale=3., center=None):
    """Recover world XY. Only the horizontal pixel at each marked row is constrained."""
    w, h = size
    if not np.isfinite([w, h, ref_width, scale]).all() or min(w, h, ref_width, scale) <= 0:
        raise ValueError("Invalid intrinsics or loss scale")

    def invalid(mark):
        if not isinstance(mark, (tuple, list)) or len(mark) != 3:
            return True
        i, x, y = mark
        return (type(i) is not int or not 0 <= i < len(motion) or motion[i] is None or
                any(type(v) not in (int, float) for v in (x, y)) or
                not 0 <= x < w or not 0 <= y < h)

    if not isinstance(marks, (tuple, list)) or len(marks) < 2 or any(map(invalid, marks)):
        raise ValueError("Provide [frame, x, y] marks in at least two solved views")
    if len({m[0] for m in marks}) != len(marks):
        raise ValueError("Use one observation per distinct frame")
    c, r, f = [np.asarray(v, float) for v in zip(*(motion[m[0]] for m in marks))]
    principal = np.asarray(center if center is not None else [w/2, h/2], float)
    n = len(marks)
    if (c.shape != (n, 3) or r.shape != (n, 3, 3) or f.shape != (n,) or principal.shape != (2,)
            or not all(np.isfinite(a).all() for a in (c, r, f, principal)) or f.min() <= 0
            or not np.allclose(r.transpose(0, 2, 1) @ r, np.eye(3), atol=.001)
            or (np.linalg.det(r) < .999).any()):
        raise ValueError("Check poses, focal lengths and principal point")
    f = f * w/ref_width
    pixels = np.asarray(marks, float)[:, 1:]
    uv = (pixels-principal)/f[:, None]
    rays = (r @ np.c_[uv, np.ones(n)][:, :, None])[:, :2, 0]
    length = np.linalg.norm(rays, axis=1)
    if np.any(length < 1e-8):
        raise ValueError("A vertical ray cannot locate this edge")
    rays /= length[:, None]
    normals = np.column_stack([-rays[:, 1], rays[:, 0]])
    xy, _, rank, singular = np.linalg.lstsq(normals, (normals*c[:, :2]).sum(axis=1), rcond=1e-8)
    if rank != 2 or np.max(np.linalg.norm(c[:, :2]-c[0, :2], axis=1)) < 1e-8:
        raise ValueError("Need horizontal parallax from translated cameras")
    # The camera row defines a plane. Intersect it with the candidate vertical.
    planes = r[:, :, 1] - uv[:, 1, None]*r[:, :, 2]
    if np.min(abs(planes[:, 2])) < 1e-7:
        raise ValueError("A marked image row is parallel to the vertical")

    def measure(xy):
        if np.shape(xy) != (2,) or not np.isfinite(xy).all():
            raise ValueError("Expected finite world XY")
        delta = xy-c[:, :2]
        dz = -(delta*planes[:, :2]).sum(axis=1)/planes[:, 2]
        local = np.einsum('ni,nij->nj', np.c_[delta, dz], r)
        if (local[:, 2] <= 1e-8).any():
            raise ValueError("Edge behind camera. Check marks and pose alignment")
        return principal[0]+f*local[:, 0]/local[:, 2]-pixels[:, 0], c[:, 2]+dz

    result = least_squares(lambda p: measure(p)[0], xy, loss="soft_l1", f_scale=scale)
    if not result.success or np.linalg.matrix_rank(result.jac) < 2:
        raise ValueError("Edge solve failed. Check parallax and correspondence")

    def describe(p):
        dx, z = measure(p)
        return dict(xy=np.asarray(p).tolist(), median_px=float(np.median(abs(dx))),
                    worst_px=float(np.max(abs(dx))),
                    views=[dict(frame=m[0], dx_px=round(float(err), 3), z=float(height))
                           for m, err, height in zip(marks, dx, z)])

    best = describe(result.x)
    warnings = []
    if n < 3:
        warnings.append("Two views only. Check another view.")
    if singular[-1]/singular[0] < .015:
        warnings.append("Weak horizontal parallax. Depth is sensitive to marks.")
    if best['worst_px'] > 3*scale:
        warnings.append("Large residual. Verify the same straight edge is visible in every frame.")
    report = dict(fitted=best, warnings=warnings)
    if prior is not None:
        report['prior'] = describe(prior)
    return report


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('motion', type=Path)
    ap.add_argument('marks', type=Path, help="JSON array of [zero-based frame, x, y]")
    ap.add_argument('--size', type=int, nargs=2, required=True)
    ap.add_argument('--ref-width', type=float, default=960)
    ap.add_argument('--center', type=float, nargs=2)
    ap.add_argument('--scale', type=float, default=3.)
    ap.add_argument('--prior', type=float, nargs=2, help="Original edge in world X Y")
    args = ap.parse_args()
    inputs = [json.loads(p.read_text(encoding='utf-8-sig')) for p in (args.motion, args.marks)]
    print(json.dumps(fit(*inputs, args.size, args.ref_width, args.prior, args.scale, args.center),
                     indent=2, allow_nan=False))
