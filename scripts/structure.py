"""Fit measured anchors, build an editable blockout and audit held-out views."""
import argparse
import json
from pathlib import Path

import numpy as np

from build_scene import validate, require
from fit_point import fit as fit_point
from fit_vertical import fit as fit_vertical
from languages import add_language, is_chinese, localize_template
from structure_evidence import inventory
from structure_model import crossing, cylinder_hit, model, name, vector
from survey_structure import pose_id, read, scalar, training, validate_camera, write


def camera(motion, spec, i):
    require(type(i) is int and 0 <= i < len(motion) and motion[i] is not None, f'Missing pose {i}')
    c, r, f = motion[i]
    origin, basis = np.asarray(c), np.asarray(r)
    center = np.array(spec['size'])/2
    focal = f*spec['size'][0]/spec.get('ref_width', 960)

    def project(point, y=None, end=None, infinite=False):
        p = (np.asarray(point)-origin) @ basis
        if y is not None:
            # Intersect the physical line with the plane of the marked scanline.
            d = (np.asarray(end)-point) @ basis
            v = (y-center[1])/focal
            denom = d[1]-v*d[2]
            if abs(denom) < 1.e-9:
                return None
            t = (v*p[2]-p[1])/denom
            if not infinite and not -1.e-7 <= t <= 1.0000001:
                return None
            p = p+t*d
        return (center+focal*p[:2]/p[2]).tolist() if p[2] > 1.e-7 else None

    return origin, project


def intersect(record, candidates):
    ids = record['planes']
    require(isinstance(ids, list) and len(ids) == (2 if 'z' in record else 3)
            and all(type(i) is int and 0 <= i < len(candidates) for i in ids)
            and len(set(ids)) == len(ids), 'Select two planes plus z, or three distinct planes')
    rows, rhs = [], []
    for i in ids:
        plane = candidates[i]
        require(plane['id'] == i and scalar(plane['d_m']), 'Invalid survey plane')
        rows.append(vector(plane['normal']))
        rhs.append(-plane['d_m'])
    if 'z' in record:
        require(scalar(record['z']), 'Expected a finite height')
        rows.append([0, 0, 1])
        rhs.append(record['z'])
    require(np.linalg.cond(rows) < 50, 'Parallel or poorly conditioned survey planes')
    return np.linalg.solve(rows, rhs).tolist()


def reserved_points(motion, spec, key, xyz, rows, tolerance, checks, *, independent=False):
    # Validate the original frame IDs too. A repeated pose does not turn a training ID into a holdout.
    training(rows, motion, spec)
    for i, x, y in rows:
        require(i in spec['holdout'], 'Use only reserved frames for validation marks')
        _, project = camera(motion, spec, i)
        uv = project(xyz)
        err = None if uv is None else float(np.linalg.norm(np.array(uv)-[x, y]))
        checks.append(dict(kind='point', name=key, frame=i, mark=[x, y], projection=uv,
                           independent=independent, tolerance_px=tolerance, error_px=err,
                           ok=err is not None and err <= tolerance+1.e-6))


