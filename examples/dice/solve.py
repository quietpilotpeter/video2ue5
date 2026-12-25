"""Fit two layers of dice to hand-marked pip centres and visible silhouette limits."""

from itertools import combinations
import argparse
import json
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares

# Measured on a 3887 by 2592 preview of the full reference. x increases right, y down.
FRAME = (3887, 2592)
# name, rough x / y in edge lengths, in-plane heading, layer
LAYOUT = [
    ("Blue", -0.86, 0.58, -27, 0),
    ("Red", 0.58, 0.88, 5, 0),
    ("Green", 1.32, -0.08, 27, 0),
    ("Plum", 0.17, -0.64, -8, 0),
    ("Violet", -0.16, 0.38, 12, 1),
    ("Lemon", 1.24, -0.25, 29, 1),
]
# F = front, L/R = side, T = top. Row order goes from top to bottom, left to right.
# Entries set to None are occluded. The upper two top centres are kept out of the fit.
OBSERVED = [
    dict(
        F=[(933, 1274), (1094, 1473), (1251, 1672)],
        R=[(1508, 1345), (1625, 1289), (1730, 1226), (1511, 1650), None, None],
        T=[(1216, 946), None, (1278, 1006), (1024, 1026), (1336, 1070)],
    ),
    dict(T=[(2370, 950)]),
    dict(F=[(2957, 1506), (3316, 1470), (3140, 1672), (2960, 1878), (3316, 1833)]),
    dict(
        F=[(1829, 1592), (2210, 1610), (2020, 1793), (1829, 1965), (2210, 1984)],
        T=[(1918, 1219), (2140, 1230), (2366, 1242), (1847, 1302), (2066, 1313), (2302, 1326)],
    ),
    dict(
        F=[(1711, 525), (2078, 511), (1714, 890), (2080, 874)],
        L=[(1377, 424), (1449, 493), (1409, 634), (1377, 775), (1449, 853)],
    ),
    dict(
        F=[(3050, 600), (3390, 559), (3054, 975), (3393, 931)],
        L=[(2575, 523), (2741, 588), (2662, 740), (2579, 889), (2749, 959)],
    ),
]
HOLD = [(4, (1801, 244)), (5, (3020, 290))]


def coords(face, n, pitch):
    order = {
        1: [(0, 0)],
        3: [(-1, 1), (0, 0), (1, -1)],
        4: [(-1, 1), (1, 1), (-1, -1), (1, -1)],
        5: [(-1, 1), (1, 1), (0, 0), (-1, -1), (1, -1)],
        6: [(x, y) for y in (1, -1) for x in (-1, 0, 1)],
    }
    for u, v in order[n]:
        x, z = pitch * u, pitch * v
        if n == 6:
            x *= 1.196
            z *= 0.852
        yield {"F": (x, -0.5, z), "L": (-0.5, -x, z), "R": (0.5, x, z), "T": (x, z, 0.5)}[face]


def project(p, i, point):
    el, d, target, pitch = p[:4]
    x, y, yaw = p[4 + 3 * i : 7 + 3 * i]
    a, b, c = point
    x += a * np.cos(yaw) - b * np.sin(yaw)
    y += a * np.sin(yaw) + b * np.cos(yaw)
    z = LAYOUT[i][4] + 0.5 + c - target
    h = d + y * np.cos(el) - z * np.sin(el)
    scale = p[-1] / h
    return np.array([FRAME[0] / 2 + scale * x, FRAME[1] / 2 - scale * (y * np.sin(el) + z * np.cos(el))])


def errors(p):
    return np.array(
        [
            project(p, i, pos) - mark
            for i, obj in enumerate(OBSERVED)
            for side, marks in obj.items()
            for pos, mark in zip(coords(side, len(marks), p[3]), marks)
            if mark
        ]
    )


def fit():
    init = [0.25, 14, 0.87, 0.237]
    for _, x, y, yaw, _ in LAYOUT:
        init.extend([x, y, np.deg2rad(yaw)])
    init.append(14800)

    def residual(p):
        return np.r_[errors(p).ravel(), (p[-1] - 14800) / 370, (p[2] - 1.0) * 200, (p[9] - 0.10) * 12]

    solution = least_squares(residual, init, loss="soft_l1", f_scale=5)
    if not solution.success or not np.isfinite(solution.x).all():
        raise RuntimeError("Check the camera fit and marks")
    return solution.x


# The upper three sides are difficult to see in full. Only the marked
# limits (left, top, right, bottom on a 1350 px preview) enter the fit.
BOUNDS = np.array(
    [
        [270, 317, 624, 653],
        [682, 300, np.nan, np.nan],
        [868, np.nan, 1220, 722],
        [563, 407, 893, 754],
        [466, 60, 788, 378],
        [870, 74, 1237, 416],
    ]
)


def rounded_corners():
    signs = np.array(np.meshgrid(*[[-1.0, 1.0]] * 3)).reshape(3, -1).T
    angle = np.linspace(0, np.pi / 2, 5)
    co, si = np.cos(angle), np.sin(angle)
    octant = np.stack(
        [np.outer(co, co), np.outer(si, co), np.outer(np.ones_like(angle), si)], axis=-1
    ).reshape(-1, 3)
    return (signs[:, None, :] * (0.363 + 0.137 * octant[None, :, :])).reshape(-1, 3)


