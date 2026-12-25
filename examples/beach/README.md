# Beach walk

[Download the 4K comparison](https://github.com/quietpilotpeter/video-to-ue5-open/releases/download/v1.0.0/Beach-4K.mp4) · [简体中文](README.zh-CN.md) · [All films](../../README.md#footage-vs-ue5)

[![The tower and shoreline in the original footage and UE5](comparison.jpg)](https://github.com/quietpilotpeter/video-to-ue5-open/releases/download/v1.0.0/Beach-4K.mp4)

**52.7 seconds · 3840 × 2160 · 30 fps · 1,581 frames · silent**

The film starts beside the lifeguard tower, turns into the sun and follows the waterline. Footage is on the left of the moving divider, UE5 on the right. In the middle of the walk, the divider moves to keep nearby pedestrians on the render side. The render omits people and their shadows.

## What to watch

| Time | Detail |
| --- | --- |
| 00:03 | Compare the tower railings, steps and cones. The window reflections are weaker in UE5 and the shadow on the sand is darker. |
| 00:06 | Watch the light spread over the roofs. The rendered sun sits a little higher above the buildings. |
| 00:08.60 | The original darkens for one frame during a lens change. The render keeps exposure continuous. |
| 00:23 | The view turns back toward the hotel wings and cranes. Check their overlap against the horizon. The depth of the distant buildings is estimated. |
| 00:38–00:46 | Follow the wave crests to the wet sand. The foam is brighter in the render and individual waves break at different times. |

## Reconstruction

The camera track uses landmarks on shore and the sea horizon. Four local patches of sand informed the relief mesh and normal map. A moving wave mesh meets the sloped beach, with separate material controls for foam and wet sand. The waves approximate the motion in the recording. No full camera frame was projected into the scene.

The Blender model was imported as 33 mesh groups with 46 materials. The final render used [Lumen, Virtual Shadow Maps and Movie Render Queue](../../docs/mrq.md) in UE 5.4.4. The footage and render were checked against the encoded comparison on all 1,581 frames.

## Media use

The beach video and previews are published for this showcase. They are excluded from the code’s MIT licence and have no CC0 dedication. Please contact the rights holder before reusing them. The original recording, audio, camera metadata and project files are omitted.

The full video is a separate release download. Its SHA-256 is `6c890daaad2402b0f6e3f56b2f92d263e441336ab946aa4bfbb2445b081a87c0`.
