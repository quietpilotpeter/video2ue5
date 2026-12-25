# Inspect a finished camera move

[简体中文](final-review.zh-CN.md) · [Build the scene](mesh-workflow.md) · [Compare plates](workflow.md#compare)

Use a new take directory. Keep the original footage, unfiltered UE frames, finished clean render and any labelled comparison separate. Use display order starting at zero. Confirm the aspect ratio, orientation, timestamps, SDR transfer and range before measuring.

## Find defects that last a frame

Start with the small [moving mirror study](mesh-workflow.md). After creating `runs/ring/bundle`, render every frame to a fresh folder. Use an activated Python environment. In PowerShell run

```powershell
python scripts/import_bundle.py --bundle runs/ring/bundle --out runs/full --editor "$env:UE_EDITOR" --size 960x540 --frames all
python scripts/scan_blocks.py runs/full/ue --expected 48 --minimum 6 --maximum 40 --out runs/block-frames.json
```

Repeat the scan on the actual encoded clean video, passing its file path as the first argument. The video route accepts upright 8-bit planar SDR with a declared range. The PNG route expects one consecutive sequence numbered from zero. Use sizes in native pixels. A report contains candidate frame indices, top-left `xywh` rectangles and adjacent time intervals. Two different objects in consecutive frames can share an interval.

Check `near_black_frames` separately. It lists intervals where the entire image falls at or below the configured luma threshold.

Inspect each candidate at native size with its neighbours. A dark handle or a button can trigger the check. It can miss attached, coloured, translucent or irregular defects. Compare the same pixel area in the source, the UE output and the encode. Hold the camera and resolution fixed while changing one feature at a time. Compare an isolated capture with one after continuous playback. Test a post effect such as `bloom`, a single light and each reflection separately. Rebuild in a new directory for a lighting change and retest the full output. Avoid painting over suspect frames.

## Measure the right part of the image

`scan_luma.py` retains its original series and adds `tails.series` in full scans. The columns give reference and render percentages near black, then reference and render percentages near white, before downsampling. Full-range thresholds are ≤10 and ≥245. The equivalent limited-range codes are ≤24 and ≥227. Regional reports also include `near_black_pct` and `near_white_pct`.

Pick adjacent lit and shaded patches on a single surface. Compare the difference between their means in each take. Recheck the geometry if a patch falls on another object after a camera change. A matching average can conceal a missing shadow or clipped window. Measure projected endpoints and widths as fractions of frame width. Keep an independent view for verification.

## Change one material or light at a time

Edit the full lighting JSON for a new import. The following settings belong to the authored mesh path. Defaults preserve existing files.

| Setting | Scope and effect |
| --- | --- |
| `bloom` | Global UE post-process intensity from 0 to 8, default 0.17. Try 0 in a diagnostic take. |
| `lights[].dynamic` and `dynamic_shadow` | With vertex lighting, scale one light's runtime contribution by 0 to 8 and optionally cast dynamic shadows. The default multiplier comes from `vertex.dynamic` or 0.12. A zero multiplier leaves the baked contribution in place. Rebake changes to source power, positions or occluders. |
| `paint.<label>.response` | Optional artistic exponent from 0.25 to 3 for opaque vertex-lit materials. The transform is `0.425 * (max(light,0)/0.425)^response` after `transfer`. Default 1. Check contact shadows and highlights again after changing it. |
| `planes[].soften` | Horizontal and vertical sampling radii as viewport fractions in [0, 0.25]. Default [0, 0]. A nonzero radius adds 16 texture reads. Wide spreads can reveal repeated edges. |
| `planes[].tint` | Linear RGB multipliers in [0, 4], default [1, 1, 1]. Inspect both transmitted and reflected features. |
| `planes[].omit_parts` | Unique assembly labels from the manifest hidden from this capture alone. Use a part's `part` value, falling back to its `name`. Check both directions in mirrors and glass. Omissions deliberately remove some real reflections. |

### Check the same reflection filter on different surfaces

The importer prints the configured filter diameter in capture pixels and records it in `job.json` under `reflection_filters`. The size refers to the probe, which can be much smaller than the final image. Compare an extended highlight and a small bright symbol on all surfaces using the coat. If a single source turns into separated copies, hold the camera still and reduce only that plane's `soften`. Check the opposite view as well. A sharp reflection on stone can restore an unwanted hard outline on wood when they share a coat. Give unlike finishes separate material labels and planes, even when the surfaces are coplanar. Recheck the actual production size. The footprint values describe the sampling area and cannot predict a visible defect on their own.

## Optional camera shutter

For a static scene, use the same Blender file, metre scale and world axes as the exported camera. In the mirror example run

```powershell
python -m pip install -r requirements-bake.txt
& $env:BLENDER -b --factory-startup --disable-autoexec runs/ring/study.blend --python-exit-code 1 --python scripts/export_depth_mesh.py -- --out runs/depth.npy
python scripts/camera_shutter.py runs/ring/bundle/manifest.json runs/full/ue --triangles runs/depth.npy --shutter 0.34 --out runs/finished
```

The depth mesh uses evaluated opaque geometry at the first frame. Mark glass, sky and skipped objects as described in the mesh guide. Omit `--triangles` for rotation and focal-length changes alone. The shutter fraction is relative to one frame. Start near zero for geometry review. The default streak cap is 0.075 of image width. Specify `--cuts` followed by the first frame of each subsequent shot. Preserve exposure changes inside a continuous move.

The filter uses each render and neighbouring camera poses, without mixing neighbouring images. It cannot reconstruct hidden surfaces, reflected or moving objects' true velocities, rolling shutter or depth of field. Look for smears at occlusion boundaries. Do not stack it with in-engine motion blur or the wipe's pan filter. Deliver a clear version alongside any finished version.

## Independent review

For a complex first reconstruction, follow [independent review](first-pass.md#independent-review). When repeating a review, start fresh reviewers with empty histories. Give them only neutral copies of the source and the final clean export, timing and orientation facts, and separate output folders. Keep prior conclusions, issue lists, sample selections and project files out of their brief. Record checksums before review. Ask for first-hand observations, frame ranges, native crops, confidence and actual coverage. Separate the reviewers' findings from later measurements. If a file changes, review the new bytes again. Disclose any self-review or reduced sampling.
