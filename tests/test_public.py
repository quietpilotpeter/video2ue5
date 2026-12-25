"""Run equally against the checkout or a package with no .git directory."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile
import json

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.public_package import clean, inputs, package
from examples.passage.run import run


class ReleaseTests(unittest.TestCase):
    def test_public_demo_needs_no_dependencies_or_local_recordings(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            def cli(*options):
                return subprocess.run([sys.executable, "-S", "-X", "utf8", ROOT/"demo.py", *options],
                                      cwd=root, capture_output=True, encoding="utf8", timeout=30)
            for lang in ("en", "zh-CN"):
                result = cli("--lang", lang)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("Corridor-4K.mp4", result.stdout)
                self.assertIn(str(Path("dice")/"review.html"), result.stdout)
                self.assertNotIn("blockout", result.stdout)
                self.assertNotIn("apartment", result.stdout)
            self.assertEqual(list(root.iterdir()), [])
            dest = root/"watch"
            result = cli("--lang", "zh-CN", "--out", dest)
            self.assertEqual(result.returncode, 0, result.stderr)
            movie = "Corridor-4K.mp4"
            self.assertEqual((dest/movie).stat().st_size, (ROOT/"examples"/"corridor"/movie).stat().st_size)
            page = (dest/"dice"/"review.html").read_text(encoding="utf8")
            self.assertIn("const initialLanguage='zh-CN';", page)
            for image in ("reference.jpg", "match.png", "side.png"):
                self.assertTrue((dest/"dice"/image).is_file())
            self.assertNotEqual(cli("--out", dest).returncode, 0)
            self.assertFalse((dest/"blockout").exists())

    def test_skill_name_and_prompt(self):
        skill = (ROOT/"SKILL.md").read_text(encoding="utf8").split("---", 2)[1].splitlines()
        self.assertIn("name: video2ue5", skill)
        ui = (ROOT/"agents/openai.yaml").read_text(encoding="utf8")
        self.assertIn('display_name: "Video2UE5"', ui)
        self.assertIn("$video2ue5 ", ui)

    def test_both_homepages_offer_the_same_release(self):
        version = (ROOT/"VERSION").read_text(encoding="utf8").strip()
        movie = "examples/corridor/Corridor-4K.mp4"
        for name in ("README.md", "README.zh-CN.md"):
            doc = (ROOT/name).read_text(encoding="utf8")
            self.assertEqual(doc.splitlines()[0], "# Video2UE5")
            self.assertIn("git clone https://github.com/quietpilotpeter/video2ue5.git", doc)
            self.assertIn("$video2ue5 ", doc)
            self.assertIn(f"({movie})", doc)
            self.assertIn("(examples/dice/review.html)", doc)
            self.assertNotIn("/blockout/review.html", doc)
            if "-" not in version:
                self.assertIn(f"[v{version}](CHANGELOG.md)", doc)
                self.assertIn(f"/releases/download/v{version}/video2ue5-v{version}.zip)", doc)
                self.assertIn(f"/releases/download/v{version}/Corridor-4K.mp4)", doc)

    def test_showcase_links_and_media(self):
        version = (ROOT/"VERSION").read_text(encoding="utf8").strip()
        films = {"beach": ["Beach-4K.mp4"],
                 "cellar": ["Cellar-4K.mp4", "Cellar-Side-by-side-4K.mp4"],
                 "corridor": ["Corridor-4K.mp4"]}
        for scene, names in films.items():
            directory = ROOT/"examples"/scene
            preview = directory/"preview.webp"
            self.assertIn(b"ANIM", clean(preview.relative_to(ROOT).as_posix(), preview.read_bytes())[:400])
            for readme in ("README.md", "README.zh-CN.md"):
                home = (ROOT/readme).read_text(encoding="utf8")
                notes = (directory/readme).read_text(encoding="utf8")
                self.assertIn(f"(examples/{scene}/preview.webp)", home)
                self.assertIn(f"(examples/{scene}/{readme})", home)
                for film in names:
                    url = f"https://github.com/quietpilotpeter/video2ue5/releases/download/v{version}/{film}"
                    self.assertIn(f"({url})", home)
                    self.assertIn(f"({url})", notes)

    def test_private_material_blocked(self):
        for name in ('examples/apartment/source.mp4','examples/corridor/Corridor-4K.mp4',
                     'examples/beach/preview.webp','examples/beach/Beach-4K.mp4','examples/cellar/Reference.mp4',
                     'examples/corridor/comparison.jpg','examples/corridor/extra.mp4','walk.webm','samples/scan.blend',
                     'examples/apartment/review.html','examples/dice/match.png','../outside.txt'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                clean(name,b'wrong')
        with self.assertRaises(ValueError):
            clean('docs/test.md',b'X:/Us'+b'ers/person/private/clip')

        with self.assertRaises(ValueError):
            clean('docs/test.html',b'data:image/jpeg;base64,'+b'YWJj')

    def test_package_is_reproducible(self):
        data = inputs()
        with tempfile.TemporaryDirectory() as tmp:
            a,b = (Path(tmp)/(p+'.zip') for p in ('one','two'))
            package(data,a)
            package(data,b)
            self.assertEqual(a.read_bytes(),b.read_bytes())
            with self.assertRaises(ValueError):
                package(data,a)
            with ZipFile(a) as z:
                self.assertEqual(len(z.namelist()),len(data))
                self.assertEqual({p.split("/")[0] for p in z.namelist()}, {"video2ue5"})
                self.assertIn('video2ue5/examples/corridor/source.json',z.namelist())
                videos = [k for k in z.namelist() if k.endswith(('.mp4','.gif','.webm','.mov'))]
                self.assertEqual(videos, ['video2ue5/examples/corridor/Corridor-4K.mp4'])
                self.assertIn('video2ue5/examples/corridor/comparison.jpg', z.namelist())


@unittest.skipUnless(os.getenv('BLENDER'), 'Set BLENDER to test the reopened scene')
class Readback(unittest.TestCase):
    def test_physical_wall_shift_and_closed_portal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            run(root/'run')
            scene = root/'run/blockout/scene.json'
            out = root/'built'
            def invoke(*args):
                return subprocess.run([str(a) for a in args], capture_output=True, timeout=90)
            result = invoke(sys.executable, ROOT/'scripts/build_scene.py', scene,
                            '--out', out, '--blender', os.environ['BLENDER'])
            self.assertEqual(result.returncode,0,result.stderr[-1000:])
            self.assertTrue(json.loads((out/'geometry.json').read_text())['ok'])
            # Modify only the in-memory mesh after file load. Both name and frame count stay valid.
            argv = [os.environ['BLENDER'],'-b','--factory-startup','--disable-autoexec',out/'scene.blend',
                    '--python-exit-code','1','--python-expr',
                    "import bpy; bpy.data.objects['Partition_3'].location.x += 0.4; bpy.context.view_layer.update()",
                    '--python', ROOT/'scripts/blockout_readback.py','--',scene,'--out',root/'changed.json']
            changed = invoke(*argv)
            self.assertNotEqual(changed.returncode,0)
            report = json.loads((root/'changed.json').read_text())
            self.assertEqual(report['changes'][0]['name'],'Partition_3')
            self.assertTrue(report['openings'][0]['obstructions'])
