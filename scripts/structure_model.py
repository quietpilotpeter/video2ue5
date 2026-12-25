"""Make and check a metric blockout. Coordinates are Blender XYZ, Z up, in metres."""
from collections import Counter, defaultdict
import math
import re

import numpy as np

from build_scene import require
from check_views import hit
from survey_structure import scalar


def name(v):
    require(isinstance(v, str) and re.fullmatch('[A-Za-z][A-Za-z0-9_]{0,36}', v),
            f'Invalid structure name {v!r}')
    return v


def vector(v, n=3):
    require(isinstance(v, list) and len(v) == n and all(scalar(x) for x in v),
            f'Expected {n} finite numbers')
    return np.asarray(v, float)


def interval(v):
    lo, hi = vector(v, 2)
    require(lo < hi, 'Expected an increasing interval')
    return lo, hi


def pose(box):
    """Axes in columns. Only vertical-axis box rotations are emitted."""
    a = math.radians(box['rot'][2])
    c, s = math.cos(a), math.sin(a)
    return np.array(box['p']), np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]]), np.array(box['size'])/2


def overlap(a, b):
    """Positive signed minimum overlap along separating axes of two upright boxes."""
    ca, ra, ha = pose(a)
    cb, rb, hb = pose(b)
    axes = np.vstack([ra.T, rb.T[:2]])
    return float(np.min(abs(axes @ ra) @ ha + abs(axes @ rb) @ hb - abs(axes @ (cb-ca))))


def crossing(p, q, box, margin=0.):
    c, r, h = pose(box)
    return hit((p-c) @ r, (q-c) @ r, (-h-margin, h+margin))


def cylinder_hit(p, q, a, b, radius):
    """Intersect an open sight line with a closed finite cylinder, including end caps."""
    axis = b-a
    length = np.linalg.norm(axis)
    axis = axis/length
    d, v = q-p, p-a
    slope, z = d @ axis, v @ axis
    lo, hi = 0., 1.
    if abs(slope) < 1.e-12:
        if not 0 <= z <= length:
            return None
    else:
        t, u = sorted((-z/slope, (length-z)/slope))
        lo, hi = max(t, lo), min(u, hi)
    d, v = d-axis*slope, v-axis*z
    aa, bb, cc = d @ d, v @ d, v @ v-radius**2
    if aa < 1.e-12:
        if cc > 0:
            return None
    else:
        disc = bb*bb-aa*cc
        if disc < 0:
            return None
        root = math.sqrt(disc)
        lo = max(lo, (-bb-root)/aa)
        hi = min(hi, (-bb+root)/aa)
    return float(lo) if lo <= hi and lo < 1.-1.e-8 and hi > 1.e-8 else None


