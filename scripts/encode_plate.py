"""Encode new zero-based 0000.png ... frames from build_scene.py as a silent BT.709 clip."""
import argparse
from fractions import Fraction
from pathlib import Path

import av
import numpy as np
from PIL import Image

from footage import require, check


def encode(folder, dest, fps, preset="medium"):
    paths = sorted(folder.glob("*.png"), key=lambda p: int(p.stem))
    require(paths and all(p.name == f"{i:04}.png" for i, p in enumerate(paths)),
            "Render a complete shot using --frames all")
    require(dest.suffix.lower() == ".mp4" and fps > 0, "Use an MP4 path and a positive fps")
    tmp = dest.with_suffix(".partial.mp4")
    require(not dest.exists() and not tmp.exists(), "Choose a fresh output")
    dest.parent.mkdir(exist_ok=True, parents=True)
    with Image.open(paths[0]) as im:
        w, h = im.size
        require(w%2 == h%2 == 0, "Use even dimensions")
    with av.open(str(tmp), "w", options={"movflags": "+faststart"}) as dst:
        stream = dst.add_stream("libx264", rate=fps)
        c = stream.codec_context
        c.width, c.height, c.pix_fmt = w, h, "yuv420p"
        c.colorspace = c.color_primaries = c.color_trc = c.color_range = 1
        c.options = {"crf": "15", "preset": preset, "g": str(round(2*fps))}
        for k, path in enumerate(paths):
            with Image.open(path) as im:
                require(im.size == (w, h) and im.mode in ("RGB", "RGBA"), f"Invalid PNG {path}")
                rgb = np.asarray(im.convert("RGB"))
            f = av.VideoFrame.from_ndarray(rgb, format="rgb24").reformat(
                format="yuv420p", src_colorspace=1, dst_colorspace=1)
            f.pts, f.time_base = k, 1/fps
            for packet in stream.encode(f):
                dst.mux(packet)
        for packet in stream.encode():
            dst.mux(packet)
    check(tmp, fps, [w, h], len(paths))
    require(not dest.exists(), "Destination in use")
    tmp.rename(dest)
    print(dest, w, h, len(paths), "frames")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("frames", type=Path)
    p.add_argument("--fps", required=True, type=Fraction)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument('--preset',default='medium',choices=['veryfast','fast','medium','slow'])
    a = p.parse_args()
    encode(a.frames, a.out, a.fps, a.preset)
