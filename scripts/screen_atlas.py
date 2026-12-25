"""Rectify a moving display from the original video into a new, timed UE5 transfer bundle."""
import argparse
from bisect import bisect_right
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

import av
import cv2
import numpy as np

from footage import check_source, index_by_time, probe, require
from import_bundle import load_data
from normalize import check_matrix
from screen_layout import automatic_tile, layout, target


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def timeline(video, timing, camera):
    """Resolve output frame -> original decoded frame, including trims, repeats and VFR."""
    info = read(timing/'manifest.json')
    check_source(video, info)
    pts = np.load(timing/'pts.npy', allow_pickle=False).tolist()
    indices = read(timing/'source_map.json')
    meta, _ = probe(video, decode=False)
    require(all(meta[k] == info[k] for k in ('size', 'time_base', 'codec', 'matrix', 'primaries', 'transfer', 'range')),
            'Original video does not match the normalize.py timing directory')
    require((info['matrix'], info['primaries'], info['transfer']) == (1, 1, 1)
            and info['range'] in (1, 2) and info['rotation_degrees'] % 90 == 0, 'Use normalized BT.709 source metadata')
    fps = Fraction(info['output_fps'])
    require(fps == camera['fps'] and len(indices) == info['output_frames'] == len(camera['motion']),
            'Screen timing must match the camera frame count and rate')
    require(len(pts) == info['decoded'] > 0 and all(type(t) is int for t in pts)
            and all(a < b for a, b in zip(pts, pts[1:])), 'Invalid original timestamps')
    grid = info.get('verified_cfr_grid')
    expect, _ = index_by_time(pts, Fraction(info['time_base']), info['duration_ticks'], fps,
                              start=Fraction(info['start_seconds']), stop=Fraction(info['stop_seconds']),
                              grid=Fraction(grid) if grid else None)
    require(all(type(i) is int for i in indices) and indices == expect, 'Source map does not match original PTS')
    return info, pts, indices


def project(corners, pose, delta, size, frame):
    """pack_scene stores camera basis columns right/down/forward and focal at width 960."""
    centre, basis, focal = pose
    xyz = (corners + delta - centre) @ np.asarray(basis)
    require(np.all(xyz[:, 2] > 0), f'Screen crosses the camera at frame {frame}. Mark hidden intervals.')
    return np.asarray(size)*.5 + (focal*size[0]/960)*xyz[:, :2]/xyz[:, 2:]