def model(spec, nodes):
    objects, openings, cylinders, checks = [], [], {}, []
    def fields(row, required, optional=()):
        require(isinstance(row, dict) and set(required) <= set(row) <= set(required).union(optional),
                f'Expected keys {required} with optional {optional}')
    labels = set()
    def reserve(key):
        name(key)
        require(key.lower() not in labels, f'Duplicate name {key}')
        labels.add(key.lower())
        return key

    def point(key):
        require(key in nodes, f'Unknown anchor {key}')
        return np.asarray(nodes[key], float)

    def box(key, center, size, yaw, rgb, void=False):
        require(min(size) > 1.e-6 and scalar(yaw), f'Invalid size or yaw on {key}')
        shape = dict(name=key, shape='box', size=list(map(float, size)), p=list(map(float, center)),
                     rot=[0., 0., float(yaw)], rgb=rgb)
        (openings if void else objects).append(shape)

    envelopes = {}
    for wall in spec.get('walls', []):
        fields(wall, ("name", "a", "b", "z", "thickness"), ("openings",))
        k = reserve(wall['name'])
        start, end = point(wall['a'])[:2], point(wall['b'])[:2]
        z0, z1 = interval(wall['z'])
        length, th = np.linalg.norm(end-start), wall['thickness']
        require(length > .001 and scalar(th) and th > 0, f'Degenerate wall {k}')
        u = (end-start)/length
        yaw = math.degrees(math.atan2(u[1], u[0]))
        panels = []
        def panel(left, right, bottom, top, cut=None):
            if min(right-left, top-bottom) < 1.e-7:
                return
            if not cut:
                panels.append((left, right, bottom, top))
            mid = np.r_[start+u*(left+right)/2, (bottom+top)/2]
            box(cut or f'{k}_{len(objects)}', mid, [right-left, th, top-bottom], yaw, 'B6C4C9', bool(cut))
        at = 0.
        for opening in wall.get('openings', []):
            if 'jambs' in opening:
                fields(opening, ('name', 'jambs', 'max_offset_m'))
                require(len(opening['jambs']) == 2, 'Give lower A and upper B jamb anchors')
                bottom, top = map(point, opening['jambs'])
                offset = opening['max_offset_m']
                require(scalar(offset) and offset >= 0 and
                        all(abs((p[:2]-start) @ [-u[1], u[0]]) <= offset for p in (bottom, top)),
                        'Jamb not on the measured wall')
                a, b = interval([float((p[:2]-start) @ u) for p in (bottom, top)])
                low, high = interval([float(bottom[2]), float(top[2])])
            else:
                fields(opening, ('name', 'along', 'z'))
                a, b = interval(opening['along'])
                low, high = interval(opening['z'])
            portal = reserve(opening['name'])
            require(at <= a < b <= length+1.e-7 and z0 <= low < high <= z1,
                    f'Overlapping, unsorted or out-of-bounds opening {portal}')
            panel(at, a, z0, z1)
            panel(a, b, z0, low)
            panel(a, b, high, z1)
            require(min(b-a, high-low) > 1.e-6, 'Degenerate opening')
            panel(a, b, low, high, portal)
            openings[-1]['wall'] = k
            at = b
        panel(at, length, z0, z1)
        # Measure the pieces that survived cutting, without treating the void as a wall.
        require(panels, 'No solid wall remains for '+k)
        lo, hi = np.min(panels, axis=0), np.max(panels, axis=0)
        envelopes[k] = dict(p=np.r_[start+u*(lo[0]+hi[1])/2, (lo[2]+hi[3])/2],
                            size=np.array([hi[1]-lo[0], th, hi[3]-lo[2]]), rot=[0,0,yaw])
    for solid in spec.get('boxes', []):
        fields(solid, ("name", "anchor", "size"), ("offset", "yaw"))
        mid = point(solid['anchor'])+vector(solid.get('offset', [0, 0, 0]))
        box(reserve(solid['name']), mid, vector(solid['size']), solid.get('yaw', 0.), '849DA8')
    for route in spec.get('routes', []):
        fields(route, ("name", "degree", "diameter", "edges"))
        k = reserve(route['name'])
        degree = route['degree']
        require(isinstance(degree, dict) and len(degree) >= 2 and all(
            n in nodes and type(d) is int and d >= 1 for n, d in degree.items()),
            f'Expected named nodes and positive port counts for {k}')
        diameter = route['diameter']
        require(scalar(diameter) and diameter > 0, f'Invalid diameter for {k}')
        graph, counts = defaultdict(set), Counter()
        for j, pair in enumerate(route['edges']):
            require(isinstance(pair, list) and len(pair) == 2 and all(n in degree for n in pair),
                    f'Undeclared route node on {k}')
            a, b = pair
            require(a != b and b not in graph[a], f'Duplicate or self connection on {k}')
            graph[a].add(b)
            graph[b].add(a)
            counts.update(pair)
            p, q = point(a), point(b)
            x, y, z = q-p
            length = float(np.linalg.norm(q-p))
            require(length > 1.e-5, f'Zero length pipe on {k}')
            tilt = math.degrees(math.atan2(math.hypot(x, y), z))
            yaw = math.degrees(math.atan2(x, -y)) if x or y else 0.
            label = f'{k}_{j}'
            objects.append(dict(name=label, shape='cylinder', rgb='C88D59', p=((p+q)/2).tolist(),
                                rot=[tilt, 0., yaw], size=[diameter, diameter, length]))
            cylinders[label] = (p, q, diameter/2)
        pending, seen = [next(iter(degree))], set()
        while pending:
            n = pending.pop()
            if n not in seen:
                seen.add(n)
                pending.extend(graph[n]-seen)
        wrong = {n: [d, counts[n]] for n, d in degree.items() if counts[n] != d}
        checks.append(dict(kind='route', name=k, wrong_degree=wrong, disconnected=sorted(set(degree)-seen),
                           ok=not wrong and len(seen) == len(degree)))
    boxes = {b['name']: b for b in objects if b['shape'] == 'box'}
    for cut in openings:
        blocked = [k for k, b in boxes.items() if overlap(cut, b) > 1.e-6]
        # A square expansion is conservative at aperture corners. Show these for review.
        pipes = [k for k, (a, b, r) in cylinders.items() if crossing(a, b, cut, r) is not None]
        checks.append(dict(kind='opening', name=cut['name'], solids=blocked, possible_pipes=pipes,
                           ok=not blocked and not pipes))
    for pair in spec.get('contacts', []):
        fields(pair, ("objects", "gap_m"))
        a, b = pair['objects']
        require(a in boxes and b in boxes and a != b, 'Contacts require two different generated box names')
        low, high = interval(pair['gap_m'])
        gap = -overlap(boxes[a], boxes[b])
        checks.append(dict(kind='contact', name=a+'/'+b, gap_m=gap, ok=bool(low-1.e-8 <= gap <= high+1.e-8)))
    require(objects, 'Define at least one wall, box or route')
    return objects, boxes, cylinders, openings, checks, envelopes
