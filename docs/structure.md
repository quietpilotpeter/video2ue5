# From camera tracks to an editable blockout

[简体中文](structure.zh-CN.md) · [Six-view inspector](../examples/passage/sample/blockout/review.html) · [Input example](../examples/passage/sample/structure.json) · [Camera solve](workflow.md)

## Define the checks first

Identify the edge that should hide a fixture, where the floor should reach each side of the image, and which branches should emerge behind a bend. Work in one solved part with undistorted pinhole views, square pixels, a centred principal point and consistent crop. Mask moving subjects. Use zero-based output indices.

Reserve views on approach, at the closest point and after a reveal. Aim for at least three additional translated views per anchor. Choose a near, middle and distant reference. Set `tolerance_px` from image size, blur and marking uncertainty. All measurements on `holdout` frames are excluded from geometric fitting. The camera solution may have used those frames. Keep the distinction when reporting results.

## Run the analytic example

```powershell
python examples/passage/run.py --lang en --out runs/passage
python scripts/build_scene.py runs/passage/blockout/scene.json --out runs/check --validate-only
```

Open `runs/passage/blockout/review.html`. Switch from F0 to F5 to see the partition uncover the rear panel. Use the plan to check the opening, route and viewing direction. Six analytic cameras with varying lenses supply measurements for three planes, a cut opening, a tee and two reserved views. Small errors here verify the numeric workflow only. The example has no film or editor dependency. To reproduce a broken route, copy `structure.json`, remove an edge from `Feed` while keeping the declared ports and rerun the structure command on the copy.

## Freeze the reference first

Before inspecting a candidate model, write a separate [evidence.json](../examples/passage/sample/evidence.json) from footage. Identify the source and interval, holdout views, pixel tolerance, walls, boxes, openings and routes. Explicitly declare empty groups. Never derive the inventory from the candidate. Missing evidence limits the result to `review` or `fail`.

- For each opening specify its parent `wall` and `face` (-1, 0, 1 along the left normal of A to B, measured in half thicknesses). Each `views` row gives frame, bottom A, bottom B, top B and top A in pixel pairs. Measure at least two held-out views. The tool projects corners of the generated aperture. Optional `size_m` and `tolerance_m` add independent width and height checks. Proxy spans alone cannot verify a cut.
- Give expected node pairs for each route. Check node locations with `positions` and pipe sizes with `diameters`. Use `bounds` for the center, size and yaw of a box or a whole wall. Wall measurements include only the solid pieces remaining after cutting. Review uncovered geometry visually.
- Optional `anchor_marks` checks fixed image observations against named 3D anchors, including supplied `xyz` points. For example, `"anchor_marks": {"Floor": [[2, 493.74, 402.28]]}` adds a held-out `[frame,x,y]` to the passage example. These clicks never enter the fit. They use the stricter reference or model tolerance and count toward frame coverage. They verify the anchor, not the surrounding mesh.
- Optional `visibility` records a fixed `xyz` point just in front of a surface and the expected states in reserved `views`. This check survives changes to the candidate's landmarks. See `PanelFace` in the sample. Duplicate poses cannot serve as independent training and validation exposures. Use different camera positions for the opening clicks.
- For an existing wall, replace `along` and `z` with `jambs` (bottom A and top B anchor names) and `max_offset_m`. With at least three complete observations use [fitted_walls](../examples/corridor/README.md) to solve an upright rectangle jointly. Document the inferred thickness and margins at A, B, bottom and top. Keep reserve clicks out of training.
- Document each supplied `xyz` in `note`. Unexplained points go to `untraced` and trigger review. Inspect `fits` and `fitted_walls`. Use `--baseline runs/white/report.json` for same-view regression with fixed evidence, cameras, canvas and tolerances. Reserve fresh views after tuning.
- On reload Blender writes `geometry.json` with the mesh inventory, evaluated extents along expected axes and 25 clearance probes per opening. Fine obstructions can fall between rays. UE checks primitive transforms and materials. Recheck authored detail in the actual export.

## Work from your own solve

1. Register a single `part_N`. Copy [basis.json](../examples/passage/sample/basis.json) and replace its three floor tracks with your observations. `origin` is the origin. `x` defines positive X. Supply their measured distance in `x_metres`. `floor` is a third feature on the same plane on the positive Y side. Avoid collinear marks. Each observation is `[frame,x,y]` on the `size` canvas. The solve writes focal lengths at `ref_width` 960. If scale is unknown, keep the arbitrary-scale sparse preview.
2. Triangulation uses only non-reserved track observations. Defaults are three or more views, maximum reprojection error 2.5 px and a 1.5° baseline check. RANSAC uses `--tolerance` 0.025 metres and `--minimum` 24 distinct points by default. Adapt these to the geometry. Review the numbers rejected for weak baselines, depth and residuals.
3. Inspect `survey.json` for normals, support, bounds, residuals and position. The equation is `normal · xyz + d_m = 0`. Labels use an 8° tolerance from horizontal or vertical. Disjoint patches may share a plane. Verify faces, gaps and occlusion independently. Point coverage alone cannot identify a wall end or opening. Check IDs again after a new survey.
4. Fill in `layout.json` using the example. Supply `--survey` for plane intersections. This cross-checks poses, size, reserved frames and focal reference. With a calibrated Z-up motion file you may skip the first command and omit `--survey` and plane IDs. Each motion record is `[camera_center_xyz,camera_to_world_3x3,focal_px]`. Rotation columns point right, down and forward. Preserve unsolved entries as `null`.

