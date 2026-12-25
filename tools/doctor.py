"""Probe the current Python environment without launching editors or changing project settings."""
import argparse
import importlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
from build_scene import PLUGINS, destination


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--solve", action="store_true", help="Also require pycolmap")
    p.add_argument("--editor", type=Path)
    p.add_argument("--project", type=Path)
    p.add_argument("--blender", type=Path)
    p.add_argument("--folder", default="/Game/VideoToUE5/Take01")
    args = p.parse_args()
    errors = []
    print("Python", sys.version.split()[0], sys.platform)
    if sys.version_info < (3, 11):
        errors.append("Use Python 3.11 or newer. Example environment: 3.13.")
    for name in ["numpy", "scipy", "PIL", "cv2", "av"] + (["pycolmap"] if args.solve else []):
        try:
            mod = importlib.import_module(name)
            print("OK", name, mod.__version__)
            if name == "av":
                mod.Codec("libx264", "w")
            if name == "PIL":
                importlib.import_module("PIL.ImageFont").load_default(size=16)
            if name == "pycolmap":
                mod.FeatureExtractionOptions()
                mod.SequentialPairingOptions()
                mod.IncrementalPipelineOptions()
        except Exception as exc:
            errors.append(f"{name}: {exc}")
    for name in ("player", "light_compare", "light_report"):
        if not (ROOT/"assets"/(name+".html")).is_file():
            errors.append(f"Missing {name}.html. Keep the repository together.")
    for executable in (args.editor, args.blender):
        if executable is not None:
            if not executable.is_file():
                errors.append(f"Missing executable {executable}")
            else:
                print("Found", executable.name)
    if args.project:
        try:
            print("Target available:", destination(args.project, args.folder))
            info = json.loads(args.project.read_text(encoding="utf-8-sig"))
            enabled = [p["Name"] for p in info.get("Plugins", []) if p.get("Enabled")]
            for plugin in PLUGINS:
                print(plugin, "enabled in project" if plugin in enabled else "check effective editor setting")
        except (ValueError, OSError) as exc:
            errors.append(str(exc))
    if errors:
        print("\n".join(errors), file=sys.stderr)
        print("Install requirements-solve.txt" if args.solve else "Install requirements.txt",
              "in the current virtual environment for missing packages.", file=sys.stderr)
        return 1
    print("Environment checks passed. Editor plugins and GPU rendering require a real build.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
