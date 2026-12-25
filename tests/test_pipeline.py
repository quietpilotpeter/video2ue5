"""Functional and negative checks. All generated files stay in temporary directories."""
import copy
import importlib.util
import json
import os
from fractions import Fraction
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT/"scripts"))
import demo
import build_scene
import check_views
from fit_point import fit
from footage import check, index_by_time, probe
from make_slider import chapters
from scan_luma import intervals, review_windows
from ue_look import bounds_for, camera_at
from wipe import curve

# Keep media checks independent of local footage and release contents.
def setUpModule():
    import av
    global DATA
    tmp = tempfile.TemporaryDirectory()
    unittest.addModuleCleanup(tmp.cleanup)
    DATA = Path(tmp.name).resolve(strict=True)  # Expand Windows short TEMP aliases.
    for index, file in enumerate(('source.mp4', 'ue.mp4')):
        with av.open(str(DATA/file), 'w') as output:
            s = output.add_stream('libx264', rate=30)
            c = s.codec_context
            c.width, c.height, c.pix_fmt = 1280, 960, 'yuv420p'
            c.colorspace = c.color_primaries = c.color_trc = c.color_range = 1
            c.options = {'preset': 'ultrafast', 'crf': '18'}
            yuv = np.full((1440, 1280), 128, np.uint8)
            for i in range(494):
                yuv[:960, :] = 64+index*64
                yuv[200:500, i:i+180] = 190
                frame = av.VideoFrame.from_ndarray(yuv, format='yuv420p')
                frame.pts = i
                frame.time_base = Fraction(1, 30)
                for packet in s.encode(frame):
                    output.mux(packet)
            for packet in s.encode():
                output.mux(packet)


class PortraitInput(unittest.TestCase):
    def test_vp8_matrix(self):
        from normalize import check_matrix
        row = dict(codec="vp8",matrix=1,primaries=1,transfer=1)
        self.assertEqual(check_matrix(row,1,None,False),1)
        self.assertEqual(check_matrix(row,5,5,True),5)
        for tags,code,first,opt in ((row,5,None,False),(row,6,None,True),
                                    (dict(row,codec="vp9"),5,None,True),
                                    (dict(row,transfer=16),5,None,True),(row,1,5,True)):
            with self.assertRaises(ValueError):
                check_matrix(tags,code,first,opt)

    def test_full_portrait_pair(self):
        from wipe import portrait_pair
        render = portrait_pair(180,320,None,"Original","UE5")
        a = np.full((320,180,3),110,np.uint8)
        b = np.full_like(a,145)
        a[0] = 203
        b[-1] = 237
        out = render(a,b,0)
        self.assertEqual(out.shape,(2160,3840,3))
        self.assertTrue((out[100,697:1912] == 110).all())
        self.assertTrue((out[100,1928:3143] == 145).all())
        self.assertGreater(out[0,697,0],195)
        self.assertGreater(out[-1,3142,0],230)
        with self.assertRaises(ValueError):
            portrait_pair(320,180,None,"Original","UE5")


class Geometry(unittest.TestCase):
    def test_alignment(self):
        old, new, result = demo.alignment()
        self.assertGreater(result["before"]["mean_px"], 40)
        self.assertLess(result["after"]["mean_px"], 1.0)
        self.assertEqual(len(result["after"]["views"]), 3)
        changed = [x["name"] for x, y in zip(old["objects"], new["objects"]) if x != y]
        self.assertEqual(changed, ["TVCorner"])

    def test_degenerate_baseline(self):
        pose = [[0]*3, np.eye(3).tolist(), 960.]
        with self.assertRaisesRegex(ValueError, "depth"):
            fit([pose, pose], [[0, 480, 270], [1, 480, 270]])

    def test_occlusion_and_contact(self):
        obs = [{"name":"anchor", "xyz":[0,0,5], "views":[dict(frame=0, expect="blocked")]}]
        props = dict(size=[960,540], solids={"a":[[-.5,-.5,1],[.5,.5,2]], "b":[[.5,0,1],[1,1,2]]},
                     targets=obs, pairs=[dict(solids=["a","b"], min=0, max=0)])
        camera = [[[0,0,0], np.eye(3).tolist(), 960]]
        self.assertTrue(check_views.check(camera, props)["ok"])
        props["solids"]["a"] = [[2,0,1],[3,1,2]]
        result = check_views.check(camera, props)
        self.assertFalse(result["ok"])
        self.assertEqual(result["views"][0]["observed"], "clear")
        self.assertFalse(result["contacts"][0]["ok"])

    def test_scene_rejects_unsafe_or_broken_input(self):
        source = demo.make_scene()
        for field, value in [("p", [0, np.nan, 1]), ("name", "../Paint"), ("name", source["objects"][1]["name"].lower()),
                             ("size", [1, 0, 1]), ("shape", "unimplemented")]:
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                d = copy.deepcopy(source)
                d["objects"][0][field] = value
                build_scene.validate(d)

    def test_orientation(self):
        d = demo.make_scene()
        self.assertEqual(len(d["rotations"]), len(d["eyes"]))
        build_scene.validate(d)
        d["rotations"][0][0][0] *= -1
        with self.assertRaises(ValueError):
            build_scene.validate(d)

    def test_curves(self):
        spec = dict(camera_controls=dict(exposure=.4))
        with self.assertRaises(ValueError):
            bounds_for(spec, dict(bounds={"exposure":[-.6,.3]}))
        model = {"curves":[{"span":[0,10],"deltas":{"exposure":0.}},
                           {"span":[20,30],"deltas":{"exposure":.2}}]}
        self.assertAlmostEqual(camera_at(model, 15)["exposure"], .1)
        self.assertEqual(camera_at(model, 25)["exposure"], .2)


