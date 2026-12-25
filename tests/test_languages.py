"""Shared viewer contracts, translations and apartment evidence."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT/"scripts"))
import demo
from languages import LANGUAGES, is_chinese, localize_template
from make_slider import read_labels


class LanguageTests(unittest.TestCase):
    def test_language_priority(self):
        with patch("languages.locale.getlocale", return_value=("zh_CN", "UTF-8")):
            self.assertTrue(is_chinese("auto"))
            self.assertFalse(is_chinese("en"))
        with patch("languages.locale.getlocale", return_value=("en_US", "UTF-8")):
            self.assertFalse(is_chinese("auto"))
            self.assertTrue(is_chinese("zh-CN"))

    def test_local_pages_have_a_single_switch(self):
        for stem in ("player", "structure", "light_report", "light_compare", "detail_compare"):
            page = (ROOT/"assets"/f"{stem}.html").read_text(encoding="utf8")
            for lang in LANGUAGES:
                with self.subTest(stem=stem, lang=lang):
                    result = localize_template(page, lang)
                    self.assertEqual(result.count('id="language"'), 1)
                    self.assertEqual(result.count("function onLanguage("), 1)
                    self.assertIn("const initialLanguage="+repr(lang), result)
                    self.assertNotIn("/*LANGUAGE*/", result)
                    self.assertNotIn("<script src=", result)

    def test_language_input_validation(self):
        for lang, template in [("other", "/*LANGUAGE*/"), ("en", ""), ("auto", "/*LANGUAGE*/"*2)]:
            with self.assertRaises(ValueError):
                localize_template(template, lang)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"labels.json"
            for obj in [{"en":{"chapters":{"3":"Missing"}}}, {"bad":{}}, {"en":{"title":5}},
                        {"zh-CN":{"chapters":{"0":" "}}}, {"en":{"real":"local.mp4"}}]:
                path.write_text(json.dumps(obj))
                with self.assertRaises(ValueError):
                    read_labels(path, [0])

    def test_apartment_player_matches_inputs(self):
        labels = json.loads((demo.DATA/"labels.json").read_text(encoding="utf8"))
        frames = sorted(map(int, labels['en']['chapters']))
        self.assertEqual(len(frames), 11)
        self.assertIn(106, frames)
        self.assertEqual(sorted(map(int, labels['zh-CN']['chapters'])), frames)
        if not (demo.DATA/"review.html").exists():
            with patch.object(demo, 'invoke') as mocked:
                demo.build_review(demo.DATA, demo.DATA/'comparison.mp4', 'auto')
            args = list(mocked.call_args.args)
            self.assertEqual(args.count('--mark'), 11)
            self.assertEqual(args[args.index('--start')+1], 106)
            return
        page = (demo.DATA/"review.html").read_text(encoding="utf8")
        data = json.JSONDecoder().raw_decode(page.split(",cfg=", 1)[1])[0]
        frames = [a[0] for a in data["pts"]]
        labels = read_labels(demo.DATA/"labels.json", frames)
        self.assertEqual(data["labels"], labels)
        self.assertEqual((data["frames"], data["width"], data["height"], data["fps"]), (494,1280,960,30))
        self.assertEqual(frames[data["start"]], 106)
        self.assertEqual(len(frames), 11)
        for lang in ("en","zh-CN"):
            self.assertEqual(sorted(map(int, labels[lang]["chapters"])), frames)
        for key in ("real","current","movie"):
            self.assertTrue((demo.DATA/data[key]).is_file())
        self.assertFalse(data["sound"])
        self.assertIsNone(data["prev"])

    def test_holdouts_have_source_indices(self):
        _, scene, report = demo.alignment()
        self.assertEqual(len(scene["eyes"]), 25)
        self.assertEqual(report["fit_frames"], [112,120,128,136])
        self.assertEqual([r["source_frame"] for r in report["after"]["views"]], [116,124,132])
        self.assertEqual(report["size"], [960,720])
        self.assertEqual(report["target"], "TVCorner")
        self.assertTrue(report["after"]["ok"])


if __name__ == "__main__":
    unittest.main()
