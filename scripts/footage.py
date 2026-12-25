"""Build a source-time index or decode and check a comparison master. Requires PyAV and NumPy."""
import argparse
from bisect import bisect_left
from fractions import Fraction
import hashlib
import json
from pathlib import Path

import av
import numpy as np


def require(ok, message):
    if not ok:
        raise ValueError(message)


def source_digest(path):
    with Path(path).open('rb') as src:
        return hashlib.file_digest(src, 'sha256').hexdigest()


def check_source(path, info):
    require(info.get('source_sha256'), 'Missing original fingerprint. Rebuild the timing index from the original.')
    require(info['source_sha256'] == source_digest(path), 'Source SHA-256 differs from the timing index')


def probe(path, decode=True, *, visit=None):
    """Return presentation metadata and exact video PTS. Never trust nb_frames as a decoded count."""
    with av.open(str(path)) as container:
        require(container.streams.video, "No video stream")
        s = container.streams.video[0]
        c = s.codec_context
        timebase = Fraction(s.time_base)
        info = dict(file=str(path.resolve()), size=[c.width, c.height], codec=c.name,
                    nominal_fps=str(s.average_rate), time_base=str(timebase),
                    pixel_aspect=str(s.sample_aspect_ratio or 1),
                    declared_frames=s.frames, audio_tracks=len(container.streams.audio),
                    primaries=int(c.color_primaries), transfer=int(c.color_trc),
                    matrix=int(c.colorspace), range=int(c.color_range))
        if not decode:
            return info, []
        c.thread_count = 5
        c.thread_type = "AUTO"
        pts = []
        for frame in container.decode(s):
            require(frame.pts is not None and frame.time_base == timebase, "Missing or mixed video time base")
            require(not pts or frame.pts > pts[-1], f"Non-increasing PTS at index {len(pts)}")
            require(not frame.is_corrupt, f"Corrupt frame {len(pts)}")
            require([frame.width, frame.height] == info["size"], f"Size changes at index {len(pts)}")
            if not pts:
                info["rotation_degrees"] = int(getattr(frame, "rotation", 0))
                info["pixel_format"] = frame.format.name
            if visit is not None:
                visit(len(pts), frame, s)
            pts.append(frame.pts)
        require(pts, "No video frames decoded")
        span = pts[-1] - pts[0]
        if visit is not None and s.duration and s.duration > 0:
            require(s.duration > span, f"Check final frame duration or truncated track: {path}")
        if s.duration and s.duration > span:
            duration = s.duration
            origin = "video_stream"
        elif frame.duration and frame.duration > 0:
            duration = span + frame.duration
            origin = "last_sample"
        else:
            require(len(pts) > 1, "Unknown final frame duration")
            duration = span + int(np.median(np.diff(pts)))
            origin = "estimated_from_intervals"
        info.update(decoded=len(pts), first_pts=pts[0], last_pts=pts[-1],
                    duration_ticks=duration, seconds=float(timebase*duration), duration_source=origin,
                    step_ticks=sorted(set(np.diff(pts).tolist()))[:16])
        return info, pts


def index_by_time(pts, timebase, duration_ticks, rate, *, start=Fraction(0), stop=None, grid=None):
    """Tie-break toward the earlier image. Keep legitimate repeats when upsampling."""
    duration = duration_ticks*timebase
    end = duration if stop is None else stop
    require(rate>0 and 0<=start<end<=duration, "Check rate and half-open time interval")
    step = 1 / (timebase*rate)
    n = max(1, int((end-start)*rate + Fraction(1, 2)))
    # Some containers alternate 33/34 ms steps for a verified 30000/1001 source.
    # A nearest-PTS map can alternate skip and repeat around a half-frame boundary.
    stamps = pts
    if grid is not None:
        require(grid>0 and timebase*grid<=Fraction(1,4), "Need sufficiently fine timestamps for a CFR grid")
        stamps = [pts[0]+j/(timebase*grid) for j in range(len(pts))]
        require(all(abs(a-b)<=Fraction(1,2) for a,b in zip(pts, stamps)),
                "PTS deviate from the specified grid by over half a tick. Use measured timestamps.")
    indices, worst = [], Fraction(0)
    for i in range(n):
        stamp = pts[0] + start/timebase + i*step
        k = bisect_left(stamps, stamp)
        if k == len(pts) or (k and stamp-stamps[k-1] <= stamps[k]-stamp):
            k -= 1
        indices.append(k)
        worst = max(worst, abs(pts[k]-stamp)*timebase)
    return indices, float(worst*1000)


def check_audio(path, start, length, rate):
    with av.open(str(path)) as container:
        require(container.streams.audio, "Expected audio, found none")
        count = 0
        peak = 0.
        for frame in container.decode(audio=0):
            require(frame.pts is not None and not frame.is_corrupt, "Invalid audio frame")
            t = frame.pts*frame.time_base
            if not count:
                first = t
            else:
                require(abs(t-end) <= max(Fraction(2, frame.sample_rate), frame.time_base),
                        f"Audio discontinuity at {float(t):.3f}s")
            end = t+Fraction(frame.samples, frame.sample_rate)
            a = frame.to_ndarray()
            require(np.isfinite(a).all(), "Non-finite audio")
            peak = max(peak, float(np.max(np.abs(a.astype(np.float32)))))
            count += frame.samples
        require(count and peak > 0, "Expected audible audio")
        tolerance = max(1/rate, Fraction(1024, frame.sample_rate))
        require(abs(first-start) <= tolerance and abs(end-start-length) <= tolerance,
                "Audio and video endpoints differ by more than a frame or AAC packet")
        return dict(samples=count, start_ms=float(1000*(first-start)),
                    end_delta_ms=float(1000*(end-start-length)))


