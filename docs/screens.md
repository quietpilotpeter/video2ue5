# Timed screen materials

[简体中文](screens.zh-CN.md) · [Mesh export](mesh-workflow.md) · [Lumen and MRQ](mrq.md)

For a TV, monitor or sign whose content changes, [screen_atlas.py](../scripts/screen_atlas.py) rectifies the visible panel in the original video, packs one tile per output frame and writes a new transfer bundle. The UE importer binds it to the panel and keys `DisplayFrame` in Sequencer. For a stationary image use a single [local texture](field-guide.md#appearance).

## Prepare the surface

- Use a dedicated mesh assembly with one opaque, unlit material and positive emission. In Blender with [scene_kit](../scripts/scene_kit.py) use `group("Display")` and `mat("PanelImage", "FFFFFF", kind="unlit", emit=2.)` on the active face. Fit UV0 to the full display once. Keep the bezel, glass and physical occluders separate. Check the image orientation. A thin front surface avoids glowing edges.
- Pack the model with the matching camera, frame count and integer frame rate. Use the same normalized time index as the camera. The script reads the original video at full resolution even if the working plate was resized.
- Mark only the lit area, excluding foreground people, animals, glare and borders. People and animals depicted **in the programme** remain pixels in the texture. Never project the reference frame onto scene geometry.

## Project from a solved model

When the camera and display are already aligned, give the four corners of the active face in Blender world metres at the first frame, in top-left, top-right, bottom-right, bottom-left order. Replace the example coordinates with measured values.

```json
{
  "material": "PanelImage",
  "corners_m": [[-0.8,3,1.8],[0.8,3,1.8],[0.8,3,0.9],[-0.8,3,0.9]]
}
```

The script follows the packed camera, lens and any exported translation of this assembly. Use a centred pinhole camera matching the upright original. Omit `size` and `quad`. Optional `keys` can still specify `visible` and `gain`. Mark occlusions explicitly. Check projected corners against the original at the closest and most oblique views.

## Mark the corners in images

The example `private/screen.json` assumes 90 output frames. Replace the measurements with your own. Use this option when the 3D corners are unavailable or the original needs more precise image alignment. The script does not detect screens automatically.

```json
{
  "material": "PanelImage",
  "size": [1920, 1080],
  "keys": [
    {"frame": 0, "quad": [[400,210],[870,230],[863,500],[398,490]], "visible": [0,0,0.7,1]},
    {"frame": 89, "quad": [[512,224],[981,205],[993,483],[515,499]]}
  ]
}
```

- `material` matches the Blender material label exactly. `size` is the upright measurement width and height in pixels. Omit it for original resolution. Use the same aspect and crop as the upright original.
- `frame` is a zero-based output index. `quad` runs clockwise from the display's top left, then top right, bottom right and bottom left. Use image pixels with the origin at top left. A single key holds fixed corners. Otherwise cover every visible frame with increasing keys. Linear interpolation applies to geometry, visible bounds and gain. Add keys at changes of direction or supply a key per frame. The video uses the original timestamp map, including repeats.
- `visible` gives the usable rectangle in rectified screen coordinates `[left, top, right, bottom]` measured from the top left. Default is the whole display. Keep a small inset against an obstruction. The script samples that rectangle with a narrow filtering margin at its edge. Unknown areas stay dark. Use top-level `"hidden": [[20, 30]]` when the entire display is hidden for output frames 20–29.
- Only when an area shows **the same fixed graphic** in another view, add e.g. `"patches": [{"source":89,"frames":[0,25],"uv":[0.7,0,1,1]}]`. This fills only unobserved pixels in frames 0–24 using the measured area of output frame 89. Match brightness first. Never copy a moving face or mix programmes across cuts.
- Optional top-level `gamma` adjusts sampled RGB before the per-key linear `gain` is applied. Both default to 1. Check the model's emission and the rendered result at exposure changes. Avoid baking captured reflections into the display.

## Run and verify

Install the standard requirements. The commands assume a three-second 30 fps BT.709 SDR clip, an authored bundle at `runs/model` and a configured UE editor. Reuse the existing `normalize.py` directory when available. Keep the same trim as the camera.

```powershell
python scripts/normalize.py private/walk.mp4 --fps 30 --out runs/index
python scripts/screen_atlas.py private/walk.mp4 --timing runs/index --track private/screen.json --bundle runs/model --out runs/timed
python scripts/import_bundle.py --bundle runs/timed --editor "$env:UE_EDITOR" --out runs/lit --lumen
python scripts/render_mrq.py --build runs/lit --editor "$env:UE_EDITOR" --out runs/film
```

Use a fresh folder for each display, chaining output bundles with distinct assemblies and materials. Default `--tile auto` fits the largest of 512×256, 256×128, 128×64 and 64×32 for up to 512, 2048, 8192 and 32768 frames respectively. Padding defaults to 6 pixels per edge. Inspect small strips and memory use. For fixed detail request `--tile 512x256` and split long shots. Explicit oversize requests stop at the 8192 cap.

Use a new `normalize.py` index with `source_sha256`. Rebuild older indices with the original options. Matching dimensions and timestamps alone cannot establish source identity.

Inspect `Screen_*.json` for source indices, timestamps, rectangles, gains and atlas checksums. The importer checks the texture, material slot, parent binding and all key times and values after reloading the level. Inspect `ue.json` under `screens`. Render through MRQ to evaluate the sequence. Check cuts, partial occlusions, tile row boundaries and the final frame against the original. Blender keeps the authored material. This workflow targets UE cinematics and does not establish runtime media playback.