def anchors(motion, spec, checks, warnings, candidates):
    nodes, reports = {}, {}
    require(isinstance(spec.get('anchors'), dict) and spec['anchors'], 'Supply named anchors')
    require(len({k.lower() for k in spec['anchors']}) == len(spec['anchors']), 'Duplicate anchor name')
    for key, record in spec['anchors'].items():
        name(key)
        require(isinstance(record, dict) and len(set(record) & {'xyz', 'point', 'vertical', 'planes'}) == 1,
                f'{key} needs exactly one anchor type')
        if 'planes' in record:
            require(set(record) <= {'planes', 'z', 'marks', 'note'}, f'Check plane anchor {key}')
            xyz = intersect(record, candidates)
            nodes[key] = xyz
            rows = record.get('marks', [])
            reserved_points(motion, spec, key, xyz, rows, spec['tolerance_px'], checks)
            reports[key] = dict(method='planes', planes=record['planes'], note=record.get('note', ''))
            if not rows:
                warnings.append(f'{key}: verify extrapolated plane intersection on independent frames')
            continue
        if 'xyz' in record:
            require(set(record) <= {'xyz', 'note'}, f'Unknown field on {key}')
            nodes[key] = vector(record['xyz']).tolist()
            reports[key] = dict(method='given', note=record.get('note', ''))
            continue
        vertical = 'vertical' in record
        field = 'vertical' if vertical else 'point'
        require(set(record) <= {field, 'z', 'note'} and
                ('z' not in record or scalar(record['z'])), f'Check fields for {key}')
        rows = record[field]
        train = training(rows, motion, spec)
        args = (motion, train, spec['size'], spec.get('ref_width', 960))
        if vertical:
            fit = fit_vertical(*args)
            # Z is an explicit design value. Height clicks may vary along the edge.
            xyz = fit['fitted']['xy'] + [record.get('z', 0.)]
        else:
            fit = fit_point(*args, z=record.get('z'))
            xyz = fit['fitted']['xyz']
        nodes[key] = xyz
        reserved = [m for m in rows if m[0] in spec['holdout']]
        reports[key] = dict(method=field, fit_frames=[m[0] for m in train],
                            holdout_frames=[m[0] for m in reserved], fit=fit,
                            note=record.get('note', ''))
        warnings.extend(f'{key}: {msg}' for msg in fit['warnings'])
        if not reserved:
            warnings.append(f'{key}: no independent observation')
        for i, x, y in rows:
            _, project = camera(motion, spec, i)
            uv = project(xyz, y, np.add(xyz, [0, 0, 1]), infinite=True) if vertical else project(xyz)
            err = None if uv is None else float(np.linalg.norm(np.array(uv)-[x, y]))
            checks.append(dict(kind=field, name=key, frame=i, mark=[x, y], projection=uv,
                               error_px=err, ok=err is not None and err <= spec['tolerance_px']+1.e-6))
    return nodes, reports


def sight(p, q, boxes, cylinders):
    hits = []
    for key, box in boxes.items():
        t = crossing(p, q, box)
        if t is not None:
            hits.append((t, key))
    for key, (start, end, r) in cylinders.items():
        t = cylinder_hit(p, q, start, end, r)
        if t is not None:
            hits.append((t, key))
    return [key for t, key in sorted(hits)]


