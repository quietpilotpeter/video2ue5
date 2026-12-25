"""Fit an upright circular silhouette, reserving entire views for validation."""
import argparse
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares

from build_scene import require
from survey_structure import read, training, validate_camera, write


def silhouette(pose, center, radius, side, y, size, ref=960):
    """Pixel x of the left or right apparent contour on a named image row."""
    c, r, f = pose
    w, h = size
    v = (y-h/2)/(f*w/ref)
    delta = center-np.asarray(c[:2])
    d = np.linalg.norm(delta)
    if d <= radius:
        return None
    a = radius/d*(1 if side == 'left' else -1)
    tangent = np.sqrt(1-a*a)*delta + a*np.array([-delta[1], delta[0]])
    # Constrain the horizontal direction while intersecting the specified scanline.
    normal = np.array([tangent[1], -tangent[0], 0.]) @ r
    if abs(normal[0]) < 1.e-9:
        return None
    u = -(normal[1]*v+normal[2])/normal[0]
    if tangent @ (np.asarray(r) @ [u, v, 1.])[:2] <= 0:
        return None
    return float(w/2+u*f*w/ref)


def fit(motion, spec):
    w, h, ref, held = validate_camera(motion, spec)
    side = spec['side']
    require(side in ('left', 'right'), 'Specify the visible left or right silhouette of the solid')
    rows = spec['marks']
    fit_rows = training(rows, motion, spec)
    require(len(fit_rows) >= 4 and any(i in held for i, _, _ in rows),
            'Use four or more fit views plus independent observations')
    matrix, rhs = [], []
    for i, u, v in fit_rows:
        c, r, f = motion[i]
        ray = np.asarray(r) @ [(u-w/2)*ref/(f*w), (v-h/2)*ref/(f*w), 1.]
        right = np.array([ray[1], -ray[0]])
        require(np.linalg.norm(right) > 1.e-7, 'Vertical ray')
        right /= np.linalg.norm(right)
        matrix.append([*right, -1 if side == 'left' else 1])
        rhs.append(right @ c[:2])
    cond = float(np.linalg.cond(matrix))
    require(cond < 1.e5, 'Insufficient variation of tangent direction')
    seed = np.linalg.lstsq(matrix, rhs, rcond=None)[0]
    require(seed[2] > 0, 'Check silhouette side or angle coverage')

    def error(a, row):
        i, u, v = row
        x = silhouette(motion[i], a[:2], a[2], side, v, (w, h), ref)
        return None if x is None else x-u

    def residual(a):
        return [1.e5 if (e := error(a, row)) is None else e for row in fit_rows]
    sol = least_squares(residual, seed, bounds=([-np.inf, -np.inf, 0.], np.inf),
                        loss='soft_l1', f_scale=2.)
    require(sol.success and sol.x[2] > 1.e-7 and np.linalg.matrix_rank(sol.jac) == 3,
            'Unconstrained silhouette, mark more angles')
    checks = [dict(frame=row[0], held=row[0] in held, dx_px=error(sol.x, row)) for row in rows]
    note = ['Low angular coverage. Center and radius may be unstable.'] if cond > 500 else []
    if any(t['dx_px'] is None for t in checks):
        note.append('A tangent fell behind or inside a camera. Review the marked side.')
    return dict(center_xy=sol.x[:2].tolist(), radius=float(sol.x[2]), condition=cond,
                side=side, checks=checks, warnings=note,
                scope='Apparent contour only. Verify height, ends, openings and actual occluders separately.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('motion', type=Path)
    parser.add_argument('spec', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    result = fit(read(args.motion), read(args.spec))
    write(args.out, result)
    print(result['center_xy'], result['radius'], result['warnings'])
