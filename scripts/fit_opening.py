"""Jointly fit an upright rectangular boundary. No reserve clicks enter the optimizer."""
from copy import deepcopy
import numpy as np
from scipy.optimize import least_squares

from build_scene import require
from fit_point import fit
from structure_model import name, vector
from survey_structure import exposure, scalar


def fit_rectangle(motion, spec, rows):
    w, h = spec['size']
    ref = spec.get('ref_width', 960)
    ids = [row[0] for row in rows]
    require(len(ids) >= 3 and all(type(i) is int and 0 <= i < len(motion) and motion[i] for i in ids)
            and len(set(ids)) == len(ids) and not set(ids).intersection(spec['holdout']),
            'Provide three distinct registered training views, excluding reserved views')
    reserved = {exposure(motion[i]) for i in spec['holdout']}
    require(all(exposure(motion[i]) not in reserved for i in ids), 'Repeated reserved exposure in training')
    centers = {tuple(np.round(motion[i][0], 6)) for i in ids}
    require(len(centers) == len(ids), 'Choose training views with different camera positions')
    uv = np.array([r[1:] for r in rows], float)
    require(uv.shape == (len(ids), 4, 2) and np.isfinite(uv).all() and
            (uv >= 0).all() and (uv < [w, h]).all(), 'Use four visible corners per training frame')
    seeds, warnings = [], []
    for j in range(4):
        result = fit(motion, [[i, *r] for i, r in zip(ids, uv[:, j])], (w, h), ref)
        seeds.append(result['fitted']['xyz'])
        warnings.extend(result['warnings'])
    p = np.asarray(seeds)
    initial = np.r_[p[[0, 3], :2].mean(0), p[[1, 2], :2].mean(0), p[:2, 2].mean(), p[2:, 2].mean()]
    c, r, f = [np.asarray(a) for a in zip(*(motion[i] for i in ids))]
    def residual(x):
        a, b, d, e, z, top = x
        xyz = [[a,b,z], [d,e,z], [d,e,top], [a,b,top]]
        rays = (xyz-c[:,None,:]) @ r
        require(np.min(rays[:,:,2]) > 1.e-6, 'A fitted corner crossed the camera')
        projected = [w/2, h/2] + f[:,None,None]*(w/ref)*rays[:,:,:2]/rays[:,:,2:]
        return (projected-uv).ravel()
    result = least_squares(residual, initial, loss='soft_l1', f_scale=2.)
    require(result.success and np.linalg.matrix_rank(result.jac) == 6, 'Weak rectangle geometry')
    a, b, z = result.x[:2], result.x[2:4], result.x[4:]
    require(z[1] > z[0] and np.linalg.norm(b-a) > .001, 'Order corners bottom A, bottom B, top B, top A')
    errors = np.linalg.norm(residual(result.x).reshape(len(ids), 4, 2), axis=2)
    return a, b, z, errors, sorted(set(warnings))


def expand(motion, spec, checks, warnings):
    """Turn fitted jambs into the wall that is cut and exported. Side extents are explicit assumptions."""
    data = deepcopy(spec)
    results = {}
    for row in data.pop('fitted_walls', []):
        require(set(row) == {'name','opening','views','margins_m','thickness','face','note'}
                and isinstance(row['note'], str) and row['note'].strip(), 'Describe source and inferred wall extents')
        wall, door = name(row['name']), name(row['opening'])
        face, thickness = row['face'], row['thickness']
        require(face in (-1, 0, 1) and scalar(thickness) and thickness > 0, 'Check wall face and thickness')
        margins = vector(row['margins_m'], 4)
        require(min(margins) >= 0 and max(margins) > 0, 'Specify nonnegative side, sill and head margins')
        a, b, heights, errors, weak = fit_rectangle(motion, spec, row['views'])
        warnings.extend(door+': '+msg for msg in weak)
        width = float(np.linalg.norm(b-a))
        u = (b-a)/width
        center = a - face * thickness/2 * np.array([-u[1], u[0]])
        left, right, bottom, top = margins.tolist()
        low, high = heights.tolist()
        tags = [name(wall+'_A'), name(wall+'_B')]
        for label, along in zip(tags, (-left, width+right)):
            anchors = data.setdefault('anchors', {})
            require(label not in anchors, 'Duplicate fitted endpoint '+label)
            anchors[label] = dict(xyz=[*(center+u*along).tolist(), low], note=row['note'])
        data.setdefault('walls', []).append(dict(name=wall, a=tags[0], b=tags[1],
            z=[low-bottom, high+top], thickness=thickness,
            openings=[dict(name=door, along=[left, left+width], z=[low, high])]))
        for obs, values in zip(row['views'], errors):
            worst = float(max(values))
            checks.append(dict(kind='fit', name=door, frame=obs[0], error_px=worst, ok=worst <= spec['tolerance_px']))
        results[wall] = dict(opening=door, anchors=tags, train_frames=[r[0] for r in row['views']],
                             width_m=width, height_m=high-low, corner_errors_px=errors.tolist(),
                             assumptions=row['note'], face=face, warnings=weak)
    return data, results