def audit(motion, spec, survey=None, evidence=None):
    w, h, ref, held = validate_camera(motion, spec)
    checks, warnings = [], []
    from fit_opening import expand
    spec, rectangles = expand(motion, spec, checks, warnings)
    require(set(spec) <= {'size', 'ref_width', 'holdout', 'tolerance_px', 'anchors', 'walls',
                          'boxes', 'routes', 'contacts', 'spans', 'visibility', 'fps', 'note'},
            'Unknown top-level structure field')
    for key in ('walls', 'boxes', 'routes', 'contacts', 'spans', 'visibility'):
        require(isinstance(spec.get(key, []), list), f'Expected a list for {key}')
    tol = spec.get('tolerance_px')
    require(scalar(tol) and tol >= 0 and 'holdout' in spec,
            'Specify tolerance_px and a holdout frame list')
    if survey is not None:
        require(survey['pose_id'] == pose_id(motion) and survey['size'] == spec['size']
                and survey['ref_width'] == ref and sorted(survey['holdout']) == sorted(held),
                'Use the original survey poses, reserve views and intrinsic scale')
    nodes, fits = anchors(motion, spec, checks, warnings, survey['candidates'] if survey else [])
    objects, boxes, cylinders, openings, physical, envelopes = model(spec, nodes)
    checks.extend(physical)
    for wall in rectangles.values():
        for tag in wall["anchors"]:
            fits[tag]["method"] = "fitted_wall"
    for item in fits.values():
        if item['method'] == 'given':
            item['basis'] = 'documented' if str(item['note'] or '').strip() else 'unknown'
        elif item['method'] == 'planes':
            item['basis'] = 'plane intersection'
        else:
            item['basis'] = 'multi-view'
    unknown = [key for key, item in fits.items() if item['basis'] == 'unknown']
    if unknown:
        warnings.append(f'{len(unknown)} coordinates lack source notes. See untraced.')
    source = inventory(spec, nodes, openings, {**boxes, **envelopes}, evidence, lambda i: camera(motion, spec, i), checks, warnings)
    marks = (evidence or {}).get('anchor_marks', {})
    require(isinstance(marks, dict), 'Expected anchor_marks keyed by anchor name')
    for key, rows in marks.items():
        require(name(key) in nodes and rows, f'Missing anchor or observations for {key}')
        reserved_points(motion, spec, key, nodes[key], rows, source['tolerance_px'], checks, independent=True)
    indices = [i for i, p in enumerate(motion) if p]
    for i in indices:
        origin = np.array(motion[i][0])
        before = origin if i == 0 or not motion[i-1] else np.array(motion[i-1][0])
        collisions = sight(before, origin, boxes, cylinders)
        if collisions:
            checks.append(dict(kind='camera', name=collisions[0], frame=i, blockers=collisions, ok=False))

    def point(key):
        require(key in nodes, f'Anchor not found: {key}')
        return np.array(nodes[key])

    for span in spec.get('spans', []):
        label = name(span['name'])
        left, right = span['left'], span['right']
        require(all(isinstance(edge, list) and len(edge) == 2 and edge[0] != edge[1]
                    for edge in (left, right)) and span['marks'], f'Check span {label}')
        seen = set()
        for i, y, xl, xr in span['marks']:
            _, project = camera(motion, spec, i)
            require(all(scalar(v) for v in (y, xl, xr)) and 0 <= y < h and 0 <= xl < xr <= w
                    and (i, y) not in seen, 'Check observed span row and bounds')
            seen.add((i, y))
            hits = [project(point(a), y, point(b)) for a, b in (left, right)]
            edge_x = [float(np.clip(v[0], 0, w)) if v else None for v in hits]
            width = shift = None
            if None not in edge_x:
                width = edge_x[1]-edge_x[0]-(xr-xl)
                shift = [edge_x[0]-xl, edge_x[1]-xr]
            ok = (width is not None and edge_x[0] < edge_x[1] and
                  max(map(abs, [width, *shift])) <= tol+1.e-6)
            checks.append(dict(kind='span', name=label, frame=i, y=y, mark=[xl, xr], projection=edge_x,
                               width_delta_px=width, edge_delta_px=shift, ok=ok))

    def check_visibility(query, independent):
        target = name(query['target'])
        if independent:
            require(set(query) == {'target', 'xyz', 'views'}, 'Give a fixed world point for reserved sight lines')
        q = vector(query['xyz']) if independent else point(target)
        require(query['views'], 'Expected visibility observations')
        seen = set()
        for i, expected in query['views']:
            p, project = camera(motion, spec, i)
            require(not independent or i in held, 'Use reserved views for independent visibility')
            require(isinstance(expected,str) and expected and i not in seen and
                    (expected in ('clear', 'outside', 'blocked') or independent or
                                       expected in boxes or expected in cylinders),
                    f'Invalid view or unknown blocker for {target}')
            seen.add(i)
            uv = project(q)
            inside = uv is not None and 0 <= uv[0] < w and 0 <= uv[1] < h
            hits = sight(p, q, boxes, cylinders) if inside else []
            status = 'outside' if not inside else ('blocked' if hits else 'clear')
            ok = expected == status or bool(hits and hits[0] == expected)
            checks.append(dict(kind='visibility', name=target, frame=i, projection=uv, independent=independent,
                               expected=expected, observed=status, blockers=hits, ok=ok))

    for query in spec.get('visibility', []):
        check_visibility(query, False)
    for query in (evidence or {}).get('visibility', []):
        check_visibility(query, True)
    used = set()
    for row in checks:
        if 'frame' in row:
            row['holdout'] = row['frame'] in held
            if row['holdout'] and row['kind'] != 'camera':
                used.add(row['frame'])
    if not used:
        warnings.append('No checks in independent views')
    if held-used:
        warnings.append('No observations at reserve frames '+str(sorted(held-used)))
    if not any(f['method'] != 'given' for f in fits.values()):
        warnings.append('All coordinates were supplied. No multi-view fit.')
    # Only registered, measured views belong in this compact inspection reel.
    samples = [motion[i] for i in indices]
    fl = [p[2]*w/ref for p in samples]
    fovs = [float(np.degrees(2*np.arctan(w/(2*f)))) for f in fl]
    scene = validate(dict(version=1, width=w, height=h, fps=spec.get('fps', 6),
                          eyes=[p[0] for p in samples], rotations=[p[1] for p in samples],
                          focal=fl[0], fovs=fovs, target=[0, 1.e6, 0], objects=objects,
                          source_indices=indices, apertures=openings, note='Registered views only. Inspection reel, gaps skipped.'))
    failed = sum(not row['ok'] for row in checks)
    status = 'fail' if failed else ('review' if warnings else 'pass')
    result = dict(status=status, measurement_size=spec['size'], focal_width=ref, pose_id=pose_id(motion), fitted_walls=rectangles, evidence=source, untraced=unknown, failed=failed, warnings=warnings, tolerance_px=tol,
                  holdout=sorted(held), checked_holdout=sorted(used), anchors=nodes, fits=fits,
                  checks=checks, openings=openings,
                  scope='Checks on declared geometry and reserved measurements only. No claim about unseen detail.')
    return scene, result


