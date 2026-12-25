"""Compare a generated blockout to a separate, source-first inventory in the same frame."""
import hashlib
import json
import math
import numpy as np

from build_scene import require
from structure_model import pose, name, vector
from survey_structure import scalar


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, allow_nan=False,
                                    separators=(',', ':')).encode()).hexdigest()


def corners(box, face):
    """Actual aperture at the nominated wall depth. Bottom along A→B, then top in reverse."""
    center, axes, half = pose(box)
    return center + (np.array([[-1, face, -1], [1, face, -1], [1, face, 1], [-1, face, 1]]) * half) @ axes.T


def edges(rows):
    require(isinstance(rows, list) and rows, 'Supply reference links')
    result = set()
    for link in rows:
        require(isinstance(link, list) and len(link) == 2, 'Expected a node pair')
        a, b = sorted(map(name, link))
        require(a != b and (a, b) not in result, 'Duplicate or self connection in evidence')
        result.add((a, b))
    return result


def inventory(spec, nodes, openings, boxes, evidence, camera, checks, warnings):
    """Reference facts never participate in fitting. Empty evidence cannot certify completeness."""
    if evidence is None:
        warnings.append('No independent inventory. Counts, connections and opening dimensions unverified.')
        return None
    fields = {'source', 'holdout', 'walls', 'boxes', 'openings', 'routes'}
    require(isinstance(evidence, dict) and fields <= evidence.keys() <= fields | {'positions', 'bounds', 'diameters', 'visibility', 'tolerance_px', 'anchor_marks'},
            'Expected source, holdout and independent walls, boxes, openings, routes')
    require(isinstance(evidence['source'], str) and evidence['source'].strip(), 'Identify the reference')
    held = set(spec['holdout'])
    require(held and sorted(held) == sorted(evidence['holdout']) and
            all(type(k) is int for k in evidence['holdout']), 'Use the reserved views from the inventory')
    tol = evidence.get('tolerance_px', spec['tolerance_px'])
    require(scalar(tol) and tol >= 0, 'Invalid reference tolerance')
    tol = min(tol, spec['tolerance_px'])
    portals = {cut['name']: cut for cut in openings}
    routes = {r['name']: r for r in spec.get('routes', [])}
    for group in ('walls', 'boxes', 'routes', 'openings'):
        expected = evidence[group]
        require(isinstance(expected, dict if group in ('routes', 'openings') else list),
                'Invalid inventory for '+group)
        ids = set(map(name, expected))
        require(len(ids) == len(expected), 'Duplicate inventory entry')
        actual = set(portals) if group == 'openings' else {r['name'] for r in spec.get(group, [])}
        checks.append(dict(kind='inventory', name=group, missing=sorted(ids-actual), extra=sorted(actual-ids),
                           expected_count=len(ids), built_count=len(actual), ok=ids == actual))
    for key, links in evidence['routes'].items():
        expected = edges(links)
        if key in routes:
            got = {tuple(sorted(pair)) for pair in routes[key]['edges']}
            checks.append(dict(kind='topology', name=key, missing=sorted(expected-got),
                               extra=sorted(got-expected), ok=expected == got))
    for key, item in evidence.get('diameters', {}).items():
        require(key in evidence['routes'] and set(item) == {'diameter_m', 'tolerance_m'} and
                all(scalar(v) for v in item.values()) and item['diameter_m'] > 0 and item['tolerance_m'] >= 0,
                'Check reference diameter and tolerance')
        if key in routes:
            delta = abs(routes[key]['diameter'] - item['diameter_m'])
            checks.append(dict(kind='diameter', name=key, error_m=delta, ok=delta <= item['tolerance_m']+1.e-7))
    for key, item in evidence.get('positions', {}).items():
        pos = vector(item['xyz'])
        require(scalar(item['tolerance_m']) and item['tolerance_m'] >= 0, 'Invalid positional tolerance')
        err = math.dist(nodes[key], pos) if key in nodes else None
        checks.append(dict(kind='position', name=key, error_m=err, ok=err is not None and err <= item['tolerance_m']))
    for key, ref in evidence.get('bounds', {}).items():
        require(set(ref) == {'center_m','size_m','yaw','tolerance_m','tolerance_deg'} and
                all(scalar(ref[a]) for a in ('tolerance_m','yaw','tolerance_deg')) and
                min(ref['tolerance_m'],ref['tolerance_deg']) >= 0, 'Check solid reference')
        target, size = vector(ref['center_m']), vector(ref['size_m'])
        require(min(size) > 0, 'Expected positive reference extents')
        if key not in boxes:
            checks.append(dict(kind='bounds',name=key,missing=[key],ok=False))
            continue
        built = boxes[key]
        delta = math.dist(built['p'],target)
        extent = float(max(abs(size-built['size'])))
        angle = abs((built['rot'][2]-ref['yaw']+180)%360-180)
        checks.append(dict(kind='bounds',name=key,center_error_m=delta,extent_error_m=extent,
                           angle_error_deg=angle,ok=max(delta,extent) <= ref['tolerance_m'] and
                           angle <= ref['tolerance_deg']))
    for key, ref in evidence['openings'].items():
        require(set(ref) <= {'wall', 'face', 'views', 'size_m', 'tolerance_m'} and
                ref.get('wall') in evidence['walls'] and ref.get('face', 0) in (-1, 0, 1),
                'Opening evidence requires a wall and face (-1, 0 or 1)')
        if key not in portals:
            continue
        box = portals[key]
        checks.append(dict(kind='attachment', name=key, wall=box['wall'], ok=box['wall'] == ref['wall']))
        require(('size_m' in ref) == ('tolerance_m' in ref), 'Pair size_m with tolerance_m')
        if 'size_m' in ref:
            size = vector(ref['size_m'], 2)
            limit = ref.get('tolerance_m')
            require(min(size) > 0 and scalar(limit) and limit >= 0, 'Specify positive width, height and tolerance_m')
            diff = np.asarray(box['size'])[::2]-size
            checks.append(dict(kind='dimensions', name=key, delta_m=diff.tolist(), ok=bool(max(abs(diff)) <= limit+1.e-7)))
        points = corners(box, ref.get('face', 0))
        seen = set()
        centers = set()
        for row in ref.get('views', []):
            require(len(row) == 5 and type(row[0]) is int and row[0] in held and row[0] not in seen,
                    'Use one row of four opening corners per reserved frame')
            i = row[0]
            seen.add(i)
            origin, project = camera(i)
            centers.add(tuple(np.round(origin, 6)))
            for j, p in enumerate(points):
                mark = vector(row[j+1], 2)
                require(min(mark) >= 0 and np.all(mark < spec['size']), 'Opening click outside frame')
                uv = project(p)
                err = None if uv is None else math.dist(uv, mark)
                checks.append(dict(kind='aperture', name=key, corner=j, frame=i, mark=mark.tolist(),
                                   projection=uv, error_px=err, ok=err is not None and err <= tol+1.e-6))
        if len(centers) < 2:
            warnings.append(key+': need the actual aperture corners in two reserved views')
    return dict(source=evidence['source'], sha256=digest(evidence), holdout=sorted(held), tolerance_px=tol)
