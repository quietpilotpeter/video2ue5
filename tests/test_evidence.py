"""Changes to the model never rewrite the independent source inventory."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'scripts')]
from examples.passage.run import fixture, inventory
from structure import audit
from survey_structure import read


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.m, _, _, self.s = fixture()
        self.e = inventory()

    def report(self):
        return audit(self.m, self.s, evidence=self.e)[1]

    def failed(self):
        report = self.report()
        self.assertEqual(report['status'], 'fail')
        return {k['kind'] for k in report['checks'] if not k['ok']}

    def test_unchanged_reference(self):
        before = deepcopy(self.s), deepcopy(self.e)
        self.assertEqual(self.report()['status'], 'pass')
        self.assertEqual(before, (self.s, self.e))
        self.assertEqual(audit(self.m, self.s)[1]['status'], 'review')

    def test_independent_clicks_check_supplied_anchor_without_refitting(self):
        self.e['anchor_marks'] = {'Floor': [[2, 493.74, 402.28]]}
        report = self.report()
        row, = [x for x in report['checks'] if x['kind'] == 'point' and x.get('independent')]
        self.assertEqual((report['status'], row['frame'], row['holdout']), ('pass', 2, True))
        self.s['anchors']['Floor']['xyz'][0] += .1
        self.assertIn('point', self.failed())
        self.assertEqual(self.report()['anchors']['Floor'][0], .1)

    def test_marks_cover_a_previously_unobserved_frame(self):
        self.m.append(deepcopy(self.m[2]))
        self.m[-1][0][0] += .02
        self.s['holdout'].append(6)
        self.e['holdout'].append(6)
        self.assertEqual(self.report()['status'], 'review')
        self.assertNotIn(6, self.report()['checked_holdout'])
        self.e['anchor_marks'] = {'Floor': [[6, 1, 1]]}
        report = self.report()
        self.assertIn(6, report['checked_holdout'])
        self.assertEqual(report['status'], 'fail')
        self.e['anchor_marks']['Floor'][0][1:] = [492.03, 402.28]
        self.assertEqual(self.report()['status'], 'pass')

    def test_inventory_marks_cannot_change_or_leak(self):
        from structure import lock_reference
        self.e['anchor_marks'] = {'Floor': [[2, 493.74, 402.28]]}
        before = self.report()
        self.e['anchor_marks']['Floor'][0][1] += .05
        with self.assertRaisesRegex(ValueError, 'baseline'):
            lock_reference(before, self.m, self.s, self.e)
        for marks in ({'Floor': [[1,1,1]]}, {'Floor': [[2,1,1]]*2}, {'Ghost': [[2,1,1]]},
                      {'Floor': [[2,9999,0]]}, {'Floor': []}, []):
            self.e['anchor_marks'] = marks
            with self.subTest(marks=marks), self.assertRaises(ValueError):
                self.report()

    def test_shrunken_opening_with_correct_proxy_span(self):
        self.s['walls'][-1]['openings'][0]['along'] = [1.02, 1.58]
        self.assertEqual(self.failed(), {'dimensions', 'aperture'})

    def test_lowered_lintel(self):
        self.s['walls'][-1]['openings'][0]['z'][1] = 1.56
        self.assertIn('aperture', self.failed())

    def test_shift_without_size_change(self):
        self.s['walls'][-1]['openings'][0]['along'] = [.65,1.77]
        self.assertIn('aperture', self.failed())

    def test_whole_run_missing(self):
        del self.s['routes']
        self.assertIn('inventory', self.failed())

    def test_missing_wall_and_removed_visibility_query(self):
        self.s['walls'].pop()
        self.s['visibility'] = []
        self.assertIn('inventory', self.failed())

    def test_rewritten_ports_do_not_change_reference(self):
        self.s['routes'][0].update(edges=[['Supply','End'],['End','Tee'],['End','Branch']],
                                   degree=dict(Supply=1, End=3, Tee=1, Branch=1))
        self.assertEqual(self.failed(), {'topology'})

    def test_correct_anchor_wrong_model(self):
        self.s['boxes'][1]['size'][0] += .03
        self.assertIn('bounds', self.failed())

    def test_same_wall_name_wrong_height(self):
        self.s['walls'][2]['z'][1] -= .3
        self.assertEqual(self.failed(), {'bounds'})

    def test_same_route_wrong_diameter(self):
        self.s['routes'][0]['diameter'] = .05
        self.assertEqual(self.failed(), {'diameter'})

    def test_occlusion_stays_fixed_when_candidate_drops_views(self):
        self.s['visibility'] = []
        self.s['boxes'].append(dict(name='Obstacle', anchor='Plate', offset=[.15,-.8,0], size=[.52,.08,.8]))
        self.e['boxes'].append('Obstacle')
        self.assertIn('visibility',self.failed())

    def test_duplicate_position_is_not_another_view(self):
        self.m[5] = deepcopy(self.m[2])
        self.e['openings']['Passage']['views'][1][1:] = deepcopy(self.e['openings']['Passage']['views'][0][1:])
        self.assertTrue(any('two reserved views' in warning for warning in self.report()['warnings']))

    def test_do_not_move_goalposts(self):
        from structure import lock_reference
        original = self.report()
        lock_reference(original,self.m,self.s,self.e)
        self.e['routes']['Feed'].pop()
        with self.assertRaisesRegex(ValueError,'baseline'):
            lock_reference(original,self.m,self.s,self.e)

    def test_object_replaced(self):
        self.s['boxes'][1]['name'] = 'Another'
        self.assertIn('inventory', self.failed())

    def test_legacy_anchor_is_untraced(self):
        self.s['anchors']['Floor'].pop('note')
        result = self.report()
        self.assertEqual(result['untraced'], ['Floor'])
        self.assertEqual(result['status'], 'review')

    def test_measurements_cannot_leak(self):
        self.e['openings']['Passage']['views'][0][0] = 1
        with self.assertRaisesRegex(ValueError,'reserved'):
            self.report()

    def test_single_holdout_does_not_certify(self):
        self.e['openings']['Passage']['views'].pop()
        self.assertEqual(self.report()['status'], 'review')

    def test_source_bound_jambs(self):
        self.s['anchors'].update(Bottom=dict(xyz=[-.56,1.85,0],note='known left'),
                                  Top=dict(xyz=[.56,1.85,2.22],note='known right'))
        self.s['walls'][-1]['openings'] = [dict(name='Passage',jambs=['Bottom','Top'],max_offset_m=.01)]
        self.assertEqual(self.report()['status'], 'pass')
        self.s['anchors']['Top']['xyz'][1] += .1
        with self.assertRaisesRegex(ValueError,'measured wall'):
            self.report()


class CorridorTests(unittest.TestCase):
    def setUp(self):
        folder = ROOT/'examples/corridor'
        self.motion = read(folder/'source.json')['motion']
        self.spec, self.e = (read(folder/p) for p in ['structure.json','evidence.json'])

    def check(self):
        return audit(self.motion, self.spec, evidence=self.e)

    def test_real_case_no_leakage(self):
        a, r = self.check()
        self.assertEqual(r['status'], 'pass')
        self.assertEqual(len(a['objects']), 3)
        self.assertEqual(len([v for v in r['checks'] if v['kind']=='aperture']), 16)
        self.e['openings']['Exit']['views'][1][2][0] -= 45
        b, changed = self.check()
        self.assertEqual(changed['status'], 'fail')
        self.assertEqual(a,b)
        self.assertNotEqual(changed['evidence']['sha256'],r['evidence']['sha256'])

    def test_repeated_reserved_exposure_cannot_enter_fit(self):
        from survey_structure import training
        self.motion[1] = deepcopy(self.motion[0])
        self.motion[3] = deepcopy(self.motion[5])
        self.assertEqual(training([[1,5,5],[3,5,5],[5,5,5]],self.motion,self.spec), [[3,5,5]])
        with self.assertRaisesRegex(ValueError, 'reserved exposure'):
            self.check()

    def test_no_training_on_reserved(self):
        self.spec['fitted_walls'][0]['views'][0][0] = 0
        with self.assertRaisesRegex(ValueError, 'reserved'):
            self.check()

    def test_no_leak_after_measured_wall_replaced_with_numbers(self):
        a, report = self.check()
        left, right = [report['anchors'][k] for k in ['BackWall_A','BackWall_B']]
        self.spec.pop('fitted_walls')
        self.spec['anchors'] = dict(A=dict(xyz=left,note='fit'),B=dict(xyz=right,note='fit'))
        self.spec['walls'] = [dict(name='BackWall',a='A',b='B',z=[.05,2.6],thickness=.22,
                                   openings=[dict(name='Exit',along=[.38,1.63],z=[.15,1.75])])]
        self.assertEqual(self.check()[1]['status'], 'fail')
