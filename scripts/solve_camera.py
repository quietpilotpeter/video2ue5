"""Solve sparse keyframes of one upright, fixed-intrinsics video from a footage.py map directory."""
import argparse
from fractions import Fraction
import json
import math
from pathlib import Path

import av
import numpy as np
from PIL import Image
import pycolmap as co

from footage import require, check_source


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf8")


def pick(indices, start, end, step, extra):
    require(step > 0 and 0 <= start < end < len(indices), "Check --step and inclusive output frame range")
    require(all(start <= k <= end for k in extra), "Extra frames must fall within the chosen range")
    frames = sorted(set(range(start, end+1, step)) | {end} | set(extra))
    selected = {}
    for i in frames:
        # One source image supplies at most one independent observation.
        selected.setdefault(indices[i], i)
    require(len(selected) >= 3, "Need at least three distinct source images. Decrease --step or extend the shot.")
    # Preserve a real terminal pose when the final source exposure was repeated.
    selected[indices[end]] = end
    return selected


def extract(video, folder, info, pts, selected, width):
    w, h = info["size"]
    width = min(width, w)
    height = round(width*h/w)
    require(min(width, height) >= 96, "Keyframe dimensions too small")
    last = max(selected)
    written = []
    with av.open(str(video)) as src:
        stream = src.streams.video[0]
        require(stream.sample_aspect_ratio in (None, 0, 1), "Bake square pixels before solving")
        stream.codec_context.thread_count = 4
        require(stream.time_base == Fraction(info["time_base"]), "Source time base changed")
        for i, f in enumerate(src.decode(stream)):
            if i in selected:
                require(f.pts == int(pts[i]) and not f.is_corrupt and (f.width, f.height) == (w, h),
                        "Frame no longer matches timing index. Run footage.py map on this input.")
                name = f"f{selected[i]:08d}.jpg"
                pix = f.reformat(width=width, height=height, format="rgb24").to_ndarray()
                Image.fromarray(pix).save(folder/name, quality=95)
                written.append(name)
            if i == last:
                break
    require(len(written) == len(selected), "Source ended early")
    return width, height


def verify_masks(folder, chosen, dims):
    for k in sorted(chosen):
        path = folder/f"f{k:08d}.jpg.png"
        require(path.is_file(), f"Missing feature mask {path.name}")
        with Image.open(path) as mask:
            require(mask.size==dims and mask.mode=="L" and mask.getextrema()[1]>0,
                    f"Use usable 8-bit greyscale masks at keyframe size for {path.name}")


def solve(folder, dims, fx, threads, count, lock_focal=False, *, masks=None, seed_pair=None,
          min_angle=None):
    images = folder/"images"
    db = folder/"features.db"
    reader = co.ImageReaderOptions()
    reader.camera_model = "SIMPLE_PINHOLE"
    if masks is not None:
        reader.mask_path = str(masks.resolve(strict=True))
    if fx is not None:
        reader.camera_params = f"{fx},{dims[0]/2},{dims[1]/2}"
    features = co.FeatureExtractionOptions()
    features.num_threads = threads
    features.sift.max_num_features = 4800
    co.extract_features(db, images, camera_mode=co.CameraMode.SINGLE, reader_options=reader,
                        extraction_options=features, device=co.Device.cpu)
    matcher = co.FeatureMatchingOptions()
    matcher.num_threads = threads
    pairs = co.SequentialPairingOptions()
    pairs.overlap = min(count-1, 10)
    pairs.num_threads = threads
    co.match_sequential(db, matching_options=matcher, pairing_options=pairs, device=co.Device.cpu)
    opts = co.IncrementalPipelineOptions()
    opts.num_threads = threads
    if seed_pair:
        with co.Database.open(str(db)) as database:
            image_ids = {int(Path(im.name).stem[1:]):im.image_id for im in database.read_all_images()}
        opts.init_image_id1,opts.init_image_id2 = [image_ids[k] for k in seed_pair]
    if min_angle is not None:
        opts.mapper.init_min_tri_angle = min_angle
    if lock_focal:
        opts.ba_refine_focal_length = False
        opts.mapper.abs_pose_refine_focal_length = False
    opts.min_model_size = min(6, count)
    opts.random_seed = 17
    sparse = folder/"sparse"
    sparse.mkdir()
    return co.incremental_mapping(db, images, sparse, options=opts)