```powershell
python scripts/survey_structure.py runs/solve basis.json --part 0 --out runs/level
python scripts/structure.py runs/level/motion.json layout.json --survey runs/level/survey.json --evidence evidence.json --lang en --out runs/white
python scripts/build_scene.py runs/white/scene.json --out runs/inspect --blender "$env:BLENDER" --editor "$env:UE_EDITOR"
```

The last command is optional. Either editor can be used separately. The scene is in metres, Z up. `scene.json` contains registered poses only. `source_indices` maps them to the original output frames. `fps` is the inspection rate, default 6. Use the [full shot workflow](mesh-workflow.md) and verify timing separately before final rendering.

## Describe connections and measurements

| Field | Meaning and limits |
| --- | --- |
| `anchors` | Choose one method per short identifier. `point` tracks the same physical point, optionally at fixed `z`. `vertical` fits XY from arbitrary heights along one straight edge. Its design `z` defaults to zero. A curved silhouette moves with the camera. `planes` intersects three plane IDs or two plus `z`, with independent `marks`. `xyz` is supplied geometry. Use `note` to state the evidence. |
| `walls` | `a,b` name centreline anchors. Offset visible surfaces by half the wall thickness when needed. Give absolute `z` bounds and full `thickness`. Sorted, non-overlapping `openings` have `along` distances from a and a `z` interval. The builder cuts the wall into sections with real voids. It checks other oriented boxes against each void. Radius expansion for pipes is conservative at corners. |
| `boxes, contacts` | Supply anchor, optional world `offset`, full `size` and `yaw` in degrees about Z. Contacts refer to two output box names with an allowed `gap_m` interval. Positive means separated and negative means penetration. This is a signed separating-axis measure. Diagonal distances can differ from Euclidean clearance. |
| `routes` | Each network declares a `diameter`, expected node `degree` and observed pairs in `edges`. Ends, bends and tees usually have one, two and three ports. Check self-links, duplicate edges, orphaned components and missing branches. Give non-joining crossings separate nodes. Each link becomes a straight editable cylinder. Model bends, clamps and insulation separately. |
| `spans` | Supply left and right finite segments as anchor pairs and `marks` as `[frame,row,left_x,right_x]`. Use two heights near each turn. Visible endpoints clamp to 0 and image width. Both signed shifts and width change are checked, including common drift. An absent intersection fails the check. |
| `visibility` | Name a `target` and list `views` with frame and `clear`, `outside`, `blocked` or the expected nearest blocker name. Rays test boxes and cylinders. Mark the visible surface, avoiding points inside an object. For full silhouettes, [inspect final frames separately](alignment.md). Camera-centre checks cover registered poses and straight chords between consecutive frames only. |

`pass` covers the declared checks. `review` indicates weak or missing evidence. `fail` indicates a conflict or exceeded tolerance. The latter two keep a draft for diagnosis and exit nonzero. In the inspector select local matching-aspect images named like `f00000012.jpg` for overlays by frame ID. Files stay in that browser session. Wireframes include hidden edges. Use `report.json` to locate blockers, deviations and failed rows. Fix major outlines, openings and near/far parallax before details, shadows and reflections.

## Optional surface check

If a seam might expose the storey below, check the saved mesh. Put ordered pairs of left and right world points in `strip.json`. One pair per cross-section defines the area expected to be continuous. Follow the bend with more pairs, omit intentional openings and name only the intended meshes.

```json
{"objects":["Deck","Landing"], "sections":[[[-1,0,0],[1,0,0]],[[-1,2,0.1],[1,2,0.1]]], "spacing_m":0.02, "tolerance_m":0.005}
```

```sh
blender -b --factory-startup --disable-autoexec shot.blend --python-exit-code 1 --python scripts/blockout_readback.py -- strip.json --coverage --out coverage.json
```

Replace the example dimensions and names. The tool probes both sides along the local normal, within the given distance in metres. `missed` counts gaps at the sampled points. Inspect `examples_m` and neighbouring frames. Gaps narrower than the spacing can escape detection. This separate test does not certify the blockout.

## Preserve first-pass evidence

Save the first complete output separately. Record the source interval, version, elapsed time, human interventions, missing poses, failed checks and independent findings in a [fresh record](../examples/passage/benchmark.json). Keep unknowns null. Compare agents using identical sources and constraints without supplying previous projects or reviews. Reuse the same observations for measuring improvement. If a reserved frame influenced a correction, choose additional unseen views for validation. Report unverified relationships separately.
