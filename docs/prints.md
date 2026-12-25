# Static prints from original footage

[中文](prints.zh-CN.md) · [Example and source](../examples/corridor/README.md) · [Timed screens](screens.md)

Prefer clear local graphics on posters, signs and packaging. Bind them to their own physical surfaces. Never project a whole frame. Mark live people, animals, shadows and reflections as occlusions. Retain people and animals depicted in the artwork. Use the timed workflow for a changing TV.

~~~sh
python scripts/print_textures.py private/walk.webm --recipe examples/corridor/prints.json --out runs/prints
~~~

The example covers a noticeboard, a printed illustration and a shaped slip. Inspect the frame numbers, PTS, time base, corners, ranking and contributing pixels in `prints.json`. For new tagged 8-bit BT.709 SDR footage, copy the [recipe](../examples/corridor/prints.json). Use the original `source_sha256` from a fresh `normalize.py` or `footage.py map` manifest.

| Field | Meaning |
| --- | --- |
| Top-level size | Optional upright annotation width and height at the source aspect. |
| material, size | Original material label and target texture dimensions, 4–4096 pixels per side. |
| views | Original decoded frame index starting at zero and quad in TL, TR, BR, BL order. Supply multiple candidate views if available. |
| Per-view exclude | Polygons in rectified UVs, origin top left, for occlusions, highlights or shadows. Candidates are ranked by sharpness, footprint and clipping. Alternatives fill excluded pixels only. Uncovered pixels stop the export. |
| Per-view light | Four optional linear illumination ratios to a neutral patch, in corner order, 0.125–8. Bilinear compensation follows rectification. Find a more evenly lit sample when illumination is unknown. |
| white, outline | Optional target paper white (1–255) and a single normalized UV cutout polygon. |
| key | For chalk or line art, e.g. `{"bgr":[0.114,0.587,0.299],"low":46,"high":97}`. The weighted BGR value controls opacity between thresholds. Optional color is a six-digit RGB ink color. |

Add `--bundle runs/model` to emit a new UE import bundle with the original material labels. Use dedicated assigned solid or cutout materials with nonrepeating UVs. For Blender, assign the extracted PNGs before exporting. Include any previously sampled prints in the same recipe to retain the source records. Attach timed screens afterwards. A person or agent must identify the surface, occlusions and lighting. Review near, oblique and relit views.