def project_many(p, indices, xyz):
    # The three dice supporting the upper layer share a common height.
    elevation, distance, target = p[:3]
    x, y, yaw = p[4:22].reshape(-1, 3)[indices].T
    heights = np.r_[1.0, 1.0, 1.0, 1.0 + p[24:27]][indices]
    widths = 1.0 + p[27:33][indices]
    a, b, c = xyz.T
    a, b = a * widths, b * widths
    x = x + a * np.cos(yaw) - b * np.sin(yaw)
    y = y + a * np.sin(yaw) + b * np.cos(yaw)
    z = (indices >= 4).astype(float) + 0.5 * heights + c * heights - target
    h = distance + y * np.cos(elevation) - z * np.sin(elevation)
    xy = (p[22] / h)[None, :] * np.array([x, -(y * np.sin(elevation) + z * np.cos(elevation))])
    co, si = np.cos(p[23]), np.sin(p[23])
    return np.array(FRAME)[None, :] * 0.5 + (np.array([[co, -si], [si, co]]) @ xy).T


def clearances(p):
    """Sample separating axes for pairs in the same layer, allowing rounded corners."""
    pose = p[4:22].reshape(-1, 3)
    angles = np.arange(64) * np.pi / 64
    axes = np.stack([np.cos(angles), np.sin(angles)], axis=1)
    local = pose[:, 2:3] - angles[None, :]
    radius = (0.363 * (np.abs(np.cos(local)) + np.abs(np.sin(local))) + 0.137) * (1 + p[27:33, None])
    return np.array(
        [
            np.max(abs(axes @ (pose[i, :2] - pose[j, :2])) - radius[i] - radius[j])
            for i, j in [*combinations(range(4), 2), (4, 5)]
        ]
    )


def solve():
    # Start with equal edges, then allow small manufacturing differences.
    # Parameters 0..22 are the initial camera, pitch and poses, followed by
    # roll, three height offsets, six width offsets and two shifts per marked face.
    faces, marks, rows = [], [], []
    for i, group in enumerate(OBSERVED):
        for side, observations in group.items():
            faces.append((i, side))
            for point, mark in zip(coords(side, len(observations), 1), observations):
                if mark is not None:
                    marks.append(mark)
                    rows.append([i, len(faces) - 1, *point])
    data = np.asarray(rows)
    indices, face_ids = data[:, :2].astype(int).T
    normal_axis = np.array([{"F": 1, "R": 0, "L": 0, "T": 2}[faces[j][1]] for j in face_ids])
    corners = rounded_corners()
    corner_ids = np.repeat(np.arange(6), len(corners))
    corner_points = np.tile(corners, (6, 1))

    def point_errors(p):
        pattern = data[:, 2:].copy()
        shifts = p[33:].reshape(-1, 2)
        for axis in range(3):
            mask = normal_axis == axis
            for dim, coord in enumerate(d for d in range(3) if d != axis):
                pattern[mask, coord] = pattern[mask, coord] * p[3] + shifts[face_ids[mask], dim]
        return project_many(p, indices, pattern) - marks

    def residual(p):
        pts = project_many(p, corner_ids, corner_points).reshape(6, len(corners), 2)
        bounds = np.hstack([pts.min(axis=1), pts.max(axis=1)]) * 1350 / FRAME[0]
        return np.r_[
            point_errors(p).ravel(),
            (p[22] - 14800) / 370,
            (p[2] - 1.0) * 200,
            (p[9] - 0.10) * 12,
            p[23] / 0.0008,
            p[24:27] / 0.003,
            p[27:33] / 0.00185,
            p[33:] / 0.00135,
            2.55 * (bounds - BOUNDS)[np.isfinite(BOUNDS)],
            np.minimum(0, clearances(p) - 0.002) * 2500,
        ]

    result = least_squares(residual, np.r_[fit(), np.zeros(10 + 2 * len(faces))], x_scale="jac")
    p = result.x
    if not result.success or not np.isfinite(p).all() or np.min(clearances(p)) < 0:
        raise ValueError("Invalid camera fit or overlapping dice")
    check, parts = [], []
    for i, mark in HOLD:
        predicted = project_many(p, np.array([i]), np.array([[0.0, 0.0, 0.5]]))[0]
        check.append(
            dict(
                name=LAYOUT[i][0],
                observed=mark,
                predicted=predicted.tolist(),
                error_px=float(np.linalg.norm(predicted - mark)),
            )
        )
    for i, (name, _, _, _, layer) in enumerate(LAYOUT):
        offsets = {
            face: p[33 + 2 * j : 35 + 2 * j].tolist() for j, (die, face) in enumerate(faces) if i == die
        }
        parts.append(
            dict(
                name=name,
                x=p[4 + 3 * i],
                y=p[5 + 3 * i],
                yaw=p[6 + 3 * i],
                layer=layer,
                width=1.0 + p[27 + i],
                height=1.0 if i < 3 else 1.0 + p[24 + i - 3],
                offsets=offsets,
            )
        )
    return dict(
        frame=FRAME,
        fit_points=len(marks),
        edge_mm_assumed=16,
        mean_px=float(np.linalg.norm(point_errors(p), axis=1).mean()),
        held_out=check,
        camera=dict(elevation=p[0], distance=p[1], target=p[2], focal_px=p[22], roll=p[23]),
        pitch=p[3],
        parts=parts,
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", required=True, type=Path)
    path = ap.parse_args().out
    document = json.dumps(solve(), indent=2, allow_nan=False)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        print(document, file=stream)
    print(path)
