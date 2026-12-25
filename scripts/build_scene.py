"""Validate a local scene and build it in background Blender and/or an isolated UE5 editor."""
import argparse
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
PLUGINS = ("PythonScriptPlugin", "EditorScriptingUtilities", "SequencerScripting")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def validate(data):
    def vector(v):
        require(isinstance(v, list) and len(v) == 3 and
                all(type(x) in (float, int) and math.isfinite(x) for x in v), "Expected finite xyz")

    require(data["version"] == 1, "Expected scene version 1")
    for k in ("width", "height", "fps"):
        require(type(data[k]) is int and data[k] > 0, f"Check {k}")
    require(max(data["width"], data["height"]) <= 8192 and data["fps"] <= 240, "Check render size or rate")
    require(0 < data["focal"] < math.inf, "Check focal length in pixels")
    vector(data["target"])
    require(0 < len(data["eyes"]) <= 100000, "Missing or excessive camera samples")
    for eye in data["eyes"]:
        vector(eye)
        require(math.dist(eye, data["target"]) > .001, "Camera on target")
    if "fovs" in data:
        require(isinstance(data["fovs"], list) and len(data["fovs"]) == len(data["eyes"]) and
                all(type(x) in (int, float) and 0 < x < 180 for x in data["fovs"]),
                "Expected horizontal field of view in degrees for each pose")
    if "rotations" in data:
        require(len(data["rotations"]) == len(data["eyes"]), "One rotation per camera")
        for r in data["rotations"]:
            require(len(r) == 3, "Expected camera-to-world matrix")
            for v in r:
                vector(v)
            a, b, c = r
            cross = [a[(i+1)%3]*b[(i+2)%3]-a[(i+2)%3]*b[(i+1)%3] for i in range(3)]
            require(all(abs(math.hypot(*v)-1) < .001 for v in r) and math.dist(cross, c) < .001,
                    "Expected orthonormal right/down/forward axes")
    names = set()
    require(0 < len(data["objects"]) <= 10000, "Check object count")
    for obj in data["objects"]:
        name = obj["name"]
        require(re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,48}", name) and name.lower() not in names,
                f"Invalid or duplicate object name {name}")
        names.add(name.lower())
        require(obj["shape"] in ("box", "sphere", "cylinder"), "Unsupported shape")
        for k in ("size", "rot", "p"):
            vector(obj[k])
        require(min(obj["size"]) > 0 and re.fullmatch("[A-Fa-f0-9]{6}", obj["rgb"]), "Invalid size or colour")
    return data


def destination(project, folder):
    require(re.fullmatch(r"/Game/(?:[A-Za-z][A-Za-z0-9_]*/)*[A-Za-z][A-Za-z0-9_]*", folder),
            "Use a new /Game/... folder with letters, digits and underscores")
    project = project.resolve(strict=True)
    require(project.is_file() and project.suffix.lower() == ".uproject", "Expected a .uproject file")
    config = json.loads(project.read_text(encoding="utf-8-sig"))
    disabled = [p["Name"] for p in config.get("Plugins", []) if p.get("Name") in PLUGINS and not p.get("Enabled")]
    require(not disabled, f"Enable these plugins in your own project first: {disabled}")
    dest = project.parent/"Content"/folder.removeprefix("/Game/")
    require(dest.resolve() == dest and not dest.exists(), f"Choose a fresh non-linked destination: {dest}")
    return dest


def create_project(out, editor):
    version_file = editor.parents[2]/"Build"/"Build.version"
    version = json.loads(version_file.read_text(encoding="utf-8-sig"))
    require(version["MajorVersion"] == 5, "UE 5 required")
    path = out/"Studio"/"Studio.uproject"
    path.parent.mkdir()
    (path.parent/"Content").mkdir()
    info = dict(FileVersion=3, EngineAssociation=f'5.{version["MinorVersion"]}',
                Plugins=[dict(Name=n, Enabled=True) for n in PLUGINS])
    path.write_text(json.dumps(info, indent=2), encoding="utf8")
    return path


def run(cmd, job, log, receipt):
    env = dict(os.environ, V2U_JOB=str(job))
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    with log.open("xb") as output:
        p = subprocess.run([str(a) for a in cmd], env=env, stdout=output, stderr=subprocess.STDOUT,
                           creationflags=flags)
    if p.returncode or not receipt.is_file():
        raise RuntimeError(f"Editor did not finish. See {log} and adjacent logs.")
    print(receipt.read_text(encoding="utf8"))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("scene", type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--blender", type=Path, help="Path to Blender executable")
    p.add_argument("--editor", type=Path, help="Path to UnrealEditor executable")
    p.add_argument("--project", type=Path, help="Existing trusted project. Omit for a new scratch project.")
    p.add_argument("--folder", default="/Game/VideoToUE5/Take01")
    p.add_argument("--frames", default="", help="Comma-separated zero-based frame indices, or all")
    p.add_argument("--samples", default=16, type=int)
    p.add_argument("--optix", action="store_true", help="Use supported NVIDIA GPU in Cycles")
    p.add_argument("--validate-only", action="store_true", help="Check without creating files")
    a = p.parse_args()
    d = validate(json.loads(a.scene.read_text(encoding="utf-8-sig")))
    n = len(d["eyes"])
    frames = list(range(n)) if a.frames == "all" else sorted({int(k) for k in a.frames.split(",") if k})
    require(all(0 <= i < n for i in frames) and a.samples > 0, "Invalid frame or sample count")
    root = a.out.resolve()
    require(not root.exists(), "Use a new --out path")
    for exe in (a.editor, a.blender):
        if exe:
            require(exe.is_file(), f"Executable not found: {exe}")
    if a.project:
        require(a.editor or a.validate_only, "--project requires --editor")
        dest = destination(a.project, a.folder)
        require(not root.is_relative_to(a.project.resolve().parent/"Content"), "Keep output outside Content")
        print("New UE packages under", dest)
    if a.validate_only:
        print(len(d["objects"]), "objects,", n, "camera samples")
        return
    require(a.editor or a.blender, "Provide --editor or --blender")
    root.mkdir(parents=True)
    project = a.project.resolve() if a.project else None
    if a.editor and not project:
        project = create_project(root, a.editor.resolve())
        destination(project, a.folder)
    job = root/"job.json"
    job.write_text(json.dumps(dict(out=str(root), scene=d, frames=frames, samples=a.samples,
                                    optix=a.optix, project=str(project), folder=a.folder)), encoding="utf8")
    if a.blender:
        run([a.blender.resolve(), "--background", "--factory-startup", "--disable-autoexec",
             "--python-exit-code", "1", "--python", HERE/"blender_scene.py"], job, root/"blender.log", root/"blender.json")
    if a.editor:
        run([a.editor.resolve(), project, "-RenderOffscreen", "-unattended", "-nosound", "-NoLiveCoding",
             "-nop4", "-nosplash", "-NoSaveConfig", "-NoAutoSave",
             # Quoted Windows paths are unescaped by the editor. Forward slashes
             # keep path segments starting with u, t or n intact.
             "-abslog="+(root/"editor.log").as_posix(),
             "-ExecutePythonScript="+(HERE/"ue_scene.py").as_posix()],
            job, root/"launch.log", root/"ue.json")


if __name__ == "__main__":
    main()
