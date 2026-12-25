"""A deterministic six-view measurement exercise. No film, network or editor required."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'scripts'))
from languages import add_language
from structure import export
from survey_structure import survey, write


def fixture():
    # The reference measurements come from analytic pinhole projections, independent
    # of the fitting, portal cutting, visibility and scene-export code under test.
    cameras = [[x, -3.8+.105*i, 1.46, 530+3*i] for i, x in enumerate([-.68, -.42, -.16, .1, .39, .68])]
    motion = [[[x, y, z], [[1, 0, 0], [0, 0, 1], [0, -1, 0]], f] for x, y, z, f in cameras]

    def clicks(x, y, z, edge=False):
        rows = []
        for i, (u, v, h, f) in enumerate(cameras):
            j = z+.23*i if edge else z
            rows.append([i, round(480+(x-u)*f/(y-v), 4), round(270+(h-j)*f/(y-v), 4)])
        return rows

    config = dict(size=[960, 540], ref_width=960, holdout=[2, 5])
    basis = dict(**config, origin=clicks(0, 0, 0), x=clicks(1, 0, 0), floor=clicks(0, 4, 0), x_metres=1.)
    tracks = [clicks(.21*x, .33*y, 0) for x in range(-5, 6) for y in range(15)]
    tracks += [clicks(-1.3, .3*y, .2*z) for y in range(15) for z in range(1, 14)]
    tracks += [clicks(.23*x, 5.3, .2*z) for x in range(-5, 6) for z in range(1, 14)]
    anchors = {k: dict(vertical=clicks(x, y, .45, True), z=0) for k, x, y in [
        ('NearL', -1.3, 0), ('NearR', 1.3, 0), ('FarL', -1.3, 5.3), ('FarR', 1.3, 5.3),
        ('DoorL', -1.3, 1.85), ('DoorR', 1.3, 1.85)]}
    anchors.update({k: dict(point=clicks(*p)) for k, p in {
        'Supply': [-.93, 2.7, 2.46], 'Tee': [0, 2.7, 2.46], 'End': [.93, 2.7, 2.46],
        'Branch': [0, 4.8, 2.46], 'Plate': [-.84, 5., 1.46]}.items()})
    anchors['Floor'] = dict(xyz=[0, 2.65, -.08], note='Assumed slab thickness')
    walls = [dict(name=k, a=a, b=b, z=[0, 2.8], thickness=.14) for k, a, b in [
        ('West', 'NearL', 'FarL'), ('East', 'NearR', 'FarR'), ('Back', 'FarL', 'FarR'),
        ('Partition', 'DoorL', 'DoorR')]]
    walls[-1]['openings'] = [dict(name='Passage', along=[.74, 1.86], z=[0, 2.22])]
    boxes = [dict(name='Slab', anchor='Floor', size=[2.8, 5.5, .16]),
             dict(name='Box', anchor='Plate', offset=[0, .045, 0], size=[.22, .09, .32])]
    routes = [dict(name='Feed', diameter=.08, degree=dict(Supply=1, Tee=3, End=1, Branch=1),
                   edges=[['Supply', 'Tee'], ['Tee', 'End'], ['Tee', 'Branch']])]
    rows = []
    for i, (x, y, h, f) in enumerate(cameras):
        for scanline in (414, 449):
            rows.append([i, scanline, *[round(480+(edge-x)*(scanline-270)/h, 3) for edge in (-1.3, 1.3)]])
    spec = dict(**config, tolerance_px=1., anchors=anchors, walls=walls, boxes=boxes, routes=routes,
                contacts=[dict(objects=['Slab', 'West_0'], gap_m=[-.002, .002])],
                spans=[dict(name='FloorWidth', left=['NearL', 'FarL'], right=['NearR', 'FarR'], marks=rows)],
                visibility=[dict(target='Plate', views=[[0, 'Partition_3'], [2, 'blocked'], [5, 'clear']])])
    return motion, basis, tracks, spec


def inventory():
    # Independent source observations. Never compute these from the candidate model.
    views = []
    for i, x in [(2, -.16), (5, .68)]:
        f, dist = 530+3*i, 1.85+3.8-.105*i
        views.append([i, *[[480+(u-x)*f/dist, 270+(1.46-z)*f/dist]
                           for u,z in [(-.56,0), (.56,0), (.56,2.22), (-.56,2.22)]]])
    return dict(source='Passage analytic reference, original dimensions', holdout=[2, 5], tolerance_px=1.,
                walls=['West', 'East', 'Back', 'Partition'], boxes=['Slab', 'Box'],
                openings=dict(Passage=dict(wall='Partition', size_m=[1.12, 2.22], tolerance_m=.002, views=views)),
                routes=dict(Feed=[['Tee','Supply'], ['End','Tee'], ['Branch','Tee']]),
                diameters=dict(Feed=dict(diameter_m=.08, tolerance_m=.002)),
                bounds=dict(Box=dict(center_m=[-.84,5.045,1.46],size_m=[.22,.09,.32],yaw=0,
                                     tolerance_m=.002,tolerance_deg=.1),
                            Back=dict(center_m=[0,5.3,1.4],size_m=[2.6,.14,2.8],yaw=0,
                                      tolerance_m=.002,tolerance_deg=.1)),
                visibility=[dict(target='PanelFace', xyz=[-.84, 4.99, 1.46], views=[[2,'blocked'], [5,'clear']])],
                positions={k:dict(xyz=xyz, tolerance_m=.01) for k,xyz in (
                    ('Supply',[-.93,2.7,2.46]), ('Tee',[0,2.7,2.46]),
                    ('End',[.93,2.7,2.46]), ('Branch',[0,4.8,2.46]))})


def run(out, lang='auto'):
    motion, basis, tracks, spec = fixture()
    aligned, result = survey(motion, basis, tracks)
    # Recognize this measured corner from the survey, with separate check clicks.
    marks = [[i, round(480+(-1.3-x)*f/(5.3-y), 4), round(270+h*f/(5.3-y), 4)]
             for i in basis['holdout'] for (x, y, h), _, f in [motion[i]]]
    if len(result['candidates']) != 3:
        raise ValueError('Expected three planes in this fixture')
    spec['anchors']['FarL'] = dict(planes=[0, 1, 2], marks=marks)
    out.mkdir(parents=True, exist_ok=False)
    for k, value in [('basis', basis), ('motion', aligned), ('structure', spec), ('survey', result)]:
        write(out/(k+'.json'), value)
    write(out/'evidence.json', inventory())
    return export(aligned, spec, out/'blockout', lang, result, inventory())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    add_language(parser)
    args = parser.parse_args()
    result = run(args.out, args.lang)
    raise SystemExit(0 if result['status'] == 'pass' else 1)
