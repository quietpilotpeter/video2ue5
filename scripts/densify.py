"""Refine a short continuous solved camera with two-sided optical flow. Keep repeated source poses identical."""
import argparse
from fractions import Fraction
from pathlib import Path

import av
import cv2
import numpy as np
from scipy.spatial.transform import Rotation, Slerp

from survey_structure import read, write, validate_camera
from build_scene import require
from footage import source_digest


def follow(a, b, xy, seed):
    args = dict(winSize=(23, 23), maxLevel=2, flags=cv2.OPTFLOW_USE_INITIAL_FLOW)
    p, state, _ = cv2.calcOpticalFlowPyrLK(a, b, xy, seed.copy(), **args)
    q, back, _ = cv2.calcOpticalFlowPyrLK(b, a, p, xy.copy(), **args)
    good = state.ravel().astype(bool) & back.ravel().astype(bool)
    return p, good & (np.linalg.norm(q-xy, axis=1) < 1.)


def interval(left, right, frames, observations, indices):
    """Use only common visible tracks. Estimate sub-frame camera rotation residuals robustly."""
    if right == left+1 or not any(indices[left] < indices[i] < indices[right] for i in range(left+1, right)):
        return
    ids = sorted(set(observations[left]) & set(observations[right]))
    require(len(ids) >= 12, f'Insufficient common anchors at {left}..{right}')
    def points(i):
        return np.float32([observations[i][k] for k in ids])-.5
    xy, uv = points(left), points(right)
    d = indices[right]-indices[left]
    require(d > 0, 'Adjacent keyframes must represent distinct exposures')
    for i in range(left+1, right):
        t = (indices[i]-indices[left])/d
        if t in (0, 1):
            continue
        seed = (xy*(1-t)+uv*t).astype(np.float32)
        a, ga = follow(frames[left], frames[i], xy, seed)
        b, gb = follow(frames[right], frames[i], uv, seed)
        use = ga & gb & (np.linalg.norm(a-b, axis=1) < 2.5)
        require(use.sum() >= 12, f'Weak bidirectional flow at {i}. Register a closer keyframe.')
        yield i, t, seed[use]+.5, (a[use]*(1-t)+b[use]*t)+.5


def correct(pair, t, expected, measured, shape, ref):
    c, r, f = [np.asarray(z) for z in zip(*pair)]
    fl = float(f[0]*(1-t)+f[1]*t)
    focal = fl*shape[0]/ref
    mean = c[0]*(1-t)+c[1]*t
    rot = Slerp([0, 1], Rotation.from_matrix(r))(t).as_matrix()
    # In camera space a small rotational correction induces a depth-independent flow.
    x, y = ((expected-np.asarray(shape)*.5)/focal).T
    motion = measured-expected
    one = np.ones_like(x)
    jac = np.stack([np.stack([x*y, -one-x*x, y], 1),
                    np.stack([one+y*y, -x*y, -x], 1)], 1)*focal
    e = motion
    for _ in range(5):
        weight = 1/np.sqrt(1+np.sum(e*e, axis=1))
        delta = np.linalg.lstsq((jac*weight[:, None, None]).reshape(-1, 3),
                                (motion*weight[:, None]).ravel(), rcond=1.e-6)[0]
        e = motion-jac@delta
    err = float(np.median(np.linalg.norm(e, axis=1)))
    degrees = float(np.linalg.norm(delta)*180/np.pi)
    require(degrees < 2 and err < 2.5, f'Flow correction too uncertain ({degrees:.3f} deg, {err:.2f} px)')
    return [mean.tolist(), (rot@Rotation.from_rotvec(delta).as_matrix()).tolist(), fl], dict(
        anchors=len(x), rotation_deg=degrees, median_residual_px=err)


def key_gap(keys, indices):
    # The last decoded exposure can fill several output frames. Count it only to its first occurrence.
    from bisect import bisect_left
    last = bisect_left(indices, indices[keys[-1]])
    lengths = [b-a for a,b in zip(keys,keys[1:])]
    lengths[-1] = last - keys[-2]
    return max(lengths)