def track_frames(track, count, size, camera=None, translation=None):
    """Keys are on the output timeline. Interpolate geometry, never the source pictures."""
    require(isinstance(track, dict) and set(track) <= {'material', 'size', 'keys', 'hidden', 'gamma', 'patches', 'corners_m'},
            'Unexpected screen track field')
    corners = None
    if 'corners_m' in track:
        corners = np.asarray(track['corners_m'], dtype=float)
        require(corners.shape == (4, 3) and np.isfinite(corners).all() and 'size' not in track,
                'Use four world-space corners in metres without image size')
        require(camera and len(camera['motion']) == count and camera['width']*size[1] == camera['height']*size[0],
                'Camera and original video need the same upright aspect and timeline')
    dims = track.get('size', size)
    require(len(dims) == 2 and all(type(n) is int and n > 1 for n in dims)
            and dims[0]*size[1] == dims[1]*size[0], 'Mark coordinates must have the upright source aspect')
    gamma = track.get('gamma', 1.)
    require(type(gamma) in (int, float) and 0 < gamma <= 5, 'Invalid screen gamma')
    times, values, hidden = [], [], set()
    for start, end in track.get('hidden', []):
        require(type(start) is int and type(end) is int and 0 <= start < end <= count,
                'Use half-open hidden intervals inside the shot')
        hidden.update(range(start, end))
    for key in track.get('keys', [{'frame': 0}]):
        require(set(key) <= {'frame', 'quad', 'visible', 'gain'}, 'Unknown screen key field')
        i = key['frame']
        require(type(i) is int and 0 <= i < count and (not times or times[-1] < i),
                'Use strictly increasing output frame numbers')
        require(('quad' in key) == (corners is None), 'Use either 2D quad keys or 3D corners_m')
        q = np.asarray(key['quad'], dtype=float) if corners is None else np.zeros((4, 2))
        rect = np.asarray(key.get('visible', [0, 0, 1, 1]), dtype=float)
        gain = key.get('gain', 1.)
        require(q.shape == (4, 2) and np.isfinite(q).all() and rect.shape == (4,)
                and np.all(rect >= 0) and np.all(rect <= 1) and np.all(rect[:2] < rect[2:]),
                'Expected four corners and a positive visible rectangle within [0,1]')
        require(type(gain) in (int, float) and 0 <= gain <= 32, 'Invalid linear gain')
        times.append(i)
        values.append(np.r_[(q * (np.array(size) / dims)).ravel(), rect, gain])
    require(times and len(hidden) < count, 'Provide a visible screen and at least one corner key')
    # Check both the native frame and the last pixel of a smaller annotation image.
    w, h = np.asarray(size) - np.maximum(1., np.asarray(size)/dims)
    image = [(0., 0.), (float(w), 0.), (float(w), float(h)), (0., float(h))]
    output = []
    for i in range(count):
        if i in hidden:
            output.append(None)
            continue
        require(len(times) == 1 or times[0] <= i <= times[-1], f'Missing display coverage at frame {i}')
        j = max(0, bisect_right(times, i) - 1)
        v = values[j]
        if len(times) > 1 and j+1 < len(times):
            t = (i-times[j]) / (times[j+1]-times[j])
            v = (1-t)*v + t*values[j+1]
        if corners is None:
            q = np.float32(v[:8].reshape(4, 2))
        else:
            delta = translation[i] if translation is not None else 0
            q = np.float32(project(corners, camera['motion'][i], delta, size, i))
        require(cv2.isContourConvex(q) and cv2.contourArea(q, oriented=True) > 1,
                f'Expected a convex TL,TR,BR,BL display at frame {i}')
        require(not all(cv2.pointPolygonTest(q, pt, True) >= -0.5 for pt in image),
                f'Full-frame projection is forbidden at frame {i}')
        output.append((q, v[8:12], float(v[12])))
    return output


