"""Flag mesh islands without a geometric path to a support. This is not a physics simulation."""
from collections import Counter, deque
from functools import cached_property
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from closeup_mesh import arguments, load, mesh, pieces, save


class Surface:
    def __init__(self, name, index, v, f):
        self.key = f"{name}#{index}"
        self.v, self.f = v, f
        self.lo, self.hi = v.min(axis=0), v.max(axis=0)
        self.center = (self.hi + self.lo) / 2
        self.radius = float(np.linalg.norm(self.hi-self.lo)) / 2

    @cached_property
    def tree(self):
        from mathutils.bvhtree import BVHTree
        return BVHTree.FromPolygons(self.v.tolist(), self.f.tolist(), all_triangles=True)

    def near_box(self, other, tol):
        return (np.all(self.lo <= other.hi + tol) and np.all(other.lo <= self.hi + tol))

    def linked(self, other, tol):
        if not self.near_box(other, tol):
            return False
        if self.tree.overlap(other.tree):
            return True
        for a, b in ((self, other), (other, self)):
            for v in a.v:
                d = b.tree.find_nearest(v, tol + 1e-6)[3]
                if d is not None and d <= tol:
                    return True
        return False


def support_check(part, bases, tol, height):
    best = float("inf")
    overlaps = []
    source = None
    for base in bases:
        if part.near_box(base, 0) and part.tree.overlap(base.tree):
            overlaps.append(base.key)
            best, source = 0., base.key
        elif best > 0:
            # Check both directions near the boundary, including a small support
            # touching the middle of a large flat face without a nearby corner.
            d = min(base.tree.find_nearest(v)[3] for v in part.v)
            if d > tol and part.near_box(base, tol):
                d = min(d, min(part.tree.find_nearest(v)[3] for v in base.v))
            if d < best:
                best, source = float(d), base.key
    row = dict(id=part.key, center_mm=part.center.round(5).tolist(),
               support_gap_upper_mm=round(best, 6), overlap=overlaps,
               via=source if best <= tol else None)
    if height:
        z0 = max(b.hi[2] for b in bases) + 1.0
        gaps = []
        for x, y, z in part.v:
            hits = [b.tree.ray_cast((x, y, z0), (0, 0, -1))[0] for b in bases]
            top = max((pt.z for pt in hits if pt is not None), default=None)
            if top is not None:
                gaps.append(z - top)
        row["min_z_clearance_mm"] = round(float(min(gaps)), 6) if gaps else None
    return row


def check(parts, bases, tol, height):
    from mathutils.kdtree import KDTree
    rows = [support_check(p, bases, tol, height) for p in parts]
    seen = {i for i, row in enumerate(rows) if row["via"] is not None}
    for i in seen:
        rows[i]["status"] = "direct"
    todo = deque(sorted(seen))
    index = KDTree(len(parts))
    for i, p in enumerate(parts):
        index.insert(p.center, i)
    index.balance()
    max_radius = max(p.radius for p in parts)
    while todo:
        i = todo.popleft()
        p = parts[i]
        for _, j, _ in index.find_range(p.center, p.radius + max_radius + tol + 1e-5):
            if j not in seen and p.linked(parts[j], tol):
                rows[j].update(status="linked", via=p.key)
                seen.add(j)
                todo.append(j)
    for row in rows:
        row.setdefault("status", "unconfirmed")
    return rows


def main():
    a = arguments(__doc__, contacts=True)
    scene, graph, report = load(a)
    bases = [Surface(name, "base", *mesh(name, scene, graph, a.scale)) for name in a.support]
    parts = [Surface(name, i, v, f) for name in a.objects
             for i,v,f in pieces(*mesh(name, scene, graph, a.scale))]
    rows = check(parts, bases, a.tolerance_mm, a.height_check)
    counts = Counter(row["status"] for row in rows)
    report.update(supports=a.support, tolerance_mm=a.tolerance_mm, counts=counts,
                  unconfirmed=[r["id"] for r in rows if r["status"] == "unconfirmed"], parts=rows)
    print("Geometric links:", dict(counts))
    save(a, report)
    if a.fail_on_unconfirmed and report["unconfirmed"]:
        raise ValueError("No confirmed support path for " + ", ".join(report["unconfirmed"]))


if __name__ == "__main__":
    main()
