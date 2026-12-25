"""Level a solved part and find candidate planes from genuinely multi-view tracks."""
import argparse
import json
import hashlib
import math
from pathlib import Path

import numpy as np

from build_scene import require
from fit_point import fit


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def write(path, data):
    with Path(path).open('x', encoding='utf8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)


def scalar(x):
    return type(x) in (int, float) and math.isfinite(x)


def validate_camera(motion, spec):
    size = spec.get('size')
    require(isinstance(size, list) and len(size) == 2 and all(type(k) is int and k > 0 for k in size),
            'size must be [width, height]')
    w, h = size
    ref = spec.get('ref_width', 960)
    require(scalar(ref) and ref > 0, 'Invalid focal reference width')
    require(isinstance(motion, list) and any(p is not None for p in motion), 'No registered poses')
    for i, p in enumerate(motion):
        if p is None:
            continue
        require(isinstance(p, list) and len(p) == 3 and scalar(p[2]) and p[2] > 0,
                f'Invalid pose or focal length at {i}')
        c, r = (np.asarray(v, float) for v in p[:2])
        require(c.shape == (3,) and np.isfinite(c).all() and r.shape == (3, 3) and
                np.isfinite(r).all() and np.allclose(r.T @ r, np.eye(3), atol=.001) and
                np.linalg.det(r) > .999, f'Invalid camera convention at {i}')
    held = spec.get('holdout', [])
    require(isinstance(held, list) and all(type(i) is int and 0 <= i < len(motion)
            and motion[i] is not None for i in held) and len(set(held)) == len(held),
            'Holdout must contain distinct registered frames')
    return w, h, ref, set(held)


def pose_id(motion):
    raw = json.dumps(motion, separators=(',', ':'), allow_nan=False).encode('utf8')
    return hashlib.sha256(raw).hexdigest()


def exposure(pose):
    center, axes, focal = pose
    return tuple(center), tuple(map(tuple, axes)), focal


def training(marks, motion, spec):
    """Reserve whole frames, including when the supplied track contains held-out observations."""
    w, h = spec['size']
    held = set(spec['holdout'])
    reserved = {exposure(motion[i]) for i in held}
    seen, used, result = set(), set(), []
    require(isinstance(marks, list), 'Expected a list of observations')
    for m in marks:
        require(isinstance(m, list) and len(m) == 3, 'Expected [frame, x, y]')
        i, u, v = m
        require(type(i) is int and 0 <= i < len(motion) and motion[i] is not None and i not in seen
                and scalar(u) and scalar(v) and 0 <= u < w and 0 <= v < h,
                f'Duplicate, invalid or unregistered mark at {i}')
        seen.add(i)
        key = exposure(motion[i])
        if key not in reserved and key not in used:
            used.add(key)
            result.append(m)
    return result


def level(motion, basis):
    """Three floor features supply the origin, positive X and positive Y half-plane."""
    w, h, ref, _ = validate_camera(motion, basis)
    distance = basis.get('x_metres')
    require(scalar(distance) and distance > 0, 'Supply a measured x_metres')
    report, coords = {}, []
    for key in ('origin', 'x', 'floor'):
        samples = training(basis[key], motion, basis)
        require(len(samples) >= 3, f'Need three non-holdout observations for {key}')
        result = fit(motion, samples, (w, h), ref)
        require(not result['warnings'], f"Check {key}: {result['warnings']}")
        coords.append(np.asarray(result['fitted']['xyz']))
        report[key] = result
    o, a, b = coords
    dx, dy = a-o, b-o
    nx, ny = np.linalg.norm(dx), np.linalg.norm(dy)
    require(min(nx, ny) > 1.e-7, 'Coincident floor landmarks')
    ex = dx/nx
    normal = np.cross(ex, dy/ny)
    require(np.linalg.norm(normal) > .12, 'Floor landmarks are nearly collinear')
    ez = normal/np.linalg.norm(normal)
    axes = np.stack([ex, np.cross(ez, ex), ez])
    s = distance/nx
    def transform(c):
        return ((np.array(c)-o) @ axes.T)*s
    aligned = [None if p is None else
               [transform(p[0]).tolist(), (axes @ p[1]).tolist(), p[2]] for p in motion]
    require(np.median([p[0][2] for p in aligned if p]) > 0,
            'Cameras below floor. Check floor marks and +Y half-plane')
    return aligned, dict(metres_per_unit=s, origin=o.tolist(), axes=axes.tolist(), fits=report)


def triangulate(motion, tracks, spec, max_error=2.5, min_angle=1.5):
    """Intersect unit rays by least squares. Do not reuse bundle XYZ fitted to reserve views."""
    w, h, ref, _ = validate_camera(motion, spec)
    require(scalar(max_error) and max_error > 0 and scalar(min_angle) and 0 < min_angle < 90,
            'Check track thresholds')
    valid, stats = [], dict(short=0, weak=0, behind=0, inconsistent=0)
    for marks in tracks:
        train = training(marks, motion, spec)
        if len(train) < 3:
            stats['short'] += 1
            continue
        c, r, f = [np.asarray(v, float) for v in zip(*(motion[i] for i, _, _ in train))]
        f *= w/ref
        xy = np.asarray(train)[:, 1:]-[w/2, h/2]
        local = np.column_stack([xy/f[:, None], np.ones(len(train))])
        rays = np.einsum('nij,nj->ni', r, local)
        rays /= np.linalg.norm(rays, axis=1, keepdims=True)
        # A track from an almost fixed camera cannot support reliable geometry.
        if np.max(np.linalg.norm(np.cross(rays, rays[0]), axis=1)) < math.sin(math.radians(min_angle)):
            stats['weak'] += 1
            continue
        planes = np.eye(3)-rays[:, :, None]*rays[:, None, :]
        x, _, rank, _ = np.linalg.lstsq(planes.sum(axis=0), np.einsum('nij,nj->i', planes, c), rcond=1.e-9)
        xyz = np.einsum('ni,nij->nj', x-c, r)
        if rank < 3 or np.min(xyz[:, 2]) <= 1.e-7:
            stats['behind'] += 1
            continue
        error = np.linalg.norm(xyz[:, :2]*f[:, None]/xyz[:, 2:]-xy, axis=1)
        if error.max() > max_error:
            stats['inconsistent'] += 1
            continue
        valid.append(x)
    return np.array(valid, float).reshape(-1, 3), stats


def planes(xyz, tolerance=.025, minimum=24, count=10, seed=0):
    """Deterministic RANSAC proposals, refined by orthogonal distances. No inferred solids."""
    points = np.asarray(xyz, float)
    require(points.ndim == 2 and points.shape[1] == 3 and np.isfinite(points).all(),
            'Expected finite Nx3 points')
    require(scalar(tolerance) and tolerance > 0 and type(minimum) is int and minimum >= 6
            and type(count) is int and 1 <= count <= 100, 'Invalid plane search limits')
    pts = np.unique(points, axis=0)
    rng = np.random.default_rng(seed)
    result = []
    for i in range(count):
        if len(pts) < minimum:
            break
        best, score = None, minimum-1
        pool = pts if len(pts) <= 6000 else pts[rng.choice(len(pts), 6000, replace=False)]
        # Rank hypotheses cheaply and evaluate their support on the full set.
        sample = pool[rng.integers(len(pool), size=(512, 3))]
        normals = np.cross(sample[:, 1]-sample[:, 0], sample[:, 2]-sample[:, 0])
        n = np.linalg.norm(normals, axis=1)
        normals /= np.maximum(n[:, None], 1.e-12)
        offsets = (normals*sample[:, 0]).sum(axis=1)
        hits = np.zeros(len(n))
        for k in range(0, len(n), 32):
            distances = np.einsum('ni,ji->nj', pool, normals[k:k+32])-offsets[k:k+32]
            hits[k:k+32] = np.sum(np.abs(distances) <= tolerance, axis=0)
        hits[n < tolerance**2] = 0
        for j in np.argsort(-hits, kind='stable')[:12]:
            if not hits[j]:
                break
            mask = np.abs(pts @ normals[j]-offsets[j]) <= tolerance
            if mask.sum() > score:
                score, best = mask.sum(), mask
        if best is None:
            break
        for _ in range(3):
            cloud = pts[best]
            centroid = cloud.mean(axis=0)
            _, _, vt = np.linalg.svd(cloud-centroid, full_matrices=False)
            normal = vt[-1].copy()
            if normal[np.argmax(abs(normal))] < 0:
                normal *= -1
            dist = (pts-centroid) @ normal
            best = abs(dist) <= tolerance
            if best.sum() < minimum:
                break
        if best.sum() < minimum:
            break
        cloud = pts[best]
        uv = (cloud-centroid) @ vt[:2].T
        spread = np.percentile(uv, 98, axis=0)-np.percentile(uv, 2, axis=0)
        # A single line of points cannot define a wall or slab.
        if min(spread) > 5*tolerance:
            nz = abs(normal[2])
            kind = 'horizontal' if nz >= math.cos(math.radians(8)) else (
                'vertical' if nz <= math.sin(math.radians(8)) else 'inclined')
            result.append(dict(id=len(result), kind=kind, normal=normal.tolist(),
                               d_m=float(-normal @ centroid), center=centroid.tolist(),
                               support=int(best.sum()), extents_m=spread.tolist(),
                               rmse_m=float(np.sqrt(np.mean(dist[best]**2))),
                               bounds_m=np.percentile(cloud, [2, 98], axis=0).tolist()))
        pts = pts[~best]
    return result


def unique_observations(track, limit=2.0, stats=None):
    """Resolve multiple COLMAP keypoints per view in native solve pixels, never as extra rays."""
    by_frame = {}
    for k, x, y in track:
        by_frame.setdefault(k, []).append((x, y))
    for k, samples in sorted(by_frame.items()):
        if len(samples) == 1:
            yield [k, *samples[0]]
            continue
        points = np.asarray(samples, float)
        # Conservative diameter bound. Disagreement removes the view, not the whole track.
        ambiguous = np.linalg.norm(np.ptp(points, axis=0)) > limit
        if stats is not None:
            key = 'ambiguous_views' if ambiguous else 'merged_views'
            stats[key] = stats.get(key, 0) + 1
        if not ambiguous:
            yield [k, *np.median(points, axis=0).tolist()]


def colmap_tracks(solve, part, size, stats=None):
    import pycolmap
    model = pycolmap.Reconstruction(str(solve/'sparse'/str(part)))
    for p in model.points3D.values():
        track = []
        for obs in p.track.elements:
            im = model.images[obs.image_id]
            xy = im.points2D[obs.point2D_idx].xy
            u, v = xy
            track.append([int(Path(im.name).stem[1:]), float(u), float(v)])
        scale = np.asarray(size)/[im.camera.width, im.camera.height] if track else None
        yield [[i, float(x*scale[0]), float(y*scale[1])] for i, x, y in unique_observations(track, stats=stats)]


def survey(motion, basis, tracks, tolerance=.025, minimum=24):
    aligned, transform = level(motion, basis)
    points, rejected = triangulate(aligned, tracks, basis)
    proposals = planes(points, tolerance, minimum)
    report = dict(transform=transform, pose_id=pose_id(aligned), size=basis['size'], ref_width=basis.get('ref_width', 960),
                  holdout=basis['holdout'], accepted=len(points), rejected=rejected,
                  tolerance_m=tolerance, candidates=proposals,
                  scope='Planes only. Bounds describe observed support, not walls or openings.')
    return aligned, report


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('solve', type=Path)
    ap.add_argument('basis', type=Path, help='Three floor tracks, known X baseline and reserve frames')
    ap.add_argument('--part', type=int, required=True)
    ap.add_argument('--tolerance', type=float, default=.025, help='Plane tolerance in metres')
    ap.add_argument('--minimum', type=int, default=24, help='Minimum 3D tracks per proposal')
    ap.add_argument('--out', type=Path, required=True)
    a = ap.parse_args()
    require(not a.out.exists(), 'Use a fresh output')
    meta, basis = read(a.solve/'report.json'), read(a.basis)
    name = f'part_{a.part}'
    part = next((p for p in meta['parts'] if p['folder'] == name), None)
    require(part is not None, 'Choose a single registered part')
    motion = read(a.solve/name/'keyposes.json')
    require([k for k, p in enumerate(motion) if p] == sorted(part['registered']),
            'Registration mismatch')
    w, h, ref, held = validate_camera(motion, basis)
    iw, ih = meta['keyframe_size']
    require(w*ih == iw*h and ref == meta['reference_width'] and held,
            'Use matching aspect and focal basis, with registered reserve views')
    stats = dict(merged_views=0, ambiguous_views=0)
    aligned, report = survey(motion, basis, colmap_tracks(a.solve, a.part, [w, h], stats),
                             a.tolerance, a.minimum)
    a.out.mkdir(parents=True, exist_ok=False)
    write(a.out/'motion.json', aligned)
    write(a.out/'survey.json', dict(report, part=name, observations=stats))
    print(len(report['candidates']), 'plane candidates from', report['accepted'], 'tracks')
    return 0 if report['candidates'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
