"""Scan aligned, clean CFR SDR videos or sample only requested native pixel regions."""
import argparse
import math
from fractions import Fraction
from pathlib import Path

import av
import cv2
import numpy as np

from footage import checked_plate
from light_data import require, write


def tail_percentages(y, limited):
    """Native pixel shares at display levels <= 10 and >= 245 without rounding Y'."""
    hist = cv2.calcHist([y], [0], None, [256], [0, 256]).ravel().astype(float)
    lo, hi = (24, 227) if limited else (10, 245)
    return 100 * hist[:lo+1].sum() / y.size, 100 * hist[hi:].sum() / y.size


def region_stats(y, limited, box):
    """Measure at native resolution, before the whole-frame resize."""
    left, top, right, bottom = box
    require(0 <= left < right <= y.shape[1] and 0 <= top < bottom <= y.shape[0],
            f"Region {box} outside {y.shape[1]}x{y.shape[0]}")
    patch = y[top:bottom, left:right]
    black, white = tail_percentages(patch, limited)
    if limited:
        patch = ((patch.astype(float) - 16) * (255 / 219)).clip(0, 255)
    lo, hi = np.percentile(patch, (10, 90))
    return dict(mean_y=float(patch.mean()), std_y=float(patch.std()), p90_minus_p10=float(hi - lo),
                near_black_pct=float(black), near_white_pct=float(white))


def sample_frames(path, fps, wanted, visit):
    """Use the first presentation timestamp and keyframe seeks on previously aligned CFR plates."""
    with av.open(str(path)) as video:
        require(video.streams.video, f"No video stream in {path}")
        s = video.streams.video[0]
        s.codec_context.thread_count = 4
        frames = iter(video.decode(s))
        first = next(frames, None)
        require(first is not None and first.pts is not None, f"No timestamped frames: {path}")
        start = first.pts * first.time_base
        visit(0, first, s)
        count = 1
        last = 0
        # Check one frame interval even for sparse targets that could alias another rate.
        second = next(frames, None)
        if second is not None:
            count += 1
            visit(1, second, s)
            last = 1
        for target in sorted(wanted):
            if target <= last:
                continue
            if target - last > max(1, round(fps / 2)):
                tick = math.floor((start + target / fps) / s.time_base)
                video.seek(tick, stream=s, backward=True, any_frame=False)
                frames = iter(video.decode(s))
            for f in frames:
                count += 1
                require(f.pts is not None and not f.is_corrupt, f"Invalid frame seeking F{target}: {path}")
                pos = round((f.pts * f.time_base - start) * fps)
                if pos < target:
                    continue
                require(pos == target, f"Requested frame {target} missing in {path}")
                visit(target, f, s)
                last = target
                break
            else:
                raise ValueError(f"Requested frame {target} missing in {path}")
        return count


def thumbnail(folder, i, frame):
    """Uniform, unannotated contact-sheet inputs. Never use these for native-scale measurements."""
    w = min(960, frame.width)
    h = max(1, round(w * frame.height / frame.width))
    small = frame.reformat(width=w, height=h, format="bgr24", src_colorspace=1, dst_colorspace=1)
    ok, data = cv2.imencode(".jpg", small.to_ndarray(), [cv2.IMWRITE_JPEG_QUALITY, 92])
    require(ok, f"Cannot generate thumbnail F{i}")
    with (folder / f"{i:08d}.jpg").open("xb") as out:
        out.write(data)


def measure(path, fps, regions=None, *, sparse=False, overview=None, step=None, checks=None):
    rows, samples = [], []
    info = dict(file=str(path.resolve()))
    first = coding = last = None
    if overview:
        overview.mkdir()

    def visit(i, f, stream):
        nonlocal first, coding, last
        where = f"{path.name} F{i}"
        require(f.pts is not None and not f.is_corrupt, f"Missing PTS or bad frame: {where}")
        stamp = f.pts * f.time_base
        if not i:
            ctx = stream.codec_context
            require(stream.sample_aspect_ratio in (None, 0, 1), "Normalize to square pixels first")
            require(ctx.color_primaries in (1, 2) and ctx.color_trc in (1, 2),
                    f"Convert to BT.709 SDR first: {path}")
            first = stamp
            coding = (f.format.name, f.colorspace, f.color_range)
            require(coding[0] in ("yuv420p", "yuv422p", "yuv444p", "yuvj420p", "yuvj422p", "yuvj444p")
                    and coding[1] == 1 and coding[2] in (1, 2),
                    f"Expected 8-bit planar BT.709 YUV with known range: {where} {coding}")
            info.update(size=[f.width, f.height], first_pts_seconds=float(first),
                        range="limited" if coding[2] == 1 else "full", format=coding[0])
        require(not getattr(f, "rotation", 0) and [f.width, f.height] == info["size"]
                and (f.format.name, f.colorspace, f.color_range) == coding,
                f"Normalize orientation, size and encoding: {where}")
        tolerance = min(Fraction(1, 4) / fps, max(f.time_base / 2, Fraction(1, 1000000)))
        require(abs(stamp - first - i / fps) <= tolerance,
                f"PTS mismatch at {where}, align both inputs at {fps} fps first")
        plane = f.planes[0]
        y = np.ndarray((f.height, plane.line_size), np.uint8, buffer=plane)[:, :f.width]
        if regions and i in regions:
            for box in regions[i].values():
                samples.append(region_stats(y, f.color_range == 1, box))
        if sparse:
            return
        if overview:
            last = (i, f)
            if i % step == 0:
                thumbnail(overview, i, f)
        a = cv2.resize(y, (384, 216), interpolation=cv2.INTER_AREA).astype(np.float32)
        if f.color_range == 1:
            a = ((a - 16) * (255 / 219)).clip(0, 255)
        tiles = a.reshape(3, 72, 3, 128).mean(axis=(1, 3)).ravel()
        rows.append([a.mean(), *tiles, *tail_percentages(y, f.color_range == 1)])

    if sparse:
        info["decoded_for_sampling"] = sample_frames(path, fps, regions, visit)
    else:
        checked_plate(path, fps, checks=checks, visit=visit)
        if regions:
            require(max(regions) < len(rows), f"Requested frame {max(regions)} missing in {path}")
        if overview and last[0] % step:
            thumbnail(overview, *last)
    if regions:
        info["samples"] = samples
    return info, np.asarray(rows, dtype=float)


