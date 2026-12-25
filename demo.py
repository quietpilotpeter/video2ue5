"""Locate the 4K corridor film and dice comparison. Optional diagnostics use local data."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
DATA = ROOT/"examples"/"apartment"
SCRIPTS = ROOT/"scripts"
sys.path.insert(0, str(SCRIPTS))

from build_scene import validate, require
from languages import LANGUAGES, add_language, is_chinese

KEYS = [(0,50),(45,83),(73,32),(87,50),(110,92),(138,8),(161,50),(197,84),
        (248,14),(282,62),(303,38),(346,81),(390,22),(422,48),(456,81),(480,25),(493,50)]


def read_marks():
    return json.loads((DATA/"marks.json").read_text(encoding="utf8"))


def make_scene():
    """Diagnostic for primitive import only. The finished room is a separate production."""
    import numpy as np
    marks = read_marks()
    poses = marks["motion"]
    def part(name, p, size, rgb, shape="box"):
        return dict(name=name, p=p, size=size, rgb=rgb, rot=[0, 0, 0], shape=shape)
    return dict(version=1, fps=30, width=960, height=720, target=[0, -1.7, 1.1],
                eyes=[p[0] for p in poses], rotations=[p[1] for p in poses],
                focal=float(np.median([p[2] for p in poses])),
                objects=[part("Wall", [-.07, -1.8, 1.35], [.08, 3.6, 2.7], "AD9E8E"),
                         part("Floor", [1.7, -1.8, -.04], [3.46, 3.6, .08], "977150"),
                         part("TV", [-.015, -1.73, 1.105], [.03, 1.26, .71], "16191D"),
                         part("TVCorner", marks["prior"], [.065]*3, "F8AC49", "sphere")])


def alignment():
    import numpy as np
    from check_views import check
    from fit_point import fit
    marks = read_marks()
    prior, motion, size = marks["prior"], marks["motion"], marks["size"]
    scene = make_scene()
    baseline = deepcopy(scene)
    fit_indices = {k for k, *_ in marks["fit"]}
    require(not fit_indices.intersection(k for k, *_ in marks["holdout"]), "Overlapping views")
    report = fit(motion, marks["fit"], size=size, prior=prior)
    fitted = report["fitted"]["xyz"]
    next(o for o in scene["objects"] if o["name"] == "TVCorner")["p"] = fitted
    report.update(first_frame=marks["first_frame"], size=size, target="TVCorner",
                  fit_frames=[k+marks["first_frame"] for k in sorted(fit_indices)])
    for key, xyz in (("before", prior), ("after", fitted)):
        views = [dict(frame=i, uv=[u, v], tolerance_px=2.) for i, u, v in marks["holdout"]]
        spec = dict(size=size, targets=[dict(name="TVCorner", xyz=xyz, views=views)])
        report[key] = check(motion, spec)
        for row in report[key]["views"]:
            row["source_frame"] = row["frame"] + marks["first_frame"]
        report[key]["mean_px"] = float(np.mean([r["error_px"] for r in report[key]["views"]]))
    require(not report["before"]["ok"] and report["after"]["ok"], "Holdout test failed")
    return validate(baseline), validate(scene), report


def invoke(name, *args):
    subprocess.run([sys.executable, "-B", str(SCRIPTS/name), *map(str, args)], check=True)


def build_review(folder, movie, lang="auto", checks=None):
    labels = DATA/"labels.json"
    text = json.loads(labels.read_text(encoding="utf8"))["en"]
    markers = [a for frame, name in text["chapters"].items() for a in ("--mark", f"{frame},50,{name}")]
    invoke("make_slider.py", folder/"source.mp4", folder/"ue.mp4", "--fps", 30,
           "--labels", labels, "--lang", lang, *markers, "--start", 106, "--movie", movie,
           "--out", folder/"review.html", *(("--checks", checks) if checks else ()))


def show_examples(out=None, lang="auto"):
    """Use only the two public examples, even when local recordings are present."""
    require(lang in LANGUAGES, "Unknown example language")
    folder = ROOT/"examples"
    movie = folder/"corridor"/"Corridor-4K.mp4"
    closeup = folder/"dice"/"review.html"
    images = [closeup.with_name(name) for name in ("reference.jpg", "match.png", "side.png")]
    for source in (movie, closeup, *images):
        require(source.is_file(), f"Missing example file: {source}. Extract the full release ZIP.")
    if out is not None:
        markup = closeup.read_text(encoding="utf8")
        marker = "const initialLanguage='auto';"
        require(markup.count(marker) == 1, "Check dice viewer language settings")
        out.mkdir(parents=True, exist_ok=False)
        (out/"dice").mkdir()
        for image in images:
            shutil.copyfile(image, out/"dice"/image.name)
        shutil.copyfile(movie, out/movie.name)
        movie, closeup = out/movie.name, out/"dice"/closeup.name
        closeup.write_text(markup.replace(marker, f"const initialLanguage={lang!r};"), encoding="utf8")
    zh = is_chinese(lang)
    print("4K 走廊实拍与 UE5" if zh else "4K corridor footage and UE5", movie.resolve())
    print("透明骰子近景" if zh else "Dice close-up", closeup.resolve())


def demo(out=None, geometry_only=False, solve=False, lang="auto", apartment=False):
    if not (geometry_only or solve or apartment):
        return show_examples(out, lang)
    if not geometry_only:
        require(all((DATA/k).is_file() for k in ("source.mp4", "ue.mp4")),
                "The apartment clips are private. Use demo.py for the bundled film or --geometry-only for measurements.")
    if out is None:
        out = ROOT/"out"/"apartment"
    zh = is_chinese(lang)
    baseline, scene, report = alignment()
    out.mkdir(parents=True, exist_ok=False)
    for name, data in (("before", baseline), ("scene", scene), ("alignment", report)):
        (out/(name+".json")).write_text(json.dumps(data, indent=2, allow_nan=False)+"\n", encoding="utf8")
    label = "电视右上角留出帧平均误差" if zh else "TV corner · mean held-out error"
    print(f'{label}  {report["before"]["mean_px"]:.3f} -> {report["after"]["mean_px"]:.3f} px', flush=True)
    if geometry_only:
        return
    for name in ("source.mp4", "ue.mp4"):
        shutil.copyfile(DATA/name, out/name)
    ref, render, movie = out/"source.mp4", out/"ue.mp4", out/"comparison.mp4"
    invoke("footage.py", "map", ref, "--fps", 30, "--out", out/"timing")
    invoke("scan_luma.py", ref, render, "--fps", 30, "--threshold", 20,
           "--min-seconds", .5, "--tile-threshold", 35, "--out", out/"luma.json", "--checks", out/"checks")
    keys = [a for f, x in KEYS for a in ("--key", f"{f},{x}")]
    invoke("wipe.py", ref, render, "--fps", 30, "--left", "CAM", "--right", "UE5", *keys,
           "--preset", "fast", "--out", movie, "--checks", out/"checks")
    build_review(out, movie, lang, out/"checks")
    if solve:
        # Stay on one side of the lens change. This estimate is independent of marks.json.
        invoke("solve_camera.py", out/"timing", "--start", 111, "--end", 171, "--step", 3,
               "--width", 960, "--focal-px", 566, "--out", out/"solve")
    print("打开对比页" if zh else "Open comparison", (out/"review.html").resolve())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="Copy the examples or write diagnostic output to a fresh directory")
    add_language(parser)
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--geometry-only", action="store_true", help="Fit and validate the TV target, skip media")
    options.add_argument("--apartment", action="store_true", help="Process the optional local apartment clips")
    options.add_argument("--solve", action="store_true", help="Run --apartment with an additional pycolmap solve")
    args = parser.parse_args()
    demo(args.out, args.geometry_only, args.solve, args.lang, args.apartment)
