"""Make a silent, upright BT.709 CFR working plate and its exact time index from SDR footage."""
import argparse
from fractions import Fraction
import json
from pathlib import Path

import av
import numpy as np
from footage import source_digest, require, probe, index_by_time, check


def check_matrix(info, decoded, first, vp8_container_matrix):
    """Opt in only to a constant VP8 decoder fallback with explicit BT.709 stream tags."""
    require(first is None or decoded == first, "Decoded colour matrix changed mid-stream")
    if vp8_container_matrix:
        require(info["codec"] == "vp8" and (info["matrix"], info["primaries"], info["transfer"]) == (1, 1, 1),
                "--vp8-container-matrix requires a tagged BT.709 VP8 stream")
    require(decoded == 1 or (vp8_container_matrix and decoded == 5),
            f"Decoded matrix {decoded} conflicts with BT.709. Check the source colour tags and decoder.")
    return decoded


def normalize(video, out, fps, *, start=Fraction(0), stop=None, width=None,
              cfr_grid=False, vp8_container_matrix=False):
    require(fps > 0 and not out.exists(), "Use positive fps and a fresh output directory")
    identity = source_digest(video)
    info, pts = probe(video)
    rotation = info["rotation_degrees"]
    require(rotation % 90 == 0, "Bake non-orthogonal display transforms first")
    require((info["matrix"], info["primaries"], info["transfer"]) == (1, 1, 1)
            and info["range"] in (1, 2) and info["pixel_format"] in {
                "yuv420p", "yuv422p", "yuv444p", "yuvj420p", "yuvj422p", "yuvj444p"},
            "This path requires tagged 8-bit BT.709 YUV SDR. Convert HDR, log or untagged clips first.")
    w, h = info["size"][::-1] if rotation % 180 else info["size"]
    if width is not None:
        require(width>=16 and width<=8192 and h*width%w==0, "Width needs an exact source aspect")
        w,h=width,h*width//w
    require(w % 2 == 0 and h % 2 == 0, "H.264 4:2:0 needs even dimensions")
    grid = None
    if cfr_grid:
        require(info["nominal_fps"] not in ("None","0"), "No nominal frame rate")
        grid=Fraction(info["nominal_fps"])
    indices, error = index_by_time(pts, Fraction(info["time_base"]), info["duration_ticks"], fps, start=start, stop=stop, grid=grid)
    out.mkdir(parents=True)
    tmp = out / "source.partial.mp4"
    with av.open(str(video)) as src, av.open(str(tmp), "w", options={"movflags": "+faststart"}) as dst:
        s = src.streams.video[0]
        s.codec_context.thread_count = 5
        s.codec_context.thread_type = "AUTO"
        require(s.sample_aspect_ratio in (None, 0, 1), "Bake square pixels first")
        stream = dst.add_stream("libx264", rate=fps)
        c = stream.codec_context
        c.width, c.height, c.pix_fmt = w, h, "yuv420p"
        c.colorspace = c.color_primaries = c.color_trc = c.color_range = 1
        c.options = {"crf": "15", "preset": "fast" if w<=2048 else "veryfast"}
        k = 0
        matrix = None
        for i, frame in enumerate(src.decode(s)):
            matrix = check_matrix(info, int(frame.colorspace), matrix, vp8_container_matrix)
            require(frame.pts == pts[i] and not frame.is_corrupt and frame.rotation == rotation
                    and frame.color_range == info["range"]
                    and frame.format.name == info["pixel_format"], "Source changed or mixed metadata")
            if k == len(indices) or indices[k] != i:
                continue
            pixels = frame.to_ndarray(format="rgb24", src_colorspace=1, dst_colorspace=1)
            pixels = np.ascontiguousarray(np.rot90(pixels, rotation//90))
            while k < len(indices) and indices[k] == i:
                f = av.VideoFrame.from_ndarray(pixels, format="rgb24").reformat(
                    width=w, height=h, interpolation="LANCZOS", format="yuv420p", src_colorspace=1, dst_colorspace=1)
                f.pts, f.time_base = k, 1/fps
                for packet in stream.encode(f):
                    dst.mux(packet)
                k += 1
        require(k == len(indices), "Unexpected end of source")
        for packet in stream.encode():
            dst.mux(packet)
    check(tmp, fps, (w, h), len(indices))
    tmp.rename(out/"source.mp4")
    info.update(source_sha256=identity, working_sha256=source_digest(out/'source.mp4'))
    info.update(decoded_matrix=matrix, vp8_container_matrix=vp8_container_matrix, conversion_matrix=1)
    info.update(verified_cfr_grid=str(grid) if grid else None, working_size=[w,h], start_seconds=str(start),
                stop_seconds=str(stop if stop is not None else Fraction(info['time_base'])*info['duration_ticks']))
    info.update(output_fps=str(fps), output_frames=len(indices), max_time_error_ms=round(error, 4),
                repeated_indices=len(indices)-len(set(indices)), working_plate="source.mp4")
    np.save(out/"pts.npy", np.array(pts, dtype=np.int64))
    (out/"source_map.json").write_text(json.dumps(indices), encoding="utf8")
    (out/"manifest.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf8")
    print(out/"source.mp4", len(indices), "frames", fps, "fps, max error (ms)", round(error, 4))
    return info


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("video", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--fps", type=Fraction, default=Fraction(30))
    p.add_argument("--start", type=Fraction, default=Fraction(0), help="Seconds from first displayed image")
    p.add_argument("--stop", type=Fraction, help="Exclusive end in seconds")
    p.add_argument("--width", type=int, help="Optional plate width at the original aspect")
    p.add_argument("--cfr-grid", action="store_true", help="Use a verified nominal grid to avoid timestamp rounding judder")
    p.add_argument("--vp8-container-matrix", action="store_true",
                   help="Trust explicit BT.709 stream tags for VP8 with constant decoder matrix 5")
    args = p.parse_args()
    normalize(args.video, args.out, args.fps, start=args.start, stop=args.stop, width=args.width, cfr_grid=args.cfr_grid,
              vp8_container_matrix=args.vp8_container_matrix)
