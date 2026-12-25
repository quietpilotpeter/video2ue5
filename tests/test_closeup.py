"""Offline regression tests. Set BLENDER to a Blender executable for the integration case."""
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
DICE = ROOT / "examples/dice"
sys.path[:0] = [str(SCRIPTS), str(DICE)]
from closeup_mesh import arguments, pieces, save
from compare_details import build, rect
from shape_stats import dimensions, projected, quantiles
from shell import LABELS, shell
from solve import solve


class Geometry(unittest.TestCase):
    def test_numbering_and_remap(self):
        v = np.eye(7,3)
        f = np.array([[4,5,6],[2,3,1],[0,1,2]], dtype=np.int32)
        items = list(pieces(v,f))
        self.assertEqual([r[0] for r in items], [0,1])
        self.assertEqual([len(r[1]) for r in items], [4,3])
        np.testing.assert_array_equal(items[1][2], [[0,1,2]])
        np.testing.assert_array_equal(items[0][1][items[0][2]], v[f[1:]])

    def test_repeated_pieces(self):
        v = np.zeros((12000,3))
        f = np.arange(len(v), dtype=np.int32).reshape(-1,3)
        self.assertEqual(sum(1 for _ in pieces(v, f)), 4000)

    def test_shape_survives_uneven_tessellation(self):
        a = np.array([[0,0,0],[8,0,0],[8,2,0],[0,2,0],[.01,.2,0]],float)
        b = dimensions(a, np.array([[0,1,4],[1,2,4],[2,3,4],[3,0,4]]), np.eye(3))
        self.assertEqual(b['measurement_frame'], 'surface_pca')
        self.assertEqual(b['center_mm'], [4,1,0])
        self.assertAlmostEqual(b['aspect'], 4.)

    def test_projection_clipping(self):
        v = np.array([[-1.5,-.5,0],[.5,.5,0]])
        self.assertEqual(projected(v,np.eye(4),[100,80]), [0.,20.,75.,60.])
        self.assertIsNone(projected(v+4,np.eye(4),[100,80]))
        self.assertIsNone(projected(v,-np.eye(4),[100,80]))

    def test_sparse_stats(self):
        self.assertIsNone(quantiles([{'part':0}], 'axis_similarity'))
        rows = [{'part':0,'a':3},{'part':1,'a':1},{'part':2,'a':None}]
        q = quantiles(rows, "a")
        self.assertEqual(q['min_value_part'], (1,1))
        self.assertEqual(q['p10_p50_p90'][1], 2)

    def test_single_photo_solve(self):
        result = solve()
        self.assertEqual(result['fit_points'],46)
        self.assertLess(result['mean_px'],4.5)
        self.assertEqual(len(result['held_out']),2)
        self.assertLess(max(c['error_px'] for c in result['held_out']),14)

    def test_sealed_mesh_and_size(self):
        fitted = solve()
        self.assertEqual(set(LABELS), {part['name'] for part in fitted['parts']})
        for part in fitted['parts']:
            v,polys,paint = shell(part['name'],fitted['pitch'],16.,part['offsets'])
            edges = Counter((a,b) for f in polys for a,b in zip(f,f[1:]+f[:1]))
            self.assertTrue(all(a != b and n == edges[b,a] == 1 for (a,b),n in edges.items()))
            self.assertEqual(len(paint),len(polys))
            self.assertEqual(set(paint),{0,1})
            self.assertEqual(len(v)-len(edges)//2+len(polys),2)
            tris = np.array([(f[0],f[i],f[i+1]) for f in polys for i in range(1,len(f)-1)])
            yaw = .37
            c,s = np.cos(yaw),np.sin(yaw)
            basis = np.array([[c,-s,0],[s,c,0],[0,0,1.]])
            item = dimensions(np.asarray(v)@basis.T,tris,basis)
            self.assertIsNone(item['long_axis_xyz'])
            self.assertAlmostEqual(item['length_mm'],16)
            # The sides curve inward at the rim of each recessed centre pip.
            np.testing.assert_allclose(item['object_axes_mm'], [16.,16.,16.], rtol=0, atol=.004)

    def test_dice_comparisons(self):
        for base in (ROOT, DICE):
            prefix = 'examples/dice/' if base == ROOT else ''
            for doc in ('README.md', 'README.zh-CN.md'):
                page = (base/doc).read_text(encoding='utf8')
                comparison = next(table for table in page.split('<table>')[1:]
                                  if 'match-preview.webp' in table).split('</table>')[0]
                self.assertEqual(comparison.count('<td width="50%"'), 2)
                self.assertEqual(comparison.count('<th width="50%"'), 2)
                self.assertLess(comparison.index('reference-preview.webp'), comparison.index('match-preview.webp'))
                for label, full in [('reference','reference.jpg'), ('match','match.png')]:
                    self.assertIn(f'href="{prefix}{full}?raw=true"', comparison)
                    self.assertIn(f'src="{prefix}{label}-preview.webp" width="100%"', comparison)
        page = (DICE/'review.html').read_text(encoding='utf8')
        views = json.loads(page.split('id="data">')[1].split('</script>')[0])['views']
        self.assertEqual([view['url'] for view in views], ['reference.jpg', 'match.png'])
        for view in views:
            with Image.open(DICE/view['url']) as image:
                self.assertEqual(image.size, (5413,3609))
                self.assertEqual(list(image.size), view['size'])
                self.assertEqual(view['box'], [0,0,*image.size])
        for name in ('match-preview.webp', 'reference-preview.webp'):
            with Image.open(DICE/name) as image:
                self.assertEqual(image.size, (1350,900))
        for name in ('match.png', 'side.png'):
            with Image.open(DICE/name) as image:
                self.assertFalse(image.text)
                self.assertFalse(image.getexif())


class Files(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.photo = self.root/'参照 #1.png'
        self.image = self.root/'render.png'
        Image.new('RGB',(80,60)).save(self.photo)
        Image.new('RGB',(160,120)).save(self.image)
        self.args = SimpleNamespace(view=[['source',str(self.photo),'full'],
                                         ['candidate',str(self.image),'full']],
                                    region=[],out=self.root/'web/review.html')

    def data(self):
        with redirect_stdout(StringIO()):
            build(self.args)
        html = self.args.out.read_text(encoding='utf-8')
        return json.loads(html.split('id="data">',1)[-1].split('</script>',1)[0])

    def test_paths_and_labels(self):
        label = '</script><b>test</b>'
        self.args.region = [[label,'.1','.2','.4','.5']]
        self.args.view[0][0] = label
        payload = self.data()
        self.assertEqual(payload['regions'][1]['name'],label)
        self.assertIn('%20%231.png', payload['views'][0]['url'])
        self.assertNotIn(label, self.args.out.read_text(encoding='utf-8'))

    def test_rotated_reference(self):
        path = self.root/'rotated.jpg'
        exif = Image.Exif()
        exif[274] = 6
        Image.new('RGB',(60,80)).save(path,exif=exif)
        self.args.view[0][1] = str(path)
        self.assertEqual(self.data()['views'][0]['size'], [80,60])

    def test_rects_and_aspect(self):
        for bad in [(0,0,0,1),(-.1,0,.5,.5),(0,1,1,1),(0,0,float('nan'),1)]:
            with self.assertRaises(ValueError):
                rect(bad,1,1,'invalid')
        self.args.view[0][2:] = ['0','0','70','60']
        with self.assertRaisesRegex(ValueError,'aspect'):
            build(self.args)
        self.assertFalse(self.args.out.exists())

    def test_existing_files(self):
        self.data()
        old = self.args.out.read_bytes()
        with self.assertRaises(ValueError):
            build(self.args)
        self.assertEqual(self.args.out.read_bytes(),old)
        report = SimpleNamespace(out=self.root/'file.json')
        report.out.write_bytes(b'keep')
        with self.assertRaises(FileExistsError):
            save(report, {})
        self.assertEqual(report.out.read_bytes(),b'keep')

    def test_invalid_scale_and_names(self):
        blend = self.root/'input.blend'
        blend.touch()
        argv = ['check','--blend',str(blend),'--object','One','--support','Base',
                '--out',str(self.root/'result.json'),'--tolerance-mm','.01']
        for flags in [['--mm-per-unit','nan'],['--tolerance-mm','-2'],['--object','Base']]:
            with redirect_stderr(StringIO()),patch.object(sys,'argv',argv+flags), self.assertRaises(SystemExit):
                arguments('check',contacts=True)


@unittest.skipUnless(os.getenv('BLENDER'), 'Set BLENDER to run the background editor fixture')
class Background(unittest.TestCase):
    def test_contact_chain_and_gap(self):
        def editor(script,*args,ok=True):
            r = subprocess.run([os.environ['BLENDER'],'-b','--factory-startup','--disable-autoexec',
                                '--python-exit-code','1','--python',str(script),'--',*map(str,args)],
                               stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=140)
            self.assertEqual(r.returncode == 0,ok,r.stdout[-1800:])
        with TemporaryDirectory() as tmp:
            d = Path(tmp)
            model = d/'case.blend'
            editor(ROOT/'tests/blender_closeup.py',model)
            before = sha256(model.read_bytes()).digest()
            report = d/'contacts.json'
            names = ('Grounded','Stack','Gap','Piercing','Pair')
            options = [a for n in names for a in ('--object',n)]
            editor(SCRIPTS/'check_contacts.py','--blend',model,*options,'--support','Base',
                   '--tolerance-mm','.01','--height-check','--fail-on-unconfirmed','--out',report,ok=False)
            data = json.loads(report.read_text(encoding='utf-8'))
            self.assertEqual(data['unconfirmed'],['Gap#0'])
            parts = {row['id']:row for row in data['parts']}
            self.assertEqual(parts['Grounded#0']['status'],'direct')
            self.assertEqual(parts['Stack#0']['via'],'Grounded#0')
            self.assertAlmostEqual(parts['Gap#0']['support_gap_upper_mm'],.2,places=4)
            self.assertLess(parts['Piercing#0']['min_z_clearance_mm'],0.)
            editor(SCRIPTS/'shape_stats.py','--blend',model,'--object','Pair','--out',d/'stats.json')
            shape = json.loads((d/'stats.json').read_text(encoding='utf-8'))
            self.assertEqual(shape['objects']['Pair']['count'],2)
            row = shape['objects']['Pair']['parts'][0]
            self.assertAlmostEqual(row['spacing_mm'],4.,places=4)
            self.assertAlmostEqual(row['axis_similarity'],1.,places=4)
            self.assertTrue(row['frame_box_px'])
            self.assertEqual(sha256(model.read_bytes()).digest(),before)
