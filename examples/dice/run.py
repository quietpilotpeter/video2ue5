"""Reproduce the annotated fit and offline viewer, optionally rebuilding the Blender study."""

import argparse
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parents[1] / "scripts"
REGIONS = [
    ("Rims · 圆角", 0.634, 0.060, 0.29, 0.26),
    ("Pips · 凹点", 0.358, 0.125, 0.228, 0.258),
    ("Support · 支撑", 0.273, 0.312, 0.352, 0.178),
    ("Refraction · 折射", 0.403, 0.447, 0.281, 0.372),
    ("Shadows · 投影", 0.115, 0.685, 0.833, 0.265),
]


def call(*args):
    subprocess.run([str(v) for v in args], check=True)


def read(p):
    return json.loads(p.read_text(encoding="utf-8"))


def rebuild(blender, out, data, optix, preview=False):
    from photons import bake

    def run(script, *args):
        call(
            blender,
            "-b",
            "--factory-startup",
            "--disable-autoexec",
            "--python-exit-code",
            1,
            "--python",
            script,
            "--",
            *args,
        )

    shot = out / "scene"
    with TemporaryDirectory(dir=out) as tmp:
        mesh, light = Path(tmp) / "geometry.npz", Path(tmp) / "irradiance.npy"
        run(HERE / "build.py", "--layout", out / "layout.json", "--out", mesh, "--export-mesh")
        bake(mesh, light)
        run(
            HERE / "build.py",
            "--layout",
            out / "layout.json",
            "--out",
            shot,
            "--irradiance",
            light,
            "--side",
            *(["--width", 900, "--samples", 32] if preview else []),
            *(["--optix"] if optix else []),
        )
    objects = [item["name"] for item in data["parts"]]
    args = ["--blend", shot / "dice.blend"] + [a for n in objects for a in ("--object", n)]
    run(SCRIPTS / "shape_stats.py", *args, "--out", out / "shape.json")
    run(
        SCRIPTS / "check_contacts.py",
        *args,
        "--support",
        "Paper",
        "--tolerance-mm",
        0.012,
        "--height-check",
        "--fail-on-unconfirmed",
        "--out",
        out / "contacts.json",
    )
    contacts = read(out / "contacts.json")
    stats = read(out / "shape.json")
    if contacts["counts"] != {"direct": 4, "linked": 2}:
        raise ValueError("Check the support paths")
    status = {row["id"]: row["status"] for row in contacts["parts"]}
    for item in data["parts"]:
        name = item["name"]
        obj = stats["objects"][name]
        expected = "linked" if item["layer"] else "direct"
        if status.get(name + "#0") != expected or obj["count"] != 1:
            raise ValueError("Unexpected shell or contact for " + name)
        row = obj["parts"][0]
        expected_mm = [data["edge_mm_assumed"] * item[axis] for axis in ("width", "width", "height")]
        if not row["frame_box_px"] or any(
            abs(x - y) > 0.01 for x, y in zip(row["object_axes_mm"], expected_mm, strict=True)
        ):
            raise ValueError("Check units and camera for " + name)
    print("Six shells checked. Four direct, two linked.")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--lang", choices=("auto", "zh-CN", "en"), default="auto")
    ap.add_argument("--out", required=True, type=Path, help="new folder")
    ap.add_argument("--blender", type=Path, help="path to Blender for a fresh model and renders")
    ap.add_argument("--optix", action="store_true", help="explicitly request OptiX for this render")
    ap.add_argument(
        "--preview", action="store_true", help="Render both views at 900 x 600 and 32 samples"
    )
    a = ap.parse_args()
    if a.optix and not a.blender:
        ap.error("--optix also needs --blender")
    if a.preview and not a.blender:
        ap.error("--preview also needs --blender")
    if a.blender:
        try:
            import embreex.rtcore_scene  # noqa: F401
        except ImportError:
            ap.error("For a new Blender render, install requirements-bake.txt first")
    if a.blender and not a.blender.is_file():
        ap.error("--blender must name a file")
    out = a.out.resolve()
    if out.exists() or a.out.is_symlink():
        ap.error("choose a new output directory")
    out.mkdir(parents=True)
    call(sys.executable, "-B", HERE / "solve.py", "--out", out / "layout.json")
    data = read(out / "layout.json")
    if not math.isfinite(data["mean_px"]) or data["mean_px"] > 8:
        raise ValueError("Check the fitted camera")
    shot = out / "scene"
    if a.blender:
        rebuild(a.blender.resolve(), out, data, a.optix, a.preview)
    else:
        print("Using the included renders. No Blender evaluation in this run.")
        shot.mkdir()
        for name in ("match.png", "side.png"):
            shutil.copyfile(HERE / name, shot / name)
    shutil.copyfile(HERE / "reference.jpg", out / "reference.jpg")
    args = [s for region in REGIONS for s in ("--region", *region)]
    call(
        sys.executable,
        "-B",
        SCRIPTS / "compare_details.py",
        "--lang",
        a.lang,
        "--paired-labels",
        "--view",
        "Photo · 实拍",
        out / "reference.jpg",
        "full",
        "--view",
        "Cycles · Cycles 重建",
        shot / "match.png",
        "full",
        *args,
        "--out",
        out / "review.html",
    )
    print("Fitted", data["fit_points"], "marks. Mean error %.2f px." % data["mean_px"])
    print(
        "Held-out point errors in annotation pixels", [round(r["error_px"], 2) for r in data["held_out"]]
    )
    print("Open", out / "review.html")


if __name__ == "__main__":
    main()
