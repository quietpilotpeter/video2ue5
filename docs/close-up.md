# Reconstruct a close-up

[中文](../references/close-up.md) · [One-photo example](../examples/dice/README.md) · [Material checks](micro-materials.md) · [Scene review](first-pass.md)

Use this workflow when one object carries the shot, the viewer can approach a surface, or a still reveals construction at full size. A short glimpse of a distant prop only needs the detail it actually shows.

## What the reference supports

1. Find the sharpest available original and the largest intended view. At the final resolution mark silhouette breaks, seams, corners, highlights and where objects meet. Check a neighbouring detail that already looks right.
2. Fix a scale anchor and match the lens or record the estimates. A single view leaves focal length, absolute depth and hidden surfaces ambiguous. Reserve another view when possible. With one photograph, set aside a few visible features and report their distances in image pixels. Never call these an unseen viewpoint.
3. In an isolated scene, build one difficult patch and enough of its surroundings to cast shadows and reflect. Make visible bevels, thickness, openings, supports and deformations editable. Check silhouette and cross-section under broad side light, then compare at the real lighting angle. Use independent materials that can be relit. Never project the full reference frame back onto the scene. [Local texture sampling](field-guide.md#appearance) is allowed by default. Prefer usable source samples for labels, packaging and displays. Bind them to the corresponding surface. For changing images use [timed emission](screens.md). Separate captured shading and reflections from diffuse colour.
4. Compare repeated parts with like parts. Manufactured spacings may be regular. Vary organic shapes through plausible compression, taper, broken edges and orientation. Inspect what touches both sides of a seam, the load path and any intentional clearance. Keep an actual overlap distinct from a small sampled gap.
5. Check [optical effects individually](micro-materials.md) before replicating the patch. Compare a clean diagnostic render with the intended aperture. Match near, in-focus and far details. Restore the final lens, display transform, lighting and frame rate before judging a deliverable.

## Fit a still life

Start with the camera and rigid poses. A rim can constrain width even when the base is hidden. Use stable marks such as screw centres to constrain rotation. Leave a separate detail out of the fit. Only adjust roll, dimensions or pattern spacing if the residuals show a consistent bias. Keep the adjustment if the reserved detail improves and the objects still fit together.

For a numerical fit, [still_fit.py](../scripts/still_fit.py) provides two functions. `project(xyz, (width, height), focal_px, roll)` takes camera coordinates (right, up, positive depth), a centred lens and clockwise roll in radians. Combine projected landmark offsets with `outline_errors(xy, [left, top, right, bottom])` on the projected silhouette. Use the same pixel scale and pass `None` for hidden or cropped limits. Report errors on fitted and reserved points separately. See the [worked fit](../examples/dice/solve.py).

## A useful first pass

Open [the local dice comparison](../examples/dice/review.html) after extracting the repository. Inspect the small gap under the violet die, the transition from pigment to resin and the rear markings seen through yellow. Follow the coloured light onto the paper. View [the low angle](../examples/dice/side.png) to inspect overlap and support. It has no photographic counterpart. These examples demonstrate the checks. Keep their images and measurements out of independent reviews of other scenes.

For a still, inspect the matched frame and the nearest useful crop. Add a grazing angle or side view to resolve uncertain thickness and contact. For a moving shot also inspect focus changes, moving reflections, thin edges and occlusion changes over time. A final UE target needs a reopened map and sequence, material checks and a clean frame in UE. The dice demonstration is a Blender study. Cycles node networks require separate translation and tuning for UE.

## Tools on a saved scene

Set `BLENDER` to the executable. The examples use PowerShell from the project root. First create the scene using the [rebuild command](../examples/dice/README.md#rebuild). Choose unused report paths.

```powershell
& $env:BLENDER -b --factory-startup --disable-autoexec --python-exit-code 1 --python scripts/shape_stats.py -- --blend runs/dice/scene/dice.blend --object Blue --object Violet --out runs/shape.json
& $env:BLENDER -b --factory-startup --disable-autoexec --python-exit-code 1 --python scripts/check_contacts.py -- --blend runs/dice/scene/dice.blend --object Blue --object Violet --support Paper --tolerance-mm 0.012 --height-check --out runs/contacts.json
python scripts/compare_details.py --view Photo examples/dice/reference.jpg full --view Render examples/dice/match.png full --region Support 0.273 0.312 0.352 0.178 --out runs/details.html
```

| Output | Interpretation |
| --- | --- |
| [Shape](../scripts/shape_stats.py) | Connected islands in each requested mesh, dimensions in mm, nearest centre spacing and orientation similarity within that mesh. Surface-area moments reduce bias from dense topology. A principal direction is used only if the largest eigenvalue exceeds the second by 5%. Otherwise the report uses the evaluated object orientation and leaves the long axis unset. Check `object_axes_mm`, particularly for cubes and discs. |
| Projected bounds | `frame_box_px` is a clipped rectangle in the full render, origin at the top left. It ignores occlusion, render borders and focus. Missing camera, panoramic projection, depth clipping or a fully off-screen piece can leave metrics unavailable. |
| [Contact](../scripts/check_contacts.py) | `direct` reaches a listed support, `linked` reaches it through other pieces and `unconfirmed` has no detected path. Follow `via` for one path. The gap is an upper bound from surface samples. The optional downward check samples the highest support at each vertex and reports the smallest signed vertical clearance. Use only with height-like surfaces. Negative values warrant a section view. |
| [Detail comparison](../scripts/compare_details.py) | Provide a title and a JPEG, PNG or WebP still followed by `full` or an oriented source box in pixels (left, top, width, height). Match the field of view and aspect ratio. Add named regions in fractional coordinates of the aligned crop. The viewer uses linked zoom and pan. Keep the images and HTML together. A different Windows drive creates a local file URL. Check paths before sharing. |

The mesh tools read the saved active scene at its current frame in background Blender. Named meshes are evaluated with modifiers and world transforms. Realize instances in a working copy. Confirm the scene scale, or pass a positive `--mm-per-unit`. Islands are numbered by lowest evaluated vertex index from zero. Splitting a seam or changing topology can change the IDs. Use `--object` and `--support` repeatedly to include all relevant parts.

Choose the contact tolerance from the real scale and permissible clearance. `--fail-on-unconfirmed` writes the JSON before signalling failure. An intersection can give a contact link. A narrow edge-to-edge gap can be missed. Contact checks cannot prove balance, friction, load-bearing capacity or a collision response. Verify suspicious results with a section, a side view or a direct distance measurement.

## Independent review

Apply [the same review protocol](first-pass.md#independent-review) to a complex first close-up, even if it is one still. Three fresh reviewers should inspect the same unmarked frames when supported. Report the actual reviewer count. For routine corrections recheck the target, contact partner, reflection and an unchanged anchor. If review alone was requested, stop after reporting the evidence.
