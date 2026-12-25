"""Exercise a real video -> timed screen bundle without requiring an editor."""
from fractions import Fraction
from pathlib import Path
import json
import sys
import tempfile
import unittest

import av
import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from import_bundle import load_data
from normalize import normalize
from screen_atlas import attach, fill_patches, rectify, track_frames
from screen_layout import layout, target


def mark(frame=0, x=10):
    return dict(frame=frame, quad=[[x, 8], [x+60, 8], [x+60, 48], [x, 48]])


class Geometry(unittest.TestCase):
    def test_sizing(self):
        grid = layout(488, [512, 256], 6)
        self.assertEqual((grid['columns'], grid['rows']), (16, 32))
        for args in ((513, [512, 256], 6), (12, [200, 64], 5), (1, [32, 32], 16), (0, [16, 32], 3)):
            with self.assertRaises(ValueError):
                layout(*args)

    def test_interpolation_and_hidden(self):
        keys = track_frames(dict(size=[100, 60], keys=[mark(), mark(4, 30)], hidden=[[1, 2]]),
                            5, [200, 120])
        self.assertIsNone(keys[1])
        np.testing.assert_equal(keys[2][0][0], [40, 16])
        np.testing.assert_equal(keys[-1][0][2], [180, 96])
        self.assertFalse(rectify(None, None, layout(5, [32, 16], 3), 1).any())

    def test_full_frame_foldover_and_timing_errors(self):
        for keys in ([dict(frame=0, quad=[[0, 0], [99, 0], [99, 59], [0, 59]])],
                     [dict(frame=0, quad=[[-5, -5], [105, -5], [105, 65], [-5, 65]])],
                     [dict(frame=0, quad=[[3, 6], [44, 45], [44, 6], [3, 45]])],
                     [mark(1), mark(0)], [mark(), mark()], [mark(), mark(1)],
                     [dict(**mark(), visible=[.5, 0, .2, 1])]):
            with self.subTest(keys=keys), self.assertRaises(ValueError):
                track_frames(dict(keys=keys), 3, [100, 60])

    def test_visible_area_and_offscreen(self):
        frame = np.full((60, 100, 3), [40, 81, 45], np.uint8)
        frame[:, 41:] = [255, 0, 255]
        key = track_frames(dict(keys=[dict(**mark(), visible=[0, 0, .5, 1])]), 1, [100, 60])[0]
        atlas = rectify(frame, key, layout(1, (64, 32), 3), 1)
        self.assertTrue(np.all(atlas[:, :31] == [40, 81, 45]))
        self.assertFalse(atlas[:, 42:].any())
        off = track_frames(dict(keys=[mark(0, 49)]), 1, [100, 60])[0]
        with self.assertRaisesRegex(ValueError, 'outside'):
            rectify(frame, off, layout(1, (32, 32), 3), 1)

    def test_fill_only_unknown_and_only_measured_content(self):
        grid = layout(2, [32, 32], 3)
        keys = track_frames(dict(keys=[dict(**mark(), visible=[0, 0, .5, 1]),
                                        dict(**mark(1), visible=[0, 0, .8, 1])]), 2, [100, 60])
        atlas = np.hstack([rectify(np.full((60, 100, 3), v, np.uint8), k, grid, 1)
                           for v, k in zip((80, 142), keys)])
        original = atlas[:, 32:].copy()
        patch = dict(source=1, frames=[0, 2], uv=[.2, 0, .8, 1])
        fill_patches(atlas, keys, grid, [patch])
        self.assertTrue(np.all(atlas[:, 12] == 80))
        self.assertTrue(np.all(atlas[:, 22] == 142))
        self.assertFalse(atlas[:, 28].any())
        np.testing.assert_equal(original, atlas[:, 32:])
        with self.assertRaisesRegex(ValueError, 'measured'):
            fill_patches(atlas, keys, grid, [dict(patch, uv=[.1, 0, .95, 1])])

    def test_model_corners_follow_translation_and_lens(self):
        cam = dict(width=160, height=90, motion=[[[0, 0, 0], np.eye(3), f] for f in (480, 960)])
        track = dict(corners_m=[[-1, -.5, 5], [1, -.5, 5], [1, .5, 5], [-1, .5, 5]])
        keys = track_frames(track, 2, [320, 180], cam, [[0, 0, 0], [.5, 0, 0]])
        np.testing.assert_allclose(keys[0][0][0], [128, 74])
        np.testing.assert_allclose(keys[1][0][2], [256, 122])
        with self.assertRaisesRegex(ValueError, 'crosses the camera'):
            track_frames(track, 2, [320, 180], cam, [[0, 0, 0], [0, 0, -6]])
        with self.assertRaisesRegex(ValueError, 'either'):
            track_frames(dict(track, keys=[mark()]), 2, [320, 180], cam)

    def test_resized_full_frame_is_still_forbidden(self):
        track = dict(size=[100, 60], keys=[dict(frame=0, quad=[[0, 0], [99, 0], [99, 59], [0, 59]])])
        with self.assertRaisesRegex(ValueError, 'Full-frame'):
            track_frames(track, 1, [1000, 600])

    def test_order_and_corner_colours(self):
        quad = [[12, 8], [83, 10], [80, 53], [18, 45]]
        key = track_frames(dict(keys=[dict(frame=0, quad=quad)]), 1, [100, 60])[0]
        frame = np.zeros((60, 100, 3), np.uint8)
        for i, (x, y) in enumerate(quad):
            frame[y-2:y+3, x-2:x+3] = 30*(i+1)
        image = rectify(frame, key, layout(1, [64, 32], 4), 1)
        self.assertEqual([image[y, x, 0] for y, x in ((0, 0), (0, -1), (-1, -1), (-1, 0))],
                         [30, 60, 90, 120])


