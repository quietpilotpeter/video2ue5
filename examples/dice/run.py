"""Reproduce the annotated fit and offline viewer, optionally rebuilding the Blender study."""
import argparse
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parents[1] / 'scripts'
REGIONS = [
    ("Rims · 圆角", .634, .060, .29, .26),
    ("Pips · 凹点", .358, .125, .228, .258),
    ("Support · 支撑", .273, .312, .352, .178),
    ("Refraction · 折射", .403, .447, .281, .372),
    ("Shadows · 投影", .115, .685, .833, .265),
]


def call(*args):
    subprocess.run([str(v) for v in args], check=True)


def read(p):
    return json.loads(p.read_text(encoding='utf-8'))


def rebuild(blender, out, data, optix):
    def run(script, *args):
        call(blender, '-b', '--factory-startup', '--disable-autoexec', '--python-exit-code', 1,
             '--python', script, '--', *args)
    shot = out / 'scene'
    run(HERE/'build.py', '--layout', out/'layout.json', '--out', shot,
        '--samples', 64, '--side', *(['--optix'] if optix else []))
    objects = [item['name'] for item in data['parts']]
    args = ['--blend', shot/'dice.blend'] + [a for n in objects for a in ('--object', n)]
    run(SCRIPTS/'shape_stats.py', *args, '--out', out/'shape.json')
    run(SCRIPTS/'check_contacts.py', *args, '--support', 'Paper', '--tolerance-mm', .012,
        '--height-check', '--fail-on-unconfirmed', '--out', out/'contacts.json')
    contacts = read(out/'contacts.json')
    stats = read(out/'shape.json')
    if contacts['counts'] != {'direct': 4, 'linked': 2}:
        raise ValueError('Check the support paths')
    status = {row['id']:row['status'] for row in contacts['parts']}
    for item in data['parts']:
        name = item['name']
        obj = stats['objects'][name]
        expected = 'linked' if item['layer'] else 'direct'
        if status.get(name+'#0') != expected or obj['count'] != 1:
            raise ValueError('Unexpected shell or contact for '+name)
        row = obj['parts'][0]
        if not row['frame_box_px'] or any(abs(x-data['edge_mm_assumed']) > .01
                                           for x in row['object_axes_mm']):
            raise ValueError('Check units and camera for '+name)
    print('Six shells checked. Four direct, two linked.')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--lang', choices=('auto', 'zh-CN', 'en'), default='auto')
    ap.add_argument('--out', required=True, type=Path, help='new folder')
    ap.add_argument('--blender', type=Path, help='path to Blender for a fresh model and renders')
    ap.add_argument('--optix', action='store_true', help='explicitly request OptiX for this render')
    a = ap.parse_args()
    if a.optix and not a.blender:
        ap.error('--optix also needs --blender')
    if a.blender and not a.blender.is_file():
        ap.error('--blender must name a file')
    out = a.out.resolve()
    if out.exists() or a.out.is_symlink():
        ap.error('choose a new output directory')
    out.mkdir(parents=True)
    call(sys.executable, '-B', HERE/'solve.py', '--out', out/'layout.json')
    data = read(out/'layout.json')
    if not math.isfinite(data['mean_px']) or data['mean_px'] > 8:
        raise ValueError('Check the fitted camera')
    shot = out/'scene'
    if a.blender:
        rebuild(a.blender.resolve(), out, data, a.optix)
    else:
        print('Using the included renders. No Blender evaluation in this run.')
        shot.mkdir()
        for name in ('match.png', 'side.png'):
            shutil.copyfile(HERE/name, shot/name)
    shutil.copyfile(HERE/'reference.jpg', out/'reference.jpg')
    args = [s for region in REGIONS for s in ('--region', *region)]
    call(sys.executable, '-B', SCRIPTS/'compare_details.py',
         '--lang', a.lang, '--paired-labels', '--view', 'Photo · 实拍', out/'reference.jpg', 'full',
         '--view', 'Cycles · Cycles 重建', shot/'match.png', 'full', *args,
         '--out', out/'review.html')
    print('Fitted', data['fit_points'], 'marks. Mean error %.2f px.' % data['mean_px'])
    print('Held-out point errors in annotation pixels',
          [round(r['error_px'], 2) for r in data['held_out']])
    print('Open', out/'review.html')


if __name__ == '__main__':
    main()
