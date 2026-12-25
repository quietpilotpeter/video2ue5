"""Exercise the clock, occlusions and source identity on small local fixtures."""
import json
from fractions import Fraction
from pathlib import Path
import sys
import unittest

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'scripts'), str(ROOT/'tests')]
import test_screens as screen
from footage import index_by_time, source_digest
from import_bundle import load_data
from print_textures import extract, sample, combine
from screen_layout import automatic_tile, layout


class SourceTests(unittest.TestCase):
    def setUp(self):
        b = self.b = screen.Bundle()
        b.setUp()
        self.addCleanup(b.doCleanups)
        b.clip()
        self.item = dict(material='Ad', size=[48,32], views=[screen.mark(1),screen.mark(2)])
        self.recipe = dict(source_sha256=source_digest(b.video),surfaces=[self.item])

    def test_changed_original_same_mappings(self):
        # Keep every timestamp and pixel valid, but change the file identity.
        with self.b.video.open('ab') as f:
            f.write(b'\0\0\0\x08free')
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            self.b.attach()
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            extract(self.b.video,self.recipe,self.b.out)
        self.assertFalse(self.b.out.exists())

    def test_old_timing_must_be_reindexed(self):
        p = self.b.time/'manifest.json'
        d = json.loads(p.read_text(encoding='utf8'))
        del d['source_sha256']
        p.write_text(json.dumps(d),encoding='utf8')
        with self.assertRaisesRegex(ValueError,'fingerprint'):
            self.b.attach()

    def test_print_binding_and_checksum(self):
        b = self.b
        b.scene['materials'][b.slot]['kind'] = 'solid'
        (b.bundle/'manifest.json').write_text(json.dumps(b.scene))
        self.item['outline'] = [[0,0],[1,0],[.8,1],[.15,1]]
        result = extract(b.video, self.recipe, b.out, b.bundle)
        tex = result['surfaces']['Ad']['texture']
        self.assertEqual(result['surfaces']['Ad']['slot'], b.slot)
        self.assertFalse((b.out/'private.log').exists())
        self.assertEqual(load_data(b.out)['materials'][b.slot]['kind'], 'cutout')
        p = b.out/tex
        self.assertEqual(cv2.imread(str(p),-1).shape,(32,48,4))
        with self.assertRaisesRegex(ValueError, 'new directory'):
            extract(b.video,self.recipe,b.out,b.bundle)
        p.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'checksum'):
            load_data(b.out)

    def test_cannot_reuse_screen_for_print(self):
        b = self.b
        with self.assertRaisesRegex(ValueError,'bound print'):
            extract(b.video,self.recipe,b.out,b.bundle)
        self.assertFalse(b.out.exists())

    def test_no_whole_frame(self):
        self.item['views'][0]['quad'] = [[0,0],[99,0],[99,59],[0,59]]
        with self.assertRaisesRegex(ValueError,'Full-frame'):
            extract(self.b.video,self.recipe,self.b.out)

    def test_mask_and_second_view(self):
        size = self.item['size']
        im = np.full((60,100,3), 90, np.uint8)
        other = np.full_like(im,140)
        view = dict(screen.mark(),exclude=[[[.5,0],[1,0],[1,1],[.5,1]]])
        one = sample(im,view,[100,60],size)
        two = sample(other,screen.mark(),[100,60],size)
        with self.assertRaisesRegex(ValueError,'uncovered'):
            combine(self.item, [one])
        result, records = combine(self.item, [one,two])
        self.assertEqual([int(result[5,i,0]) for i in (2,42)], [90,140])
        self.assertEqual(sum(k['pixels'] for k in records),48*32)

    def test_sharpest_and_linear_light(self):
        im = np.zeros((60,100,3),np.uint8)
        im[:,::4] = 160
        blur = cv2.GaussianBlur(im,(9,9),2)
        parts = [sample(a,screen.mark(),[100,60],self.item['size']) for a in [blur,im]]
        self.assertGreater(parts[1][2]['score'],parts[0][2]['score'])
        p = sample(np.full_like(im,100),dict(screen.mark(),light=[.5,1,1,.5]),[100,60],[32,32])[0]
        self.assertGreater(p[5,0,0], p[5,-1,0])

    def test_auto_respects_cap(self):
        for n, w in [(488,512),(512,512),(513,256),(2048,256),(2049,128),(32768,64)]:
            tile = automatic_tile(n,6)
            self.assertEqual(tile[0], w)
            grid = layout(n,tile,6)
            self.assertGreaterEqual(grid['rows']*grid['columns'],n)
        with self.assertRaises(ValueError):
            automatic_tile(32769,6)


class TerminalExposure(unittest.TestCase):
    def test_step_eight_repeated_endpoint(self):
        from densify import key_gap, interval
        self.assertEqual(key_gap([0,8,17], list(range(17))+[16]),8)
        self.assertEqual(key_gap([0,8,17], list(range(18))),9)
        self.assertEqual(list(interval(0, 2, {}, {}, [1,2,2])), [])

    def test_repeated_last_frame(self):
        try:
            from solve_camera import pick
        except ModuleNotFoundError as e:
            if e.name == 'pycolmap':
                self.skipTest('Optional solver')
            raise
        ids,_ = index_by_time(list(range(78)),Fraction(1,24),78,Fraction(30))
        self.assertEqual(ids[-2:], [77,77])
        selected = pick(ids,0,97,6,[])
        self.assertEqual(selected[77],97)
        self.assertEqual(len(selected),len({ids[i] for i in selected.values()}))
