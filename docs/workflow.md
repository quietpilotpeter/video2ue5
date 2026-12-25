# From a clip to a checked scene

[简体中文](workflow.zh-CN.md) · [Language settings](languages.md) · [Apartment walkthrough](../examples/apartment/README.md)

After registration, [check the blockout](structure.md). Reserve views before adjusting walls, openings or service routes.

## Ingest

Start with a local copy you may process. Use a short shot with textured static surfaces and some sideways travel. Reserve independent views before changing the scene. Keep each new result in a fresh directory. Run commands from the repository root in the activated environment.

```sh
python scripts/footage.py map clip.mov --fps 30 --out runs/timing
python scripts/normalize.py clip.mov --fps 30 --out runs/plate
```

The first command maps decoded PTS to the nearest source frame. Check `manifest.json` for range, rotation, source dimensions and max timing error. The second command is optional. It makes a silent upright working copy and also records the original mapping. It accepts tagged BT.709 8-bit SDR YUV footage with square pixels and even dimensions. Handle HDR, log, mixed formats or lens distortion before this step. Keep the original audio and timestamps separate. For a rotated clip, index the newly upright `source.mp4` again into a new folder before solving. `--fps 30000/1001` is supported.

## Estimate cameras

Install `requirements-solve.txt` first. Choose a fixed-lens interval. Frame ranges refer to output frames, start at 0 and include both endpoints. Use the actual frame count.

```sh
python scripts/solve_camera.py runs/timing --out runs/solve --step 6 --width 1440
python scripts/sparse_scene.py runs/solve --part 0 --points 500 --out runs/markers.json
```

Check `report.json` before the second command. Choose a part that covers your subject. Each part has its own origin and unknown scale. `keyposes.json` contains `[centre, rotation, focal]` for registered frames and nulls for everything else. Rotation columns point right, down, forward. Focal length is normalised to 960 pixels of width. `points.ply` is the matching sparse point cloud. A small reprojection error cannot establish the correct focal length or scene scale.

For lens changes split the range, for example `--start 30 --end 90 --step 3`. Supply `--focal-px` in original pixels if known. It is an initial estimate unless `--lock-focal` is set. A wrong locked value can produce plausible but incorrect depth. Pure rotations and textureless walls may leave gaps. Try new views with parallax or measured constraints. Never assume every input registered.

Validate without creating files, then optionally build a separate UE project. In PowerShell supply the path to UnrealEditor in `$env:UE_EDITOR`. The second command opens a background editor. Omitting `--project` creates an isolated scratch project. Blender is optional.

```powershell
python scripts/build_scene.py runs/markers.json --out runs/inspection --validate-only
python scripts/build_scene.py runs/markers.json --out runs/inspection --editor "$env:UE_EDITOR"
```

See [the editor bridge](../references/unreal.md) for a Blender-only build or a custom destination. The marker output is a camera inspection reel of coloured boxes, with arbitrary scale, one frame per registered pose, and a compact playback rate of 6 fps. `source_indices` maps back to the source timeline. Rebuild the actual geometry separately. The bridge does not infer complete rooms from sparse points.

## Model and check

Pick the same stationary corner in three translated views and save `[[frame,u,v], ...]` in `runs/marks.json`. Use actual pixels on the stated canvas. Keep a fourth view out of the fit. If calibration or cropping changes, transform the marks first.

```sh
python scripts/fit_point.py runs/solve/part_0/keyposes.json runs/marks.json --size 1920 1080
```