class Bundle(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.w = Path(tmp.name).resolve()
        self.bundle = self.w/'base'
        self.bundle.mkdir()
        self.slot = 'V2U_0001'
        self.scene = dict(version=1, parts=[dict(name='SM_0001_Sign', slots=[self.slot])],
                          camera=dict(fps=24, width=100, height=60,
                                      motion=[[[0, 0, 0], np.eye(3).tolist(), 480.]]*6),
                          materials={self.slot: dict(kind='unlit', alpha=1., rgb=[1., 1., 1.], tex=None,
                                                     label='Ad', emit=2., rough=.2, metal=0.)}, lighting={})
        (self.bundle/'assembly.fbx').write_bytes(b'fixture')
        (self.bundle/'manifest.json').write_text(json.dumps(self.scene), encoding='utf8')
        (self.bundle/'private.log').write_text('local', encoding='utf8')
        self.video = self.w/'input.mp4'
        self.time = self.w/'timing'
        self.out = self.w/'screen'
        self.track = dict(material='Ad', keys=[mark()])

    def clip(self):
        with av.open(str(self.video), 'w') as dst:
            stream = dst.add_stream('libx264', rate=12)
            c = stream.codec_context
            c.width, c.height, c.pix_fmt = 100, 60, 'yuv420p'
            c.colorspace = c.color_primaries = c.color_trc = c.color_range = 1
            for i in range(4):
                pixels = np.full((60, 100, 3), 15, np.uint8)
                pixels[5:55, 5:85, i % 3] = 226
                frame = av.VideoFrame.from_ndarray(pixels, format='rgb24').reformat(
                    format='yuv420p', src_colorspace=1, dst_colorspace=1)
                frame.pts, frame.time_base = i, Fraction(1, 12)
                for packet in stream.encode(frame):
                    dst.mux(packet)
            for packet in stream.encode():
                dst.mux(packet)
        normalize(self.video, self.time, Fraction(24), start=Fraction(1, 12))

    def attach(self):
        return attach(self.video, self.time, self.track, self.bundle, self.out, [64, 32], 3)

    def test_source_clock_and_transfer(self):
        self.clip()
        meta = self.attach()
        scene = load_data(self.out)
        self.assertFalse((self.out/'private.log').exists())
        self.assertEqual(self.scene, load_data(self.bundle))
        self.assertEqual([f['source_index'] for f in meta['frames']], [1, 1, 2, 2, 3, 3])
        spec = scene['materials'][self.slot]
        path = self.out/spec['tex']
        with Image.open(path) as image:
            colors = np.asarray(image)
        for i in range(6):
            row, col = divmod(i, spec['screen']['columns'])
            self.assertEqual(np.argmax(colors[32*row+16, 64*col+32]), (i//2+1) % 3)
        with self.assertRaisesRegex(ValueError, 'fresh'):
            self.attach()
        path.write_bytes(b'bad texture')
        with self.assertRaisesRegex(ValueError, 'checksum'):
            load_data(self.out)

    def test_mismatched_timing_no_partial_output(self):
        self.clip()
        (self.time/'source_map.json').write_text(json.dumps([0]*6), encoding='utf8')
        with self.assertRaisesRegex(ValueError, 'Source map'):
            self.attach()
        self.assertFalse(self.out.exists())

    def test_shared_material_and_ambiguous_target(self):
        self.scene['parts'].append(dict(name='SM_0002_Glass', slots=[self.slot]))
        with self.assertRaisesRegex(ValueError, 'dedicated'):
            target(self.scene, self.slot)
        self.scene['parts'].pop()
        self.scene['materials'][self.slot]['kind'] = 'solid'
        with self.assertRaisesRegex(ValueError, 'unlit'):
            target(self.scene, self.slot)
        self.track['material'] = 'Other'
        with self.assertRaisesRegex(ValueError, 'label'):
            self.attach()


if __name__ == '__main__':
    unittest.main()