def check(path, rate, size=None, frames=None, audio=False, *, visit=None):
    info, pts = probe(path, visit=visit)
    require(Fraction(info["pixel_aspect"]) == 1, "Bake square pixels before comparison")
    tb = Fraction(info["time_base"])
    if size:
        require(info["size"] == list(size), f'Expected {size}, got {info["size"]}')
    if frames is not None:
        require(len(pts) == frames, f"Expected {frames} frames, decoded {len(pts)}")
    tol = max(tb/2, Fraction(1, 1000000))
    for i, stamp in enumerate(pts):
        require(abs((stamp-pts[0])*tb-i/rate) <= tol, f"Expected {rate} fps, PTS mismatch at frame {i}")
    require(abs(info["duration_ticks"]*tb - len(pts)/rate) <= max(tb, Fraction(1, 1000)),
            "Video duration disagrees with decoded frame count")
    if audio:
        info["audio"] = check_audio(path, pts[0]*tb, len(pts)/rate, rate)
    return info


def _plan_check(plan, path, rate, signature):
    """Only read a sealed local cleanup plan. Never use its paths to open media."""
    from cleanup_frames import fingerprint, read, run_id
    require(plan.name == "plan.json" and fingerprint(plan) == read(plan.with_name("seal.json")),
            "Missing or changed verification plan")
    data = read(plan)
    require(data["run"] == run_id(plan.parent), "Mismatched verification run")
    for info in data["verified"]:
        name = info["file"]
        if Path(name) != path or data["protected"].get(name) != signature:
            continue
        # Legacy plans do not record the requested FPS. Only infer an exact uniform tick step.
        steps = info.get("step_ticks", [])
        if len(steps) == 1 and steps[0] * Fraction(info["time_base"]) * rate == 1:
            return info


def checked_plate(path, rate, size=None, frames=None, *, checks=None, visit=None):
    """Share verified video metadata only. A measurement always reads frames. Cleanup always uses check()."""
    if checks is None:
        return check(path, rate, size, frames, visit=visit)
    from cleanup_frames import fingerprint, regular
    path, checks = path.resolve(strict=True), checks.resolve()
    signature = fingerprint(path)
    key = json.dumps(["plate-v2", str(path), str(rate), signature]).encode()
    plan = checks.is_file() or checks.name.lower() == "plan.json"
    if plan:
        require(checks.is_file() and visit is None, "Use a dedicated directory or an existing sealed plan.json")
    receipt = checks / (hashlib.sha256(key).hexdigest() + ".json")
    info = None
    if visit is None:
        if plan:
            info = _plan_check(checks, path, rate, signature)
        elif receipt.is_file():
            try:
                saved = json.loads(receipt.read_text(encoding="utf-8"))
                encoded = json.dumps(saved["info"], sort_keys=True).encode()
                if saved["digest"] == hashlib.sha256(key + encoded).hexdigest():
                    info = saved["info"]
            except (ValueError, KeyError, TypeError, OSError):
                pass  # An incomplete receipt is a cache miss.
    if info is not None:
        require(Path(info["file"]) == path and (size is None or info["size"] == list(size))
                and (frames is None or info["decoded"] == frames), f"Verified clip does not match: {path}")
        require(regular(path) == signature[:5], f"Changed while reusing verification: {path}")
        print(f"Reused full video check: {path.name}")
        return info
    info = check(path, rate, size, frames, visit=visit)
    require(regular(path) == signature[:5], f"Changed during check: {path}")
    if not plan and not receipt.exists():
        checks.mkdir(parents=True, exist_ok=True)
        encoded = json.dumps(info, sort_keys=True).encode()
        try:
            with receipt.open("x", encoding="utf-8") as f:
                json.dump(dict(info=info, digest=hashlib.sha256(key + encoded).hexdigest()), f)
        except FileExistsError:
            pass  # Another producer finished the same input.
    return info


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="mode", required=True)
    for key in ["map", "check"]:
        m = sub.add_parser(key)
        m.add_argument("video", type=Path)
        m.add_argument("--fps", default=Fraction(30), type=Fraction)
        if key == "map":
            m.add_argument("--out", type=Path, required=True, help="New directory for time index")
        else:
            m.add_argument("--size", nargs=2, type=int, metavar=("W", "H"))
            m.add_argument("--frames", type=int)
            m.add_argument("--audio", action="store_true", help="Expect continuous, non-silent audio")
    args = p.parse_args()
    require(args.fps > 0, "FPS must be positive")
    if args.mode == "map":
        require(not args.out.exists(), "Choose a new output directory")
        info, pts = probe(args.video)
        idx, worst = index_by_time(pts, Fraction(info["time_base"]), info["duration_ticks"], args.fps)
        info.update(source_sha256=source_digest(args.video), output_fps=str(args.fps), output_frames=len(idx), max_time_error_ms=round(worst, 4),
                    repeated_indices=len(idx)-len(set(idx)))
        args.out.mkdir(parents=True)
        np.save(args.out/"pts.npy", np.array(pts, dtype=np.int64))
        (args.out/"source_map.json").write_text(json.dumps(idx), encoding="utf8")
        (args.out/"manifest.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf8")
    else:
        info = check(args.video, args.fps, args.size, args.frames, args.audio)
    print(json.dumps(info, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
