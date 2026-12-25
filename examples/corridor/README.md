# From coloured panels to glass doors · 4K corridor comparison

[Watch the 4K footage and UE5 comparison](Corridor-4K.mp4) · [Download MP4](https://github.com/quietpilotpeter/video-to-ue5-open/releases/download/v1.0.0/Corridor-4K.mp4) · [简体中文](README.zh-CN.md) · [Back to the project](../../README.md)

[![Entrance and exit. Each pair shows footage on the left and UE5 on the right.](comparison.jpg)](Corridor-4K.mp4)

**Portrait 2160 × 3840, 30 fps, 488 frames, 16.27 seconds, silent.** The moving divider shows footage on the left and UE5 on the right. It moves off screen to give each view a turn at full width. If your browser cannot preview the film, download the MP4 or open it in an H.264 player after extracting the ZIP.

## What to watch

- **0–5 s** — As the curved column moves out of view, watch the blue bench, noticeboard and coloured panels come into view.
- **5–11 s** — Follow the light through the gaps on the right and across the floor. Check the position of the glass doors in the distance.
- **11 s to the end** — Compare the curved wall, strips on the ramp, occlusion around the door frame and the changing TV image on the right.

## Production and limitations

The [camera solve](../../docs/workflow.md) started with [Angoca’s 8K recording](https://commons.wikimedia.org/wiki/File:FCE-310-1-AccessAuxiliarAuditoriumsFromMainAuditorium.webm). The original timestamps mapped the full walk to 30 fps. All 83 sampled views registered. Optical flow helped recover motion between them. Modelling and lighting required judgement by the artist or agent.

Multiple views informed the walls, ramp, exit and furniture in Blender. Local samples supplied the [noticeboard and posters](../../docs/prints.md) and a timed sequence supplied the [TV](../../docs/screens.md). Each texture belongs to its own mesh. No complete camera frame was projected into the scene. Bystanders appear only in the footage. People depicted in prints and on screen remain visible in the render.

After importing the [meshes and materials](../../docs/mesh-workflow.md) into UE 5.4.4, we reopened the project to check bindings and rendered at 4K using [Lumen, Virtual Shadow Maps and Movie Render Queue](../../docs/mrq.md). The exit height was estimated at 2.2 m. Local fill lights helped reproduce the bands of light on the floor. Their width and colour still differ. The trees and courtyard beyond the doors are simplified.

Angoca released the [original WebM](https://upload.wikimedia.org/wikipedia/commons/9/9b/FCE-310-1-AccessAuxiliarAuditoriumsFromMainAuditorium.webm) under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). The package includes the comparison and preview image. The 8K master, scene files and render caches stay outside the package.

<details>
<summary>Optional doorway measurement check</summary>

Run from the repository root with a fresh output folder.

~~~sh
python examples/corridor/run.py --out runs/exit --lang en
~~~

This separate [structure check](../../docs/structure.md) uses [eight archived poses](source.json). The [fit](structure.json) uses odd local frames and the [check](evidence.json) uses even ones. It tests 16 reserved corners at 864 × 1536 with a 6 px tolerance. The holdout applies only to the corner fit. The film used a fresh camera solve independent of these archived poses. The [local sampling recipe](prints.json) also works separately with the source.

</details>

[Beach walk](../beach/README.md) · [Munich basement passage](../cellar/README.md)
