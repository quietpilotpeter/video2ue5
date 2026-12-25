"""Shared validation for light_sources and light_calibrate. Paths are relative to the JSON file."""
import json
from pathlib import Path
import cv2 as cv
import numpy as np


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write(path, data):
    dest = Path(path)
    text = json.dumps(data, indent=2, allow_nan=False, ensure_ascii=False)
    dest.parent.mkdir(exist_ok=True, parents=True)
    with dest.open("x", encoding="utf-8") as f:
        f.write(text + "\n")


def load_job(path):
    base = Path(path).resolve().parent
    spec = read(path)
    ids, files = set(), set()
    for f in spec["frames"]:
        i = f["id"]
        require(type(i) is int and i >= 0 and i not in ids, f"Bad or duplicate frame ID {i}")
        require(f["split"] in ("source", "fit", "test"), f"Bad split {i}")
        ids.add(i)
        for name in [f[k] for k in ("real","ue","corrected","previous") if k in f]+list(f.get("probes",{}).values()):
            p = (base / name).resolve()
            require(p not in files, f"Reused image {p}")
            files.add(p)
    require(bool(ids), "No frames")
    return spec, base


def image(path):
    im = cv.imdecode(np.fromfile(path, np.uint8), cv.IMREAD_UNCHANGED)
    require(im is not None and im.ndim == 3 and im.shape[-1] in (3, 4)
            and im.dtype in (np.uint8, np.uint16), f"Expected 8/16 bit RGB image {path}")
    return im[:, :, 2::-1].astype(np.float32) / np.iinfo(im.dtype).max


def mask(base, name, shape):
    if not name:
        return np.ones(shape, bool)
    x = cv.imdecode(np.fromfile(base / name, np.uint8), cv.IMREAD_GRAYSCALE)
    require(x is not None and x.shape == shape, f"Wrong mask size {name}")
    return x > 127