def intervals(delta, threshold, minimum, fps):
    """Keep contiguous same-sign runs. Frame endpoints are inclusive."""
    hits = []
    for sign in (-1, 1):
        mask = delta * sign >= threshold
        edges = np.flatnonzero(np.diff(np.r_[False, mask, False]))
        for start, end in edges.reshape(-1, 2).tolist():
            if end - start < minimum:
                continue
            segment = delta[start:end]
            peak = start + int(np.argmax(sign * segment))
            hits.append(dict(start=start, end=end - 1, count=end - start,
                             start_s=round(float(start / fps), 6), duration_s=round(float((end - start) / fps), 6),
                             mean_delta=round(float(segment.mean()), 3), peak_frame=peak,
                             peak_delta=round(float(delta[peak]), 3)))
    return sorted(hits, key=lambda hit: hit["start"])


def review_windows(result):
    """One pass over overlapping incidents, with a link back to every source measurement."""
    events = []
    for track, report in (("ue", result), ("previous", result.get("previous"))):
        if not report:
            continue
        for area, runs in {"full": report["runs"], **report.get("tile_runs", {})}.items():
            for n, run in enumerate(runs):
                events.append((run["start"], run["end"], run["peak_frame"], track, area, n))
    windows = []
    for start, end, peak, track, area, n in sorted(events):
        if not windows or start > windows[-1]["end"]:
            windows.append(dict(start=start, end=end, inspect=set(), events=[]))
        window = windows[-1]
        window["end"] = max(window["end"], end)
        window["events"].append(dict(track=track, area=area, index=n))
        window["inspect"].update([start, peak, end])
        if end + 1 < result["frames"]:
            window["inspect"].add(end + 1)
    for window in windows:
        window["inspect"] = sorted(window["inspect"])
    return windows


