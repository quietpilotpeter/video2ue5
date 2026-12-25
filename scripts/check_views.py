"""Test sight lines and simple solid contacts in a solved blockout. Uses NumPy only."""
import argparse
import json
from pathlib import Path
import numpy as np


def vec(raw, shape):
    a = np.asarray(raw, dtype=float)
    if a.shape != shape or not np.isfinite(a).all():
        raise ValueError(f"expected finite numbers with shape {shape}, got {raw}")
    return a


def box(raw):
    lo, hi = vec(raw, (2, 3))
    if np.any(lo >= hi):
        raise ValueError("each solid needs a minimum and a larger maximum on every axis")
    return lo, hi


def hit(origin, endpoint, bounds):
    """Closed, world-aligned solid against the open camera-to-target segment."""
    lo, hi = bounds
    delta = endpoint - origin
    t0, t1 = 0., 1.
    for i in range(3):
        if abs(delta[i]) <= 1e-12:
            if origin[i] < lo[i] or origin[i] > hi[i]:
                return None
        else:
            a, b = sorted(((lo[i]-origin[i])/delta[i], (hi[i]-origin[i])/delta[i]))
            t0, t1 = max(t0, a), min(t1, b)
            if t0 > t1:
                return None
    return float(t0) if t0 < 1.-1e-8 and t1 > 1e-8 else None


def check(motion, spec):
    width, height = vec(spec['size'], (2,))
    center = vec(spec.get('center', [width/2, height/2]), (2,))
    ref = float(spec.get('ref_width', 960))
    if not np.isfinite(ref) or min(width, height, ref) <= 0:
        raise ValueError("invalid image size or focal reference")
    boxes = {key: box(item) for key, item in spec.get('solids', {}).items()}
    rows, gaps = [], []
    for target in spec.get('targets', []):
        p = vec(target['xyz'], (3,))
        names = target.get('blockers', list(boxes))
        if not target['views']:
            raise ValueError("missing views")
        for v in target['views']:
            i = v['frame']
            if type(i) is not int or not 0 <= i < len(motion) or motion[i] is None:
                raise ValueError(f"invalid pose {i}")
            c, r, f = motion[i]
            c = vec(c, (3,))
            r = vec(r, (3,3))
            if not np.allclose(r.T @ r, np.eye(3), atol=.001) or np.linalg.det(r) < .999:
                raise ValueError(f"invalid orientation at {i}")
            if not np.isfinite(f) or f <= 0:
                raise ValueError(f"invalid focal length at {i}")
            local = (p-c) @ r
            uv = center + f * width/ref * local[:2]/local[2] if local[2] > 0 else None
            inside = uv is not None and bool(np.all(uv >= 0) and np.all(uv < [width,height]))
            blocks = sorted((t,n) for n in names if (t := hit(c,p,boxes[n])) is not None)
            status = 'outside' if not inside else ('blocked' if blocks else 'clear')
            expected = v.get('expect','clear')
            if expected not in ('clear','blocked','outside'):
                raise ValueError(f"unknown view expectation {expected}")
            ok = status == expected
            row = dict(target=target['name'], frame=i, expected=expected, observed=status,
                       projected_px=None if uv is None else uv.round(3).tolist(),
                       distance=float(np.linalg.norm(p-c)), blockers=[n for t,n in blocks])
            if 'uv' in v:
                if uv is None or expected != 'clear':
                    raise ValueError("image marks require a projected, expected-clear point")
                mark = vec(v['uv'], (2,))
                if np.any(mark < 0) or np.any(mark >= [width,height]):
                    raise ValueError(f"mark outside canvas at {i}")
                error = float(np.linalg.norm(uv-mark))
                row['error_px'] = error
                tol = v.get('tolerance_px', target.get('tolerance_px'))
                if tol is not None:
                    if not np.isfinite(tol) or tol < 0:
                        raise ValueError("invalid pixel tolerance")
                    ok = ok and error <= tol
            rows.append(dict(**row, ok=bool(ok)))
    for pair in spec.get('pairs', []):
        a, b = pair['solids']
        alo, ahi = boxes[a]
        blo, bhi = boxes[b]
        gap = np.maximum(blo-ahi, alo-bhi)
        # Negative on every axis means penetration, zero means contact.
        value = float(gap.max())
        lo, hi = pair.get('min', 0.), pair.get('max')
        if not np.isfinite(lo) or (hi is not None and (not np.isfinite(hi) or hi < lo)):
            raise ValueError("invalid clearance limit")
        gaps.append(dict(solids=[a,b], gap_xyz=gap.round(8).tolist(), max_axis_gap=value,
                         ok=bool(value >= lo-1e-9 and (hi is None or value <= hi+1e-9))))
    if not rows and not gaps:
        raise ValueError("no views or pairs to check")
    return dict(views=rows, contacts=gaps, ok=all(r['ok'] for r in rows+gaps))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('motion',type=Path)
    parser.add_argument('spec',type=Path)
    args = parser.parse_args()
    result = check(*(json.loads(p.read_text(encoding='utf-8-sig')) for p in (args.motion, args.spec)))
    print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
    raise SystemExit(0 if result['ok'] else 1)