def rectify(pixels, key, grid, gamma):
    """Sample only the measured screen region. Use a small gutter at occlusions and leave unknown content dark."""
    w, h = grid['tile']
    if key is None:
        return np.zeros((h, w, 3), np.uint8)
    pad = grid['padding']
    q, rect, gain = key
    w, h = w - 2*pad, h - 2*pad
    x, y = np.ceil(rect[:2] * [w-1, h-1]).astype(int)
    r, b = np.floor(rect[2:] * [w-1, h-1]).astype(int)
    require(x < r and y < b, 'Visible strip too narrow. Increase tile size or mark a fully hidden frame.')
    uv = np.float32([(0, 0), (w-1, 0), (w-1, h-1), (0, h-1)])
    inv = cv2.getPerspectiveTransform(uv, q)
    patch = cv2.perspectiveTransform(np.float32([[(x, y), (r, y), (r, b), (x, b)]]), inv)[0]
    require(patch.min() >= -0.001 and np.all(patch <= np.array(pixels.shape[1::-1])-1+0.001),
            'Visible screen extends outside the source. Trim visible UVs or mark hidden frames.')
    inv[:, 2] += inv[:, 0]*x + inv[:, 1]*y
    tile = cv2.warpPerspective(pixels, inv, (int(r-x+1), int(b-y+1)),
                               flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
    if gamma != 1 or gain != 1:
        tile = np.uint8(np.clip((tile.astype('f') / 255)**gamma * (255 * gain**(1/2.2)) + .5, 0, 255))
    # A few texels support filtering at the mask edge without stretching it across the panel.
    top, bottom = min(y, 2), min(h-1-b, 2)
    left, right = min(x, 2), min(w-1-r, 2)
    interior = np.zeros((h, w, 3), np.uint8)
    interior[y-top:b+bottom+1, x-left:r+right+1] = cv2.copyMakeBorder(
        tile, top, bottom, left, right, cv2.BORDER_REPLICATE)
    return cv2.copyMakeBorder(interior, pad, pad, pad, pad, cv2.BORDER_REPLICATE)


def fill_patches(atlas, keys, grid, patches):
    """Only fill unseen texels from explicitly identified, unchanged content."""
    w, h = grid['tile']
    p = grid['padding']
    width, height = w-2*p, h-2*p

    def view(i):
        row, col = divmod(i, grid['columns'])
        return atlas[row*h:(row+1)*h, col*w:(col+1)*w]

    def bounds(rect):
        l, t = np.ceil(rect[:2] * [width-1, height-1]).astype(int)
        r, b = np.floor(rect[2:] * [width-1, height-1]).astype(int)
        return l, t, r+1, b+1

    for patch in patches:
        require(set(patch) == {'source', 'frames', 'uv'}, 'Provide a source frame, frames and uv for each patch')
        j = patch['source']
        start, stop = patch['frames']
        require(all(type(k) is int for k in (j, start, stop)) and 0 <= start < stop <= len(keys)
                and 0 <= j < len(keys) and keys[j] is not None, 'Invalid matching screen patch range')
        uv = np.asarray(patch['uv'], dtype=float)
        measured = keys[j][1]
        require(uv.shape == (4,) and np.all(uv[:2] >= measured[:2]) and np.all(uv[2:] <= measured[2:]),
                'Matching patch must be inside the measured source rectangle')
        l, t, r, b = bounds(uv)
        require(l < r and t < b, 'Empty screen patch')
        donor = view(j)[p+t:p+b, p+l:p+r]
        for i in range(start, stop):
            if keys[i] is None or i == j:
                continue
            x0, y0, x1, y1 = bounds(keys[i][1])
            unknown = np.ones((b-t, r-l), bool)
            unknown[max(0, y0-t):max(0, y1-t), max(0, x0-l):max(0, x1-l)] = False
            dest = view(i)[p+t:p+b, p+l:p+r]
            dest[unknown] = donor[unknown]
            if l == 0 or t == 0 or r == width or b == height:
                view(i)[:] = cv2.copyMakeBorder(view(i)[p:-p, p:-p], p, p, p, p,
                                                cv2.BORDER_REPLICATE | cv2.BORDER_ISOLATED)


def build_atlas(video, info, pts, indices, keys, grid, gamma):
    w, h = grid['tile']
    atlas = np.zeros((grid['rows']*h, grid['columns']*w, 3), np.uint8)
    records = []
    rotation = info['rotation_degrees']
    with av.open(str(video)) as src:
        stream = src.streams.video[0]
        stream.codec_context.thread_count = 5
        stream.codec_context.thread_type = 'AUTO'
        require(stream.sample_aspect_ratio in (None, 0, 1), 'Bake square pixels first')
        decoded = 0
        for raw, frame in enumerate(src.decode(stream)):
            require(raw < len(pts) and frame.pts == pts[raw] and not frame.is_corrupt
                    and frame.rotation == rotation and frame.format.name == info['pixel_format']
                    and frame.color_range == info['range'] and [frame.width, frame.height] == info['size'],
                    f'Source timing or format changed at decoded frame {raw}')
            check_matrix(info, int(frame.colorspace), info['decoded_matrix'], info.get('vp8_container_matrix'))
            decoded += 1
            if len(records) == len(indices) or indices[len(records)] != raw:
                continue
            data = frame.to_ndarray(format='bgr24', src_colorspace=1, dst_colorspace=1)
            data = np.ascontiguousarray(np.rot90(data, rotation//90))
            while len(records) < len(indices) and indices[len(records)] == raw:
                i = len(records)
                key = keys[i]
                row, col = divmod(i, grid['columns'])
                try:
                    atlas[row*h:(row+1)*h, col*w:(col+1)*w] = rectify(data, key, grid, gamma)
                except ValueError as exc:
                    raise ValueError(f'Screen frame {i}: {exc}') from exc
                record = dict(frame=i, source_index=raw, pts=frame.pts, hidden=key is None)
                if key is not None:
                    q, rect, gain = key
                    record.update(quad=q.tolist(), visible=rect.tolist(), gain=gain)
                records.append(record)
        require(decoded == len(pts) and len(records) == len(indices), 'Incomplete original video or screen track')
    return atlas, records


def attach(video, timing, track, bundle, out, tile=None, padding=6):
    """Keep the original assembly intact and copy only referenced bundle files."""
    bundle, out = bundle.resolve(strict=True), out.resolve()
    require(not out.exists() and bundle not in out.parents, 'Choose a fresh output outside the input bundle')
    scene = load_data(bundle)
    cam = scene['camera']
    slots = [k for k, m in scene['materials'].items() if m['label'] == track['material']]
    require(len(slots) == 1, 'Expected one material matching the requested display label')
    slot = slots[0]
    mat = scene['materials'][slot]
    require('screen' not in mat, 'Rebuild this screen from its original input bundle')
    mesh = target(scene, slot)
    if tile is None:
        tile = automatic_tile(len(cam['motion']), padding)
    grid = layout(len(cam['motion']), tile, padding)
    info, pts, indices = timeline(video, timing, cam)
    size = info['size'][::-1] if info['rotation_degrees'] % 180 else info['size']
    part = next(p for p in scene['parts'] if p['name'] == mesh)
    keys = track_frames(track, len(indices), size, cam, part.get('translation'))
    gamma = track.get('gamma', 1.)
    atlas, frames = build_atlas(video, info, pts, indices, keys, grid, gamma)
    patches = track.get('patches', [])
    fill_patches(atlas, keys, grid, patches)
    filename = 'Screen_'+slot+'.png'
    mat['tex'] = filename
    keep = {'assembly.fbx', *scene.get('lighting', {}).get('environments', {}).values()}
    if any('print_sha256' in m for m in scene['materials'].values()):
        keep.add('prints.json')
    for k, other in scene['materials'].items():
        if k != slot:
            keep.update(other[role] for role in ('tex', 'normal_tex', 'rough_tex') if other.get(role))
            if 'screen' in other:
                keep.add('Screen_'+k+'.json')
    require(all(Path(p).stem.lower() != Path(filename).stem.lower() for p in keep), 'Screen texture name collision')
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as temp:
        dest = Path(temp)/'bundle'
        dest.mkdir()
        for name in keep:
            source = (bundle/name).resolve(strict=True)
            require(source.parent == bundle and Path(name).name == name, 'Unexpected non-local bundle file')
            shutil.copyfile(source, dest/name)
        ok, encoded = cv2.imencode('.png', atlas, [cv2.IMWRITE_PNG_COMPRESSION, 1])
        require(ok, 'Screen PNG encoding failed')
        (dest/filename).write_bytes(encoded.tobytes())
        mat['screen'] = dict(**grid, mesh=mesh, sha256=sha256(encoded).hexdigest())
        report = dict(source=video.name, source_sha256=info['source_sha256'], time_base=info['time_base'], size=size, fps=cam['fps'],
                      material=mat['label'], slot=slot, gamma=gamma, atlas=mat['screen'], patches=patches, frames=frames)
        for name, data in [('Screen_'+slot+'.json', report), ('manifest.json', scene)]:
            (dest/name).write_text(json.dumps(data, allow_nan=False, indent=2), encoding='utf8')
        load_data(dest)
        dest.rename(out)
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('video', type=Path, help='Original SDR video used by normalize.py')
    p.add_argument('--timing', type=Path, required=True, help='normalize.py output directory')
    p.add_argument('--track', type=Path, required=True, help='Material label and screen corner keys in JSON')
    p.add_argument('--bundle', type=Path, required=True, help='Original pack_scene.py transfer directory')
    p.add_argument('--tile', default='auto', help='auto fits up to 32768 frames, or specify padded power-of-two WxH')
    p.add_argument('--padding', type=int, default=6)
    p.add_argument('--out', type=Path, required=True, help='Fresh bundle directory for import_bundle.py --lumen')
    args = p.parse_args()
    result = attach(args.video, args.timing, read(args.track), args.bundle, args.out,
                    None if args.tile == 'auto' else tuple(map(int, args.tile.lower().split('x'))), args.padding)
    print(args.out, result['slot'], result['material'], len(result['frames']), 'screen frames, tile', result['atlas']['tile'])


if __name__ == '__main__':
    main()