def lock_reference(prior, motion, spec, evidence):
    from structure_evidence import digest
    require(prior.get('evidence') and evidence and prior['evidence']['sha256'] == digest(evidence)
            and prior['pose_id'] == pose_id(motion) and prior['tolerance_px'] == spec['tolerance_px']
            and prior['measurement_size'] == spec['size'] and prior['focal_width'] == spec.get('ref_width', 960),
            'Reference, poses or measurement conditions changed. Establish a new baseline.')


def export(motion, spec, out, lang='auto', survey=None, evidence=None, *, local_frames=False):
    require(not out.exists(), 'Choose a new output directory')
    scene, report = audit(motion, spec, survey, evidence)
    # Include only the overlay and the frames with observations in the offline inspector.
    checked = {row['frame'] for row in report['checks'] if 'frame' in row}
    ids = sorted(checked.union(report['holdout'])) or [scene['source_indices'][0]]
    summary = {k: v for k, v in report.items() if k != 'fits'}
    data = dict(localFrames=local_frames, report=summary, size=spec['size'], ref=spec.get('ref_width', 960),
                poses=[[i, motion[i]] for i in ids], objects=scene['objects'])
    source = (Path(__file__).resolve().parents[1]/'assets/structure.html').read_text(encoding='utf8')
    require(source.count('/*DATA*/null') == 1, 'Invalid inspector template')
    packed = json.dumps(data, allow_nan=False, ensure_ascii=True).replace('<', '\\u003c')
    page = localize_template(source, lang).replace('/*DATA*/null', packed)
    out.mkdir(parents=True, exist_ok=False)
    write(out/'scene.json', scene)
    write(out/'report.json', report)
    (out/'review.html').write_text(page, encoding='utf8')
    print('结构复核' if is_chinese(lang) else 'Geometry check', report['status'],
          len(scene['objects']), '个物件' if is_chinese(lang) else 'objects', out/'review.html')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('motion', type=Path)
    parser.add_argument('structure', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--survey', type=Path, help='Matching survey.json for plane anchors')
    parser.add_argument('--evidence', type=Path, help='Independent source inventory and reserve measurements')
    parser.add_argument('--baseline', type=Path, help='Previous report.json for a locked same-view check')
    add_language(parser)
    args = parser.parse_args()
    motion, spec = read(args.motion), read(args.structure)
    reference = read(args.evidence) if args.evidence else None
    if args.baseline:
        lock_reference(read(args.baseline), motion, spec, reference)
    result = export(motion, spec, args.out, args.lang, read(args.survey) if args.survey else None, reference)
    raise SystemExit(0 if result['status'] == 'pass' else 1)