def refine(folder, part, plate, timing, out, max_gap):
    import pycolmap
    meta = read(folder/'report.json')
    info = read(timing/'manifest.json')
    indices = read(timing/'source_map.json')
    working = read(plate.parent/'manifest.json')
    require(working.get('working_plate') == plate.name and working.get('file') == info['file']
            and working.get('output_fps') == meta['fps'] and read(plate.parent/'source_map.json') == indices,
            'Use the companion normalized plate with the exact source mapping')
    if any(k.get('source_sha256') for k in (working, info, meta)):
        require(working.get('source_sha256') == info.get('source_sha256') == meta.get('source_sha256')
                and source_digest(plate) == working.get('working_sha256'),
                'Check source identity. Rebuild matching timing, work plate and solve.')
    raw = read(folder/f'part_{part}'/'keyposes.json')
    shape, ref = meta['keyframe_size'], meta['reference_width']
    validate_camera(raw, dict(size=shape, ref_width=ref))
    keys = [i for i, p in enumerate(raw) if p]
    require(len(raw) == len(indices) == meta['output_frames'] and indices == sorted(indices)
            and info['file'] == meta['video'] and info['output_fps'] == meta['fps']
            and all(type(k) is int and 0 <= k < info['decoded'] for k in indices), 'Check timing')
    require(len(keys) >= 2 and keys[0] == 0 and indices[keys[-1]] == indices[-1] and
            key_gap(keys, indices) <= max_gap and keys == meta['selected'],
            'Require a single complete take with both endpoints and short gaps')
    by_source = {indices[i]: raw[i] for i in keys}
    require(len(by_source) == len(keys), 'Repeated keyframe exposures')
    model = pycolmap.Reconstruction(str(folder/'sparse'/str(part)))
    obs = {}
    for im in model.images.values():
        k = int(Path(im.name).stem[1:])
        obs[k] = {p.point3D_id: p.xy for p in im.points2D if p.has_point3D()}
    require(sorted(obs) == keys, 'Registration mismatch')
    history, frames, left, count = {}, {}, 0, 0
    w, h = shape
    with av.open(str(plate)) as src:
        stream = src.streams.video[0]
        stream.codec_context.thread_type = 'AUTO'
        stream.codec_context.thread_count = 5
        for j, frame in enumerate(src.decode(stream)):
            require(j < len(raw) and frame.width*h == frame.height*w and not frame.rotation
                    and not frame.is_corrupt and frame.pts*stream.time_base*Fraction(meta['fps']) == j,
                    'Use the matching upright CFR plate')
            frames[j] = frame.reformat(width=w, height=h, format='gray').to_ndarray()
            count += 1
            if j == 0 or not raw[j]:
                continue
            for i, t, predicted, tracked in interval(left, j, frames, obs, indices):
                if indices[i] in by_source:
                    continue
                by_source[indices[i]], history[i] = correct([raw[left], raw[j]], t, predicted, tracked, shape, ref)
            left, frames = j, {j: frames[j]}
    require(count == len(raw), 'Incomplete plate')
    result = [by_source[k] for k in indices]
    out.mkdir(parents=True, exist_ok=False)
    write(out/'motion.json', result)
    write(out/'flow.json', dict(keys=keys, fps=meta['fps'], repeats=count-len(by_source),
          corrections=history, scope='Interpolated centers and flow-refined rotations. Residuals are flow errors.'))
    print(len(keys), 'keys,', len(history), 'refined poses,', count-len(by_source), 'repeats')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('solve', 'plate', 'timing'):
        parser.add_argument(arg, type=Path)
    parser.add_argument('--part', type=int, required=True)
    parser.add_argument('--max-gap', type=int, default=8)
    parser.add_argument('--out', type=Path, required=True)
    a = parser.parse_args()
    refine(a.solve, a.part, a.plate, a.timing, a.out, a.max_gap)
