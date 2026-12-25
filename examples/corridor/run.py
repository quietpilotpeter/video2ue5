"""Reproduce the measured exit from eight CC0 views. Optionally overlay the exact original frames."""
import argparse
from pathlib import Path
import sys

import av
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]/'scripts'))
from footage import source_digest, require
from languages import add_language, is_chinese
from structure import export
from survey_structure import read, write


def extract(path, src, folder):
    require(source_digest(path) == src['sha256'], 'Use the original Commons file, not a transcode')
    requested = {v['decoded']: (i, v['pts']) for i, v in enumerate(src['frames'])}
    folder.mkdir()
    with av.open(str(path)) as c:
        stream = c.streams.video[0]
        stream.codec_context.thread_count = 4
        stream.codec_context.thread_type = 'AUTO'
        require(str(stream.time_base) == src['time_base'], 'Time base mismatch')
        for index, frame in enumerate(c.decode(stream)):
            if index not in requested:
                continue
            i, stamp = requested.pop(index)
            require(frame.pts == stamp and not frame.is_corrupt and not frame.rotation and
                    [frame.width, frame.height] == src['size'], 'Wrong source frame')
            pixels = frame.reformat(width=864, height=1536, format='rgb24', src_colorspace=1, dst_colorspace=1)
            Image.fromarray(pixels.to_ndarray()).save(folder/f'f{i:08}.jpg', quality=96)
            if not requested:
                break
    require(not requested, 'Missing original frames')


def run(out, video=None, lang='auto'):
    source = read(HERE/'source.json')
    spec = read(HERE/'structure.json')
    evidence = read(HERE/'evidence.json')
    require(evidence['source'] == source['filename'], 'Wrong inventory')
    out.mkdir(parents=True, exist_ok=False)
    if video:
        extract(video, source, out/'frames')
    write(out/'motion.json', source['motion'])
    report = export(source['motion'], spec, out/'blockout', lang, evidence=evidence, local_frames=bool(video))
    errors = [row['error_px'] for row in report['checks'] if row['kind']=='aperture']
    print('留出角点最大误差' if is_chinese(lang) else 'Maximum reserved corner error',
          '%.2f px' % max(errors) if errors and None not in errors else 'n/a')
    print(('原片参考帧已加载' if is_chinese(lang) else 'Source overlays loaded') if video else
          ('仅使用预先标注和机位' if is_chinese(lang) else 'Stored marks and poses only'))
    return report


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, help='Local copy of the original WebM')
    p.add_argument('--out', type=Path, required=True)
    add_language(p)
    a = p.parse_args()
    raise SystemExit(0 if run(a.out, a.source, a.lang)['status'] == 'pass' else 1)
