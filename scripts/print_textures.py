"""Recover individual printed surfaces from declared original frames. Never use a whole frame."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

import av
import cv2
import numpy as np

from footage import check_source, probe, require, source_digest
from import_bundle import load_data
from screen_atlas import read, track_frames
from normalize import check_matrix


def mask(points, size):
    poly = np.asarray(points, float)
    require(poly.ndim == 2 and poly.shape[1] == 2 and len(poly) >= 3 and np.isfinite(poly).all()
            and poly.min() >= 0 and poly.max() <= 1, 'Mask points must be normalized UV pairs')
    pts = np.int32(np.rint(poly*(np.array(size)-1)))
    require(cv2.contourArea(pts) > 0, 'Empty polygon')
    return cv2.fillPoly(np.zeros(size[::-1], np.uint8), [pts], 255)


def sample(image, view, dims, size):
    require({'frame','quad'} <= set(view) <= {'frame','quad','exclude','light'}, 'Check sample fields')
    q = track_frames(dict(size=dims, keys=[dict(frame=0, quad=view['quad'])]), 1, image.shape[1::-1])[0][0]
    require(q.min() >= 0 and np.all(q <= np.array(image.shape[1::-1])-1), 'Print leaves the image')
    width, height = size
    dst = np.float32([[0,0],[width-1,0],[width-1,height-1],[0,height-1]])
    patch = cv2.warpPerspective(image, cv2.getPerspectiveTransform(q, dst), tuple(size), flags=cv2.INTER_LINEAR)
    valid = np.full((height,width), 255, np.uint8)
    for polygon in view.get('exclude', []):
        valid[mask(polygon, size) > 0] = 0
    # Measured illumination relative to a neutral patch, clockwise from upper left, linear units.
    if 'light' in view:
        light = np.asarray(view['light'], float)
        require(light.shape == (4,) and np.all((light >= .125) & (light <= 8)), 'Use four linear light ratios')
        a, b, c, d = light
        y = np.linspace(0, 1, height, dtype='f')[:,None]
        x = np.linspace(0, 1, width, dtype='f')
        scale = (1-y)*(a*(1-x)+b*x)+y*(d*(1-x)+c*x)
        v = patch.astype('f')/255
        rgb = np.where(v <= .04045, v/12.92, ((v+.055)/1.055)**2.4)
        rgb = np.clip(rgb/scale[:,:,None], 0, 1)
        patch = np.uint8(np.where(rgb <= .0031308, rgb*12.92, 1.055*rgb**(1/2.4)-.055)*255+.5)
    gray = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY)
    take = valid > 0
    require(take.any(), 'No usable pixels in this view')
    detail = cv2.Laplacian(cv2.GaussianBlur(gray, (3,3), 0), cv2.CV_32F)
    sharpness = float(detail[take].var())
    clipped = float((gray[take] >= 252).mean())
    score = (1+sharpness)**.5 * min(1., (cv2.contourArea(q)/(width*height))**.5) * (1.-.9*clipped)
    return patch, take, dict(score=float(score), sharpness=sharpness, clipped=clipped, quad_px=q.tolist())


def combine(item, candidates):
    size = item['size']
    opaque = 'outline' not in item
    alpha = np.full(size[::-1], 255, np.uint8) if opaque else mask(item['outline'], size)
    output = np.zeros((*alpha.shape,3), np.uint8)
    unknown = alpha > 0
    records = []
    # Take the best single view first. Fill excluded pixels only from measured alternatives.
    for pixels, usable, record in sorted(candidates, key=lambda c: -c[2]['score']):
        take = unknown & usable
        output[take] = pixels[take]
        unknown[take] = False
        records.append(dict(record, pixels=int(take.sum())))
    require(not unknown.any(), f"{item['material']}: uncovered print. Add another unobstructed view")
    if 'white' in item:
        target = item['white']
        require(type(target) is int and 1 <= target <= 255, 'Use an 8-bit reference white')
        p = np.percentile(output[alpha > 0], 98.8, axis=0)
        require(min(p) > 0, 'No usable white point')
        output = np.uint8(np.clip(output*float(target)/(.68*p+.32*p.mean()), 0, 255))
    if 'key' in item:
        key = item['key']
        require({'bgr','low','high'} <= key.keys() <= {'bgr','low','high','color'},
                'Use BGR weights and low/high thresholds')
        weights = np.asarray(key['bgr'], dtype='f')
        low, high = key['low'], key['high']
        require(weights.shape == (3,) and np.isfinite(weights).all() and
                np.isfinite([low, high]).all() and low < high, 'Check alpha key')
        opacity = np.clip((output.astype('f') @ weights-low)/(high-low), 0, 1)
        alpha = np.uint8(alpha * opacity)
        require(alpha.max() > 0, 'Alpha key removed the entire print')
        if 'color' in key:
            color = bytes.fromhex(key['color'])
            require(len(color) == 3, 'Use six hex digits for the ink color')
            output[:] = list(color[::-1])
        opaque = False
    return (output if opaque else np.dstack([output,alpha])), records


def collect(video, recipe):
    require(set(recipe) <= {'source_sha256','size','surfaces','vp8_container_matrix'}, 'Unknown recipe field')
    check_source(video, recipe)
    meta, _ = probe(video, decode=False)
    require((meta['matrix'],meta['primaries'],meta['transfer']) == (1,1,1) and meta['range'] in (1,2),
            'Use tagged BT.709 SDR')
    items = recipe['surfaces']
    require(isinstance(items, list) and items, 'Missing surfaces')
    queue = defaultdict(list)
    samples = {}
    for row in items:
        label = row['material']
        require(set(row) <= {'material','size','views','outline','key','white'} and isinstance(label,str) and
                label.strip() and label not in samples and row['views'], 'Unique material and measured views required')
        require(len(row['size']) == 2 and all(type(k) is int and 4 <= k <= 4096 for k in row['size']),
                'Print resolution must be 4..4096 on each side')
        samples[label] = []
        seen = set()
        for view in row['views']:
            i = view['frame']
            require(type(i) is int and i >= 0 and i not in seen, 'Use distinct decoded frames')
            seen.add(i)
            queue[i].append((row,view))
    with av.open(str(video)) as src:
        stream = src.streams.video[0]
        stream.codec_context.thread_count = 4
        stream.codec_context.thread_type = 'AUTO'
        require(stream.sample_aspect_ratio in (None,0,1), 'Use square pixels')
        matrix = rotation = None
        for i, frame in enumerate(src.decode(stream)):
            if i not in queue:
                continue
            require(frame.pts is not None and not frame.is_corrupt and frame.rotation % 90 == 0 and
                    rotation in (None, frame.rotation) and frame.color_range == meta['range'] and
                    [frame.width,frame.height] == meta['size'] and frame.format.name in
                    ('yuv420p','yuv422p','yuv444p','yuvj420p','yuvj422p','yuvj444p'), 'Invalid source view')
            matrix = check_matrix(meta, int(frame.colorspace), matrix, recipe.get('vp8_container_matrix'))
            rotation = frame.rotation
            raw = frame.to_ndarray(format='bgr24', src_colorspace=1, dst_colorspace=1)
            data = np.ascontiguousarray(np.rot90(raw, rotation//90))
            for item, view in queue.pop(i):
                patch, valid, stats = sample(data, view, recipe.get('size', data.shape[1::-1]), item['size'])
                samples[item['material']].append((patch,valid,dict(stats,frame=i,pts=frame.pts)))
            if not queue:
                break
    require(not queue, 'Missing source frames '+str(sorted(queue)))
    return samples, meta['time_base']


def extract(video, recipe, out, bundle=None):
    out = out.resolve()
    bundle = bundle.resolve(strict=True) if bundle is not None else None
    require(not out.exists() and bundle not in out.parents, 'Choose a new directory outside the input bundle')
    scene = load_data(bundle) if bundle else None
    if scene:
        previous = {m['label'] for m in scene['materials'].values() if 'print_sha256' in m}
        require(previous <= {item['material'] for item in recipe['surfaces']},
                'Include previously sampled prints in this recipe to preserve their source records')
    samples, tb = collect(video, recipe)
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'out'
        dest.mkdir()
        entries = {}
        for i, item in enumerate(recipe['surfaces']):
            label = item['material']
            image, sources = combine(item, samples.pop(label))
            slot = None
            if scene:
                matches = [(k,v) for k,v in scene['materials'].items() if v['label'] == label]
                require(len(matches) == 1, 'Expected a unique matching material '+label)
                slot, mat = matches[0]
                require(mat['kind'] in ('solid','cutout') and mat.get('alpha',1.) == 1 and 'screen' not in mat
                        and any(slot in part['slots'] for part in scene['parts']), 'Expected a bound print material')
                require(image.shape[2] == 4 or mat['kind'] != 'cutout', 'Provide the alpha outline for a cutout')
            file = 'Print_'+(slot or f'{i:04d}')+'.png'
            if scene:
                mat.update(tex=file, kind='cutout' if image.shape[2] == 4 else 'solid',rgb=[1.,1.,1.])
            require(cv2.imwrite(str(dest/file), image), 'Could not write '+file)
            entries[label] = dict(texture=file,slot=slot,sha256=source_digest(dest/file),views=sources)
            if scene:
                mat['print_sha256'] = entries[label]['sha256']
        manifest = dict(source=video.name, time_base=tb,recipe=recipe,surfaces=entries)
        if scene:
            keep = {'assembly.fbx', *scene.get('lighting',{}).get('environments',{}).values()}
            changed = {record['slot'] for record in entries.values()}
            for k,m in scene['materials'].items():
                for role in ('tex','normal_tex','rough_tex'):
                    if m.get(role) and not (k in changed and role=='tex'):
                        keep.add(m[role])
                if 'screen' in m:
                    keep.add('Screen_'+k+'.json')
            generated = {p.stem.casefold() for p in dest.iterdir()}
            for name in keep:
                path = (bundle/name).resolve(strict=True)
                require(path.parent == bundle and Path(name).name == name and path.stem.casefold() not in generated,
                        'Invalid file or conflicting source texture '+name)
                shutil.copyfile(path, dest/name)
            (dest/'manifest.json').write_text(json.dumps(scene,allow_nan=False,indent=2),encoding='utf8')
            load_data(dest)
        (dest/'prints.json').write_text(json.dumps(manifest,allow_nan=False,indent=2),encoding='utf8')
        dest.rename(out)
    return manifest


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('video',type=Path)
    p.add_argument('--recipe',type=Path,required=True)
    p.add_argument('--bundle',type=Path,help='Optionally bind labels to an existing packed assembly')
    p.add_argument('--out',type=Path,required=True)
    a = p.parse_args()
    result = extract(a.video,read(a.recipe),a.out,a.bundle)
    print(a.out, len(result['surfaces']), 'prints')
