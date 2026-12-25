# Munich basement passage

[4K portrait wipe](https://github.com/quietpilotpeter/video-to-ue5-open/releases/download/v1.0.0/Cellar-4K.mp4) · [4K desktop pair](https://github.com/quietpilotpeter/video-to-ue5-open/releases/download/v1.0.0/Cellar-Side-by-side-4K.mp4) · [简体中文](README.zh-CN.md) · [All films](../../README.md#footage-vs-ue5)

[![Two moments from the walk through the basement, each with footage on the left and UE5 on the right](preview.webp)](https://github.com/quietpilotpeter/video-to-ue5-open/releases/download/v1.0.0/Cellar-Side-by-side-4K.mp4)

**17 seconds · 25 fps · 425 frames · silent**

The camera passes the electrical cabinets, turns under the pipes and rounds the stair wall. The portrait film uses a moving divider at 2160 × 3840. The desktop version fits both complete views into a 3840 × 2160 frame.

## Why the stair corner mattered

At 13 seconds the distant door lined up closely in the first reconstruction, yet the blue fitting beside the stairs appeared too far to the right. Revising the depth of the stair wall and the position of the fitting changed how the near edge passed the camera.

![Frame 325. Footage, first reconstruction and revised reconstruction. White circles mark the near fitting and green circles mark the distant doorway.](frame-325.jpg)

| Horizontal position on frame 325 | Footage | UE5 · 01 | UE5 · 02 |
| --- | ---: | ---: | ---: |
| Blue fitting, white circle | 111 px | 367 px | 114 px |
| Edge beside the door, green circle | 1,454 px | 1,461 px | 1,462 px |

Positions are measured from the left edge of the 2,160 px wide plates. On this frame the near offset fell from 256 to 3 px while the far offset went from 7 to 8 px. This view informed the adjustment. Corridor width, light around the stairs and floor reflections still differ in motion.

## Source and render

The clip uses 01:08–01:25 of [Pittigrilli’s Munich basement walk](https://commons.wikimedia.org/wiki/File:Walk_through_a_seemingly_endless_cellar_below_an_appartment_block_in_Munich,_Germany.webm), released under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). The original 1080 × 1920 footage was enlarged for comparison. The UE5 view was rendered directly at 2160 × 3840.

The Blender scene uses modelled pipes, cable runs and fittings with procedural materials. The final UE 5.4.4 pass used [Lumen, Virtual Shadow Maps and Movie Render Queue](../../docs/mrq.md). Both films are separate downloads.

<details>
<summary>SHA-256</summary>

- Portrait · `3b60789d61e9eb359af5960f9ba87a5e781b977a118c3c76bce352a66fde789b`
- Desktop · `7096d1d0128d8a314a9494eee38938ea906bdfbe3635a01df62f0edbe14cd474`

</details>