class Video(unittest.TestCase):
    def test_pts_tie(self):
        mapped, _ = index_by_time([0,2,4], Fraction(1, 30), 5, Fraction(30))
        self.assertEqual(mapped, [0,0,1,1,2])

    def test_verified_grid_and_window(self):
        rate = Fraction(30000,1001)
        pts = [round(i*1000/rate)+173 for i in range(1200)]
        args = pts,Fraction(1,1000),40040,Fraction(30)
        window = dict(start=Fraction(5),stop=Fraction(27))
        measured,_ = index_by_time(*args,**window)
        aligned,error = index_by_time(*args,**window,grid=rate)
        self.assertEqual((aligned[0],aligned[-1],len(aligned)),(150,808,660))
        self.assertLessEqual(error,17.2)
        self.assertEqual(max(np.diff(aligned)),1)
        self.assertEqual(len(set(aligned)),659)
        self.assertGreater(max(np.diff(measured)),1)
        pts[571]+=2
        with self.assertRaises(ValueError):
            index_by_time(*args,**window,grid=rate)
        for start,stop in [(-1,7),(7,7),(0,41)]:
            with self.assertRaises(ValueError):
                index_by_time(*args,start=start,stop=stop)

    def test_silent_plates(self):
        for file in ["source.mp4","ue.mp4"]:
            meta = check(DATA/file, Fraction(30), [1280,960], 494)
            self.assertEqual([meta[k] for k in ("transfer","matrix","primaries","first_pts","audio_tracks")],
                             [1,1,1,0,0])
        with self.assertRaises(ValueError):
            check(DATA/"ue.mp4", Fraction(24), [1280,960], 494)

    def test_full_frame_loss(self):
        from scan_blocks import scan
        frames=[np.full((120,200),v,dtype=np.uint8) for v in (121,0,1,0,193,18,6)]
        result=scan(frames,7)
        self.assertEqual(result["near_black_frames"],[dict(start=1,end=3),dict(start=6,end=6)])
        self.assertEqual(result["candidates"],[])

    def test_alerts(self):
        result = intervals(np.array([0,25,30,-30,-24,0,30]), 20, 2, Fraction(24))
        self.assertEqual([(r["start"], r["end"]) for r in result], [(1,2),(3,4)])
        report = dict(frames=7, runs=result, tile_runs=dict(centre=[dict(start=2, end=3, peak_frame=3)]))
        windows = review_windows(report)
        self.assertEqual(len(windows), 1)
        self.assertEqual(windows[0]["inspect"], [1,2,3,4,5])

    def test_boundaries(self):
        self.assertTrue(np.allclose(curve(3, 24, ["0,100","2,0"]), [1.,.5,0.]))
        with self.assertRaises(ValueError):
            chapters(["0,50,first", "0,20,duplicate"], 96)
        with self.assertRaises(ValueError):
            chapters(["96,50,end"], 96)

    @unittest.skipUnless(importlib.util.find_spec("pycolmap"), "optional solver not installed")
    def test_unique_keyframes(self):
        from solve_camera import pick
        self.assertEqual(pick([0,0,2,3], 0, 3, 1, [2]), {0:0,2:2,3:3})
        with self.assertRaises(ValueError):
            pick([1,1,1], 0, 2, 1, [])


