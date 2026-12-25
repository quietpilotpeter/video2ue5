# Moving subjects in a continuous take

[简体中文](moving-shots.zh-CN.md) · [Geometry and materials](mesh-workflow.md) · [Movie Render Queue](mrq.md)

Track moving objects such as doors or vehicles. Mask people and animals in the live scene and omit their geometry and animation. For motion inside a display, use [timed screen materials](screens.md).

## Keep the original clock

Index the complete shot before choosing a delivery interval. The example uses a 30 fps timeline, taking the first sample at 5 seconds and stopping just before 27 seconds.

```powershell
python scripts/footage.py map original.webm --fps 30000/1001 --out runs/full
python scripts/normalize.py original.webm --start 5 --stop 27 --fps 30 --cfr-grid --width 3840 --out runs/plate
```

Use the actual source rate in the first command. Times are relative to the first displayed image. Fractions are accepted. Choose endpoints for an integer frame count. The tool rounds duration times rate to the nearest frame, with at least one frame. `source_map.json` contains absolute decoded indices. `manifest.json` records source size, working size, time window, repeats and maximum error against measured timestamps. The exported reference is silent. State when it has been upscaled.

Default sampling uses the nearest actual timestamp. Some cameras write a constant cadence with timestamps rounded to milliseconds. For these clips `--cfr-grid` verifies every timestamp against the nominal rate within half a time-base tick before sampling on the rational grid. This avoids clusters of skips and repeats caused by time rounding. Rate conversion itself can still require repeats. Omit the flag for variable-rate footage.

## Separate the camera from the subject

List stable background landmarks at different depths. Estimate scale from a known dimension and check it against a second constraint. When a large foreground object travels separately, draw exclusion masks over its changing silhouette. Keep visible supports and static background. At the solver's resized dimensions provide one 8-bit greyscale PNG per selected unique output frame. Index 42 uses `f00000042.jpg.png`. Black excludes features. White keeps them.

```powershell
python scripts/solve_camera.py runs/full --start 60 --end 180 --step 10 --width 960 --mask-dir private/masks --seed-pair 90 110 --out runs/background
```

Choose two distinct selected views with overlap, a matched pair and actual parallax. `--init-min-angle` sets the initial triangulation angle in degrees. Lower values can amplify depth uncertainty. Independent parts use separate origins and scales. With a stationary pan, fit orientation from static rays, keep the centre constrained and verify agreement with multiple overlapping moving-camera views. Transform both solutions to the same world axes before blending. Compare held-out rail edges, poles and occlusions. Feature reprojection error alone can hide a wrong moving reference frame.

## Transfer a moving assembly

For a rigid group that translates without turning, key the object or its parent in Blender. Assign a common `part` label to the exported geometry, then mark at least one member.

```python
mesh["part"] = "Carriage"
mesh["v2u_translate"] = True
```

The [exporter](mesh-workflow.md#export-your-scene) samples evaluated world transforms on every integer frame. All components of one marked assembly must have the same displacement and unchanged linear transforms. Version 2 bundles include `translation` as XYZ offsets in metres relative to the first pose. Static-only bundles retain version 1. The importer creates one linear transform track per marked assembly, reads back key times and positions and applies the same offsets during preview capture. Inspect `ue.json` and the rendered subject at the start, during a crossing and near the end. Camera and object tracks use zero-based output indices. Do not combine moving parts with static vertex lighting. Shape changes, rolling wheels and turns need separate animation.

```powershell
python scripts/import_bundle.py --bundle runs/model --out runs/build --editor "$env:UE_EDITOR" --lumen --max-turn 2 --max-step 0.5
```

The optional limits in this example allow two degrees of rotation and half a metre of movement per frame. Select limits based on the take and frame rate. A failed limit reports the offending frame pair before UE opens. Check units, axes, time bases and cuts. The peak values remain available in `job.json` under `continuity`.

## Exterior materials and checks

Set a material's `v2u_kind` to `cutout` with an RGBA PNG or TGA in `v2u_path` to use the texture's alpha mask. Keep material opacity at one. Inspect cutout silhouettes at delivery size. A sun can use `angle_deg` to control shadow softness. An optional lighting entry such as `"haze": {"density": 0.008, "start_m": 20, "falloff": 0.2, "max_opacity": 0.5, "color": "92A3BA"}` creates exponential height fog. `height_m` shifts the layer and `cutoff_m` can leave a distant sky dome unaffected.

Apply the [final checks](final-review.md) to both the raw sequence and the clean encode. `scan_blocks.py` lists `near_black_frames` separately from small dark squares. Each interval includes both ends and means the maximum display luma stayed at or below the threshold. Compare neighbours and the reference to distinguish missing output from a real fade. Check motion through all joins, distant repeated geometry, narrow glints, support contacts and the actual delivered comparison.
