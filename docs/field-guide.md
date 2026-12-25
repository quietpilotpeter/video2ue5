# From measurements to a finished shot

[中文工作流程](workflow.zh-CN.md) · [English workflow](workflow.md) · [Language settings](languages.md)

This guide connects the optional tools. Follow the route that matches the evidence available. Keep each job, generated report and trial under a separate local run directory. The linked Chinese notes include additional troubleshooting examples.

## Camera

[Camera notes in Chinese](../references/camera.md) · [Commands](workflow.md#estimate-cameras)

Map presentation timestamps before sampling. Check rotation, crop and pixel aspect at the first, middle and last frames and during turns. Split at cuts, lens changes or breaks in registration. For each part record the registered fraction, missing intervals, focal range, scale reference and held-out images. Use a known distance and shared landmarks to transform separate parts into the same coordinate system. Pure rotation does not recover depth.

Inspect the camera path from above and from the camera itself. Watch foreground edges when approaching a doorway and background edges during a pan. Overshoot often shows up between keys. Add observations where errors grow. Recheck contact and occlusion after any change to the lens, framing or scale.

## Geometry

[Spatial checks in Chinese](../references/reconstruction.md) · [First pass](first-pass.md) · [Close-ups](close-up.md)

Use the same stationary point in several translated views. Fit only on the chosen subset. Record the image size, crop, principal point and the source indices of withheld observations. See the [TV example](../examples/apartment/README.md) for local versus source indices.

`check_views.py` takes a motion array and a separate JSON specification. With the example below replace the positions, coordinates and frame number with measurements in the same solved space. A solid is an axis-aligned box with two opposite corners. Exclude the target's own surface from blockers. A positive axis gap indicates separation. Negative gaps on every axis indicate overlap.

```json
{
  "size": [960,720],
  "solids": {"partition": [[0,2,0],[1,2.1,2.6]]},
  "targets": [{"name":"Corner","xyz":[2,3,1.4],
               "views":[{"frame":0,"expect":"clear","uv":[620,340],"tolerance_px":4}]}]
}
```

```sh
python scripts/check_views.py runs/solve/part_0/keyposes.json runs/views.json
```

Treat these as line-of-sight and spacing checks. Check the actual meshes separately for thin rails, round parts, concave openings and partially hidden supports. Model visible edges, reveal thickness and shadow gaps before adding small props.

## Appearance

Use [print textures](prints.md) for measured, surface-bound static graphics.

[Material notes in Chinese](../references/appearance.md) · [Detail tests](micro-materials.md) · [Editable meshes](mesh-workflow.md)

Compare a bright and a dark view of the same material. Hold exposure and geometry steady when testing albedo, coating, roughness and normal scale. Check a broad highlight and a small bright detail on each shared coating before changing its roughness. Use a second viewing angle to verify parallax and reflection direction. Inspect glass thickness, transmission, refraction and the background separately.

Choose or combine existing maps, material libraries, scans, procedural surfaces and local image samples. Local sampling needs no extra prompt. Prefer original screen and print graphics on their own surfaces. Preserve people and animals in the artwork. Exclude live subjects, their shadows and reflections. Never project an entire reference frame or use it as a backdrop.

- **Displays.** Find the clearest view of the active screen. Rectify the visible content to the screen UVs and use it for emission. Keep the bezel and glass separate. Exclude foreground objects and glare. Use matching views to recover covered areas of the same image. For changing content, follow [source timestamps in Sequencer](screens.md) and avoid combining different images.
- **Print and surface colour.** Rectify signs, posters and package artwork or align curved patches in UV space. Remove cast shadows, reflections and highlights from albedo. Preserve markings and wear. If the detail is missing or obscured, record any approximation.
- **Check the result.** Change the viewpoint to check alignment and occlusion. Change the lighting to check for baked highlights and double shadows. Verify that the texture stays with the model and the screen still emits light.

## Lighting

[Source estimation in Chinese](../references/lighting.md) · [Calibration in Chinese](../references/light-balance.md) · [Render settings](mrq.md)

Create a job with unique frame IDs, paths relative to the job and disjoint `source`, `fit` and `test` sets. Compare matching, ungraded images. Record the source mask and camera intrinsics for the frame size. Avoid using clipped reflections as emitters. The `sun` mode clusters bright directions, `ceiling` uses a supplied plane height, and `shadow` uses observed shadow relationships. Check the spread, alternatives and unseen observations before accepting a candidate.

For an existing job, use only the commands whose inputs you have prepared. The grouping and probe layout in the [calibration example](../references/light-balance.md) controls which lights can change.

```sh
python scripts/light_sources.py job.json sources.json
python scripts/light_calibrate.py measure job.json measure.json
python scripts/light_balance.py fit job.json candidate.json
```

Render the candidate on the held-out views with the same camera and output transform. Then run `python scripts/light_balance.py verify job.json comparison.json --plan candidate.json`. Review tile luma, colour drift, contrast and clipped highlights by view. Keep genuine regressions visible. The `light_report.py` page takes a `verify` result from the calibration route. The `light_compare.py` page takes a `compare` result from the grouped route. Both accept `--lang`. User-authored review reasons retain their original language.

## Rendering

[Render notes in Chinese](../references/rendering.md) · [Reload checks in Chinese](../references/ue-readback.md) · [Final checks](final-review.md)

Use a new destination. Reopen the map and sequence, verify mesh and material assignments, camera bindings, playback range, animated focal length and cut coverage. Inspect representative PNG dimensions and the render log. Verify Lumen and virtual shadow settings on the running scene. Use short tests for exposure adaptation, moving reflections, fast rotations, thin geometry and shadows crossing mesh boundaries before rendering the entire shot. Keep clean frames separate from any temporal or photographic finish.

## Comparison

[Timing notes in Chinese](../references/comparison.md) · [Acceptance in Chinese](../references/acceptance.md) · [Player commands](workflow.md#compare)

Compare equal-length clips at the same pixel dimensions, time origin, display transform and frame rate. Check opening, closing, turns, reflections and edges at native size. Use the luma scan to select windows for investigation. Review the flagged frame and neighbours on both sources. A global score can hide a local mismatch. Keep the raw plate, the encoded delivery and any optional comparison distinct. For blind review use [independent review](first-pass.md#independent-review). State the actual visual coverage, unresolved defects and which tests used existing footage.

## Cleanup

[Detailed examples in Chinese](../references/cleanup.md)

Only remove regenerable frame caches when requested. Register new, dedicated cache directories before rendering with `cleanup_frames.py reserve`. Use `plan` to list the exact sequences, retained source files, protected assets and verified movies. Inspect the plan before applying it. The explicit `apply --confirm-delete` step can remove the planned frames. Stop if the set changed. Retain source media, scenes, textures, finished movies and user work. Use a new run for a retry.