Choose a known physical distance and orient the scene before assuming metric dimensions. Test walls, openings, near/far occlusions, contact and count before polishing. Use `check_views.py` with [a visibility spec](field-guide.md#geometry). Recreate editable primitives from [this schema](../references/unreal.md#scene-format), or [transfer modelled Blender geometry, textures and animated lenses](mesh-workflow.md). For photometric work render matched ungraded frames, separate fit and holdout sets, adjust only measured light groups, then compare actual renders against the baseline. See [lighting](field-guide.md#lighting) and [validation](field-guide.md#comparison).

<a id="flow"></a>
## Refine a continuous camera between keys

Refresh map, normalize and solve together when upgrading older timing records. A repeated terminal exposure retains the last output pose. Repeats reuse that pose.

Map and normalize the same upright input at the same rate. Keep the sidecars. Register a single uncut take including both endpoints and every selected key.

```sh
python scripts/densify.py runs/solve runs/plate/source.mp4 runs/timing --part 0 --out runs/dense
```

The tool verifies matching source indices, preserves keys and copies the pose on repeated exposures. The default maximum key spacing is eight frames. It tracks shared features from both ends and rejects inconsistent round trips. Centers and focal lengths interpolate by source index. A robust optical flow residual corrects the interpolated rotation. Inspect flow.json for support, angle and flow errors. Apply the same leveling and scale as the geometry to motion.json in the original part coordinates. Positions between keys remain estimates. Register more frames for rapid translation, lens changes, weak support or occlusions. Verify reserved views and foreground crossings.

When a COLMAP track has several observations at one instant, survey_structure.py merges groups whose bounding box diagonal is at most two solve pixels. Otherwise it omits that view from that track. Inspect observations.merged_views and ambiguous_views. Manual marks still allow only one vote per frame.

## Compare

Use `--lang auto` for a browser-selected language or `--lang en` or `--lang zh-CN` for a chosen default. The [label file](languages.md) supplies bilingual captions and chapter names.

Prepare equal-length, aligned, zero-based H.264 MP4 plates with matching dimensions, aspect ratio and frame rate. `scan_luma.py` measures full-frame and optional nine-tile display luma on aligned SDR frames. Thresholds flag moments for review. Occlusion, material identity and spatial accuracy require visual checks.

```sh
python scripts/scan_luma.py runs/plate/source.mp4 render.mp4 --fps 30 --threshold 20 --min-seconds 0.5 --tile-threshold 35 --out runs/luma.json
python scripts/wipe.py runs/plate/source.mp4 render.mp4 --fps 30 --out runs/wipe.mp4
python scripts/make_slider.py runs/plate/source.mp4 render.mp4 --fps 30 --movie runs/wipe.mp4 --out runs/review.html
```

Use `--previous earlier.mp4` on the scanner and player to check regressions. Use `--left Blender --right UE5` to label synthetic comparisons accurately. Add `--font path/to/font.ttf` to the wipe for non-ASCII labels. Open the HTML in an H.264-capable browser and keep its relative video paths intact. Work on one drive. Open the HTML directly from disk. If serving it locally, use an HTTP server that supports byte-range requests for accurate seeking. Inspect motion, first and last frames and a held-out angle. Video checks verify duration and format, while camera and lighting alignment remain visual decisions.

## Data and side effects

The Python tools read local files and do not upload clips. Installing packages, editors or third-party agent hosts can involve network services. Check the host's media handling before sharing private footage. Keep generated JSON, HTML, camera solves, editor projects, renders and logs private until reviewed. Manifests use local paths. The optional cleanup helper needs explicit reservation, a checked plan and `apply --confirm-delete`. See [the cleanup procedure](field-guide.md#cleanup). The demo, build and tests never invoke cleanup on your footage.

## Portrait comparisons

Keep the horizontal sensor fit in Blender even for an upright camera. Set the actual render aspect at import and in MRQ. For a 9∶16 source, use `--size 2160x3840` for portrait UHD. A 1080 × 1920 reference enlarged to that size retains its original level of detail.

```powershell
python scripts/normalize.py walk.webm --fps 25 --width 2160 --start 68 --stop 85 --out runs/upright
python scripts/wipe.py runs/upright/source.mp4 render.mp4 --fps 25 --portrait-pair --out runs/desk.mp4
```

Use the actual clip times and rate. The desktop pair fits two upright images at full height in 3840 × 2160 with labels in the margins. It needs tall clips and short labels. Omit `--portrait-pair` for a moving divider at the input resolution. Set `--font` for non-ASCII labels. Open `make_slider.py` output with both clean MP4s beside the page.

If the decoder reports matrix 5 for VP8 while the stream explicitly specifies BT.709 primaries, transfer and matrix, check a known colour reference before deciding. The default rejects this mismatch. After choosing the stream tags, add `--vp8-container-matrix` to `normalize.py`. The manifest records both codes and the chosen conversion. Other conflicting or changing matrices still fail. A tag alone cannot establish the original camera colour.