def compare_regions(regions, inputs):
    require(len({tuple(track["size"]) for track in inputs.values()}) == 1,
            "Match input sizes before comparing native pixel regions")
    samples = {key: iter(track.pop("samples")) for key, track in inputs.items()}
    results = []
    for frame in sorted(regions):
        for name, box in regions[frame].items():
            row = dict(frame=frame, name=name, xyxy=box)
            row.update({key: next(stream) for key, stream in samples.items()})
            if "previous" in row:
                row["abs_error_change"] = {
                    key: abs(row["ue"][key] - ref) - abs(row["previous"][key] - ref)
                    for key, ref in row["real"].items()
                }
            results.append(row)
    return results


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("real", type=Path)
    p.add_argument("ue", type=Path)
    p.add_argument("--previous", type=Path, help="Aligned earlier UE render for regression checks")
    p.add_argument("--region", action="append", nargs=6, default=[],
                   metavar=("FRAME", "NAME", "X0", "Y0", "X1", "Y1"),
                   help="Repeat per frame and patch. Zero-based native pixels, right/bottom excluded.")
    p.add_argument("--fps", type=Fraction, required=True, help="Aligned output rate, e.g. 30000/1001")
    p.add_argument("--regions-only", action="store_true", help="Seek requested regions on aligned CFR inputs. No full scan.")
    p.add_argument("--overview", type=Path, help="New directory for uniform, unmarked real and UE thumbnails")
    p.add_argument("--step", type=int, help="Frame stride for --overview. Includes first and last.")
    p.add_argument("--checks", type=Path, help="Save full video checks for subsequent wipe or player generation")
    p.add_argument("--threshold", type=float, help="Absolute full-frame mean Y' gap, 0..255")
    p.add_argument("--min-seconds", type=Fraction, help="Minimum continuous time per direction")
    p.add_argument("--tile-threshold", type=float, help="Also screen each of nine fixed image regions")
    p.add_argument("--out", type=Path, required=True, help="New JSON file")
    args = p.parse_args()
    require(not args.out.exists(), "Choose a new JSON output path")
    require(args.fps > 0, "FPS must be positive")
    if args.regions_only:
        require(args.region and all(v is None for v in (args.threshold, args.min_seconds, args.tile_threshold,
                                                       args.overview, args.step, args.checks)),
                "Use --regions-only with --region and no full-scan options")
    else:
        require(args.threshold is not None and args.min_seconds is not None and args.min_seconds > 0,
                "Full scan requires --threshold and a positive --min-seconds")
        require((args.overview is None and args.step is None) or
                (args.overview and args.step and args.step > 0), "Use --overview with a positive --step")
        require(not args.checks or (not args.checks.is_file() and args.checks.resolve() != args.out.resolve()),
                "Use a separate checks directory for full scans")
    for value in (args.threshold, args.tile_threshold):
        require(value is None or 0 < value <= 255, "Use thresholds in (0, 255]")
    cv2.setNumThreads(1)
    regions = {}
    for frame, name, *coords in args.region:
        i = int(frame)
        require(i >= 0 and name.strip() and name not in regions.get(i, {}),
                f"Invalid or duplicate region: {frame} {name}")
        regions.setdefault(i, {})[name] = list(map(int, coords))
    if args.regions_only:
        paths = {"real": args.real, "ue": args.ue}
        if args.previous:
            paths["previous"] = args.previous
        inputs = {k: measure(v, args.fps, regions, sparse=True)[0] for k, v in paths.items()}
        measurements = compare_regions(regions, inputs)
        write(args.out, dict(scope="regions_only", fps=str(args.fps), sampled_frames=sorted(regions),
                             regions=measurements, **inputs))
        print(f"{len(regions)} sampled frames, no full scan, details in {args.out}")
        return
    if args.overview:
        folder = args.overview.resolve()
        require(not args.out.resolve().is_relative_to(folder) and (not args.checks or
                not (args.checks.resolve().is_relative_to(folder) or folder.is_relative_to(args.checks.resolve()))),
                "Keep reports and check records out of blind review folders")
        folder.mkdir(parents=True, exist_ok=False)

    def scan(path, role):
        return measure(path, args.fps, regions, checks=args.checks, step=args.step,
                       overview=args.overview / role if args.overview and role != "previous" else None)

    real, a = scan(args.real, "real")
    ue, b = scan(args.ue, "ue")
    require(len(a) == len(b), f"Different decoded frame counts: {len(a)}, {len(b)}")
    w, h = real["size"]
    x, y = ue["size"]
    require(w * y == x * h, "Match framing and aspect ratios first")
    minimum = math.ceil(args.min_seconds * args.fps)

    def summarize(render):
        d = render - a
        summary = dict(mean_delta=float(d[:, 0].mean()), mean_abs_delta=float(np.abs(d[:, 0]).mean()),
                       runs=intervals(d[:, 0], args.threshold, minimum, args.fps),
                       columns=["real_y", "ue_y", "delta"],
                       series=np.column_stack((a[:, 0], render[:, 0], d[:, 0])).round(4).tolist())
        summary['tails'] = dict(
            columns=['real_black_pct', 'ue_black_pct', 'real_white_pct', 'ue_white_pct'],
            units='Native pixel percentages at full-range Y <= 10 and Y >= 245',
            series=np.column_stack((a[:, 10], render[:, 10], a[:, 11], render[:, 11])).round(5).tolist())
        if args.tile_threshold is not None:
            summary["tile_threshold"] = args.tile_threshold
            summary["tile_runs"] = {f"r{k // 3 + 1}c{k % 3 + 1}": intervals(
                d[:, k + 1], args.tile_threshold, minimum, args.fps) for k in range(9)}
        return summary

    result = dict(real=real, ue=ue, frames=len(a), fps=str(args.fps), min_frames=minimum,
                  threshold=args.threshold, units="UE minus real Y' (0..255), zero-based inclusive frames",
                  **summarize(b))
    inputs = {"real": real, "ue": ue}
    if args.previous:
        prev, old = scan(args.previous, "previous")
        require(len(old) == len(a) and prev["size"][0] * h == prev["size"][1] * w,
                "Match the previous render's frame count and aspect ratio")
        inputs["previous"] = prev
        result["previous"] = dict(ue=prev, **summarize(old))
        result["mean_abs_delta_change"] = result["mean_abs_delta"] - result["previous"]["mean_abs_delta"]
    if regions:
        result["regions"] = compare_regions(regions, inputs)
    result["review_windows"] = review_windows(result)
    write(args.out, result)
    print(f"{len(a)} frames, {len(result['runs'])} full-frame intervals, "
          f"{len(result['review_windows'])} review windows, details in {args.out}")


if __name__ == "__main__":
    main()