def export(models, total, chosen, folder):
    summary = []
    for index, model in models.items():
        if model.num_reg_images() < 3 or model.num_points3D() == 0:
            continue
        poses = [None]*total
        registered = []
        for im in model.images.values():
            if not im.has_pose:
                continue
            k = int(Path(im.name).stem[1:])
            require(k in chosen and poses[k] is None, "Image names do not match the selected output frames")
            cam = im.camera
            K = cam.calibration_matrix()
            require(cam.model_name == "SIMPLE_PINHOLE" and
                    np.allclose(K[:2, 2], [cam.width/2, cam.height/2], atol=1e-3), "Unexpected intrinsics")
            center = im.projection_center()
            c2w = im.cam_from_world().rotation.matrix().T
            poses[k] = [center.tolist(), c2w.tolist(), float(K[0, 0])*960/cam.width]
            registered.append(k)
        label = f"part_{index}"
        part = folder/label
        part.mkdir()
        write(part/"keyposes.json", poses)
        model.export_PLY(part/"points.ply")
        summary.append(dict(folder=label, registered=sorted(registered), count=len(registered),
                            missing_selected=sorted(chosen-set(registered)), points=model.num_points3D(),
                            mean_reprojection_px=model.compute_mean_reprojection_error()))
    return sorted(summary, key=lambda row: (-row["count"], row["mean_reprojection_px"]))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("timing", type=Path, help="Directory created by footage.py map")
    p.add_argument("--out", required=True, type=Path, help="New directory for this solve")
    p.add_argument("--step", type=int, default=10, help="Output-frame stride for sequential images")
    p.add_argument("--start", type=int, default=0)
    p.add_argument("--end", type=int, help="Last output index, inclusive")
    p.add_argument("--include", type=int, nargs="+", default=[], help="Extra output indices")
    p.add_argument("--width", type=int, default=1440)
    p.add_argument("--focal-px", type=float, help="Initial focal length at full source width, in pixels")
    p.add_argument("--threads", type=int, default=6)
    p.add_argument("--lock-focal", action="store_true", help="Hold the supplied calibrated focal length fixed")
    p.add_argument("--mask-dir", type=Path, help="One greyscale fNNNNNNNN.jpg.png per selected image, 0 excludes")
    p.add_argument("--seed-pair", nargs=2, type=int, metavar=("A","B"), help="Initialize with two selected output frames")
    p.add_argument("--init-min-angle", type=float, help="Minimum initial triangulation angle in degrees")
    args = p.parse_args()
    require(not args.lock_focal or args.focal_px is not None, "--lock-focal needs --focal-px")
    require(args.threads >= 1 and args.width >= 96, "Check --threads and --width")
    require(not args.out.exists(), "Choose a new output directory")
    info = read(args.timing/"manifest.json")
    require(not info["rotation_degrees"], "Normalize display rotation before indexing this shot")
    require(Fraction(info.get("pixel_aspect", "1")) == 1, "Bake square pixels before solving")
    video = Path(info["file"])
    require(video.is_file(), "Indexed video not found. Rebuild the time index at its new location.")
    if info.get("source_sha256"):
        check_source(video, info)
    idx = read(args.timing/"source_map.json")
    pts = np.load(args.timing/"pts.npy", allow_pickle=False)
    require(len(idx) == info["output_frames"] and len(pts) == info["decoded"] and
            all(isinstance(i, int) and 0 <= i < len(pts) for i in idx) and idx == sorted(idx),
            "Invalid source index")
    end = len(idx)-1 if args.end is None else args.end
    selected = pick(idx, args.start, end, args.step, args.include)
    if args.focal_px is not None:
        require(math.isfinite(args.focal_px) and args.focal_px > 0, "Invalid focal length")
    require(not args.seed_pair or (len(set(args.seed_pair))==2 and set(args.seed_pair)<=set(selected.values())),
            "Use two distinct selected frames for the seed pair")
    require(args.init_min_angle is None or 0<args.init_min_angle<90, "Check --init-min-angle")
    args.out.mkdir(parents=True)
    folder = args.out/"images"
    folder.mkdir()
    dims = extract(video, folder, info, pts, selected, args.width)
    if args.mask_dir:
        verify_masks(args.mask_dir, set(selected.values()), dims)
    fx = None if args.focal_px is None else args.focal_px*dims[0]/info["size"][0]
    chosen = set(selected.values())
    report = dict(video=str(video), source_sha256=info.get("source_sha256"), fps=info["output_fps"], output_frames=len(idx),
                  selected=sorted(chosen), keyframe_size=dims, reference_width=960,
                  solver=f"pycolmap {co.__version__}", camera_model="SIMPLE_PINHOLE",
                  coordinates="Each part has an independent unscaled frame. Null poses are unsolved.")
    co.logging.minloglevel = co.logging.WARNING
    report.update(initial_focal_px=args.focal_px, locked_focal=args.lock_focal)
    report.update(masked=args.mask_dir is not None, seed_pair=args.seed_pair, initial_min_angle=args.init_min_angle)
    models = solve(args.out, dims, fx, args.threads, len(chosen), args.lock_focal, masks=args.mask_dir,
                   seed_pair=args.seed_pair, min_angle=args.init_min_angle)
    report["parts"] = export(models, len(idx), chosen, args.out)
    registered = set().union(*(part["registered"] for part in report["parts"]))
    report.update(registered_unique=len(registered), missing_all=sorted(chosen-registered))
    for part in report["parts"]:
        keys = read(args.out/part["folder"]/"keyposes.json")
        part["focal_at_input_width"] = next(key[2] for key in keys if key)*info["size"][0]/960
    write(args.out/"report.json", report)
    require(report["parts"], "No usable sparse reconstruction. Check overlap, parallax and calibration.")
    for part in report["parts"]:
        print(part["folder"], f'{part["count"]}/{len(chosen)} keyframes, {part["points"]} points,',
              f'mean error {part["mean_reprojection_px"]:.2f} px')
    if len(report["parts"]) != 1 or report["parts"][0]["missing_selected"]:
        print("Partial or disconnected solution. Inspect gaps before using these poses.")


if __name__ == "__main__":
    main()