class Files(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.work = Path(self.tmp.name).resolve()

    def cli(self, script, *args, expect=0):
        res = subprocess.run([sys.executable,"-B",str(ROOT/"scripts"/script),*map(str,args)],
                             capture_output=True, cwd=self.work, env=dict(os.environ, PYTHONUTF8="1"))
        self.assertEqual(res.returncode, expect, res.stderr.decode("utf8","replace"))
        return res

    def test_existing_project(self):
        editor = self.work/"Engine"/"Binaries"/"Win64"/"UnrealEditor.exe"
        version = self.work/"Engine"/"Build"/"Build.version"
        version.parent.mkdir(parents=True)
        version.write_text('{"MajorVersion":5,"MinorVersion":4}')
        project = build_scene.create_project(self.work, editor)
        dest = build_scene.destination(project, "/Game/Sample/New")
        dest.mkdir(parents=True)
        for invalid in ["/Game/Sample/New","/Game/../../Shared","/Engine/A","/Game/","/Game/A/1"]:
            with self.assertRaises(ValueError):
                build_scene.destination(project, invalid)
        self.assertEqual(len(list(dest.iterdir())),0)

    def test_reservation_safety(self):
        job, cache = self.work/"job", self.work/"cache"
        cache.mkdir()
        sentinel = cache/"original.png"
        sentinel.write_bytes(b"unchanged")
        self.cli("cleanup_frames.py", "reserve", job, cache, "--series", "a", 0, 1, expect=1)
        self.cli("cleanup_frames.py", "apply", job, expect=2)
        self.assertEqual(sentinel.read_bytes(),b"unchanged")

    def test_changed_cache_rejected(self):
        job, cache = self.work/"job", self.work/"cache"
        self.cli("cleanup_frames.py","reserve",job,cache,"--series","pass",0,5,"--sample","pass")
        for i in range(5):
            (cache/f"pass_{i:05d}.png").write_bytes(b"\x89PNG\r\n\x1a\n"+bytes([i]))
        self.cli("cleanup_frames.py","plan",job,"--movie",DATA/"ue.mp4",1280,960,30,494,"silent",
                 "--keep",DATA/"source.mp4")
        self.assertEqual(json.loads((job/"plan.json").read_text())["summary"]["paths"],2)
        (cache/"pass_00001.png").write_bytes(b"changed frame")
        self.cli("cleanup_frames.py","apply",job,"--confirm-delete",expect=1)
        self.assertEqual(len(list(cache.glob("*.png"))), 5)

    def test_no_overwrite(self):
        dest = self.work/"saved"
        dest.mkdir()
        self.cli("footage.py","map",DATA/"ue.mp4","--out",dest,expect=1)
        self.assertFalse(list(dest.iterdir()))

    def test_player(self):
        page = self.work/"review.html"
        import shutil
        for name in ["source.mp4","ue.mp4"]:
            shutil.copyfile(DATA/name,self.work/name)
        self.cli("make_slider.py","source.mp4","ue.mp4","--fps",30,"--title","</script>sample",
                 "--out",page)
        text = page.read_text(encoding="utf8")
        self.assertNotIn("</script>sample",text)
        self.assertNotIn(str(self.work),text)
        self.assertIn("source.mp4", text)

    def test_anamorphic(self):
        import av
        dest = self.work/"non-square.mp4"
        with av.open(str(dest), "w") as output:
            stream = output.add_stream("libx264", rate=24)
            stream.codec_context.width, stream.codec_context.height = 192, 108
            stream.codec_context.sample_aspect_ratio = Fraction(4, 3)
            for i in range(4):
                frame = av.VideoFrame.from_ndarray(np.zeros((108,192,3),dtype=np.uint8),format="rgb24")
                for packet in stream.encode(frame):
                    output.mux(packet)
            for packet in stream.encode():
                output.mux(packet)
        self.assertEqual(probe(dest, decode=False)[0]["pixel_aspect"], "4/3")
        with self.assertRaisesRegex(ValueError,"square pixels"):
            check(dest, Fraction(24))
        if importlib.util.find_spec("pycolmap"):
            self.cli("footage.py","map",dest,"--out","timing","--fps",24)
            ret = self.cli("solve_camera.py","timing","--out","solve","--step",1,expect=1)
            self.assertIn(b"square pixels", ret.stderr)
            self.assertFalse((self.work/"solve").exists())

    def test_trim_and_scale(self):
        self.cli("normalize.py",DATA/"ue.mp4","--fps",30,"--start","1/2","--stop",1,
                 "--width",640,"--cfr-grid","--out","cut")
        check(self.work/"cut"/"source.mp4",Fraction(30),[640,480],15)
        self.assertEqual(json.loads((self.work/"cut"/"source_map.json").read_text()),list(range(15,30)))
        info=json.loads((self.work/"cut"/"manifest.json").read_text())
        self.assertEqual((info["size"],info["working_size"]),([1280,960],[640,480]))

    def test_normalization(self):
        self.cli("normalize.py",DATA/"ue.mp4","--fps",12,"--out","plate")
        info = check(self.work/"plate"/"source.mp4",Fraction(12), [1280,960],198)
        self.assertEqual(info["audio_tracks"],0)
        self.assertEqual(json.loads((self.work/"plate"/"source_map.json").read_text()),[i*5//2 for i in range(198)])


if __name__ == "__main__":
    unittest.main()
