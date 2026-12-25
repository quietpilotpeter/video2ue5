# Diagnose a surface at close range

[中文](../references/micro-materials.md) · [Close-up workflow](close-up.md)

Keep the geometry, camera, key light, white balance, exposure, samples and display transform fixed between each pair. Toggle one contribution, inspect the same point at full resolution and undo the toggle. An average brightness match can hide the wrong shape or highlight.

| Symptom | First observation | Controlled comparison |
| --- | --- | --- |
| A translucent grain looks waxy | Check the end profile and contact seam in neutral light. Compare edge, core and the small surface glint. | Toggle subsurface scattering, transmission and the surface coating separately. Relate the model scale to the scattering distance. |
| A highlight becomes a uniform band | Follow its width along a curved edge and look for a reflection of a real light source. | Move the light slightly. Restore it, then try constant roughness and a disabled micro-normal in separate passes. Preserve a manufactured brushing direction. |
| Through-colour is too dark or a second row of markings pops out | Check the wall thickness, face normals, refractive path and actual colour of the reverse surface. | Compare an opaque diagnostic pass, the clear material and the pigmented rear face. For the [dice](../examples/dice/review.html), compare the rear spots through yellow and violet separately. |
| A coated part looks detached | Inspect the actual gap, the lip, pressure and the receiving surface. | Leave the part and shadow fixed while disabling the receiver effect only. Compare front and grazing views. |
| Dark metal looks flat | Check edge radius, seam depth, a nearby bright reflector and coating boundaries. | Move to an oblique view and track whether the reflection travels around the edge. Test a neutral environment before editing the colour. |
| The editor looks softer than Blender | Align lens, crop, focal plane, screen percentage and output resolution. | Check an unblurred frame, then the final aperture. Inspect material slots, actual texture sampling, colour space, vertex data, normals and LOD before judging the encode. |

## Follow the contact onto both surfaces

A soft pad compresses, a folded edge bunches and a wet cup can leave a ring. Use the actual slope, force and material as evidence. A polished tabletop should retain its grain through a thin mark. Add liquid geometry only when the rim or accumulated thickness affects the silhouette. Keep any inferred effect reversible. When something moves, separate the trace left behind from the new contact area and check from a second angle. Preserve dry, clean surfaces unless the reference supports a change.

## Return to the shot

Check the intended subject, its neighbour and a previously correct feature at the original camera. Report what changed and what remains estimated. One still cannot uniquely determine a light rig, scattering depth, coating thickness or refractive index. Keep any artistic approximations visible in the material graph and document them.
