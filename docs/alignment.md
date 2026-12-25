# Check structure in motion

[简体中文](alignment.zh-CN.md) · [Scene review](first-pass.md) · [Lighting](mrq.md)

Pick a near corner, a distant static edge and one occlusion event before adjusting a walkthrough. Save a few other views for verification. Work on undistorted clean frames of identical size, framing and time. For each edge, compare the same image row in both views. A moving wipe can double a single object when the split lands between the two positions.

## Locate a vertical edge

Use a levelled Z-up solve with pinhole intrinsics. Mark one **physical straight edge** at any visible height in each selected frame. A moving outline on a curved surface or a different side of the same post can invalidate the result. Include views with horizontal camera translation. Aim for three or more views plus a separate check.

`motion.json` contains a list of `[camera_center_xyz, camera_to_world_3x3, focal_px]` poses in frame order. Rotation columns point right, down and forward. Use the focal length's original calibration width for `--ref-width`. Set `--size` to the width and height of the marked frames. The optional `--center cx cy` is in marked pixels and defaults to the image centre. Use a common crop for all frames.

`edge.json` contains `[frame, x, y]` rows, indexed from zero. For example, with a 960 × 540 view and a 750 px lens, place three level cameras at x = 0, 0.5 and 1 m, all looking along +Y from y = 0. The following marks should give x = 0.6 m and y = 5 m.

```json
[[0,570,210],[1,495,300],[2,420,265]]
```

```sh
python scripts/fit_vertical.py motion.json edge.json --size 960 540 --ref-width 960 --prior 0.8 5.5
```

The fit intersects a vertical with each marked row's plane, minimizing horizontal error with a robust loss. `--scale` sets its transition in pixels. Inspect signed residuals, largest error, prior placement and parallax warnings. Height varies per observation. The fit estimates XY only, in the pose coordinate system. Verify the result on unseen frames before moving a mesh. Two views can agree by construction. A pure rotation cannot resolve depth.

## Measure the render independently

Mark the clean export again. In `checks.json` use one row per frame, `[frame, near_reference_x, near_render_x, far_reference_x, far_render_x]`. Omit the last two fields when the distant feature is obscured. Save row heights and crops with the evidence. For an event use one consistent rule such as the first frame with the whole silhouette outside the image. Check the adjacent frames and record uncertain boundaries as ranges in your notes.

```json
{
  "width": 960, "frames": 96, "fps": 24,
  "samples": [[12,300,316,749,752],[24,150,177,735,737],[30,52,80]],
  "events": [{"name":"post leaves frame","reference":36,"render":38}]
}
```

```sh
python scripts/check_alignment.py checks.json
python scripts/check_alignment.py checks.json --max-error-px 30 --max-relative-px 26 --max-event-frames 2
```

Both differences use render minus reference. Positive means rightward or late. `relative_px` subtracts the far shift from the near shift. A shared shift suggests checking timing, pose and intrinsics. A large relative shift calls for checking the near mesh, depth, camera translation and the visibility boundary. These are clues. Verify each independently. Opposite timing errors for two crossings can survive a global retime.

The second command shows optional project limits. Exceeding a limit returns status 1 after printing JSON. Missing evidence for a requested limit is an error. Choose limits based on frame width, feature size, blur and repeatability. A low error on selected points says nothing about unmeasured geometry.

## Inspect connections

- Trace each route through the turn, including branches, couplings, supports, elbows and wall penetrations. Count runs on both sides. Inspect back-facing caps and the spaces between overlapping objects.
- Check entries and exits at every frame near a crossing. Track the same object through the occlusion. Confirm contact and negative space from a second viewpoint.
- Inspect wall thickness, the underside of steps, floor contact and the silhouette behind a bright light. Compare shadows and reflections after the structure is stable. Keep clean plates for [independent review](first-pass.md#independent-review).
- Measure clear width between wall and floor boundaries at the same two image heights. Repeat on a second frame. If distant anchors line up but that width changes, inspect the wall angle and depth of the return. Check both sides of each opening.
- Check the first few frames of a reveal as closely as its final disappearance. At a fast turn, compare frame-to-frame movement of two independent features. Inspect door edges, supports and nearby objects for exposure to the wrong side of an occluder.

<a id="segments"></a>
## Check ceiling seams and other sloping edges

A correct doorway width can coexist with a misplaced bulkhead. In each pair of clean, equally sized frames, mark where the **same edge** crosses two fixed columns. Use widely spaced columns, avoid occluded ends and keep the original aspect ratio. Include a separate view near the point where the edge disappears. Record visibility separately if either end leaves the frame.

```json
{"width":960,"height":540,"fps":30,"frames":90,
 "segments":[["beam",26,120,820,101,72,74,105],["beam",52,140,760,93,47,95,46]]}
```

Each row gives `[name, frame, x0, x1, ref_y0, ref_y1, render_y0, render_y1]`. Count from the top left, with y increasing downward. Use x0 < x1. The following example deliberately exceeds both limits on frame 26.

```sh
python scripts/check_alignment.py checks.json --max-vertical-px 10 --max-angle-deg 2
```

The report uses render minus reference. Inspect both endpoint errors, angle difference and `opposite_slopes`. A near-horizontal line may change sign within marking uncertainty. Choose tolerances for your resolution and baseline. For persistent reversals, check roll against other edges, then intersect rays with a known plane across views before changing the mesh. Recheck props that may now be hidden by the corrected wall.

<a id="arc"></a>
## Check a circular wall or column

In a leveled solve mark one consistent side of the cylinder, left or right in the image. Supply four or more fit views and at least one reserved observation. The example shows a level forward view. Replace both camera and marks together.

```json
{"size": [960, 540], "side": "right", "holdout": [1], "marks": [[0, 860.329, 250], [1, 728.64, 250], [2, 680.218, 250], [3, 569.432, 250], [4, 538.354, 250], [5, 357.027, 250]]}
```

```sh
python scripts/fit_arc.py motion.json arc.json --out circle.json
```

The initial signed tangent fit is refined on horizontal pixel residuals at the marked rows. Inspect center, radius, condition and individual errors. Similar viewing directions may allow different radii to match one outline. Constrain the base, crown or a lateral view. Verify arc endpoints, blockers and passage width separately. Fine stripes can alias into diagonals in a small preview. Inspect native frames before editing the geometry.
