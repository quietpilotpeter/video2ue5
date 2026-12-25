# Bring a modelled shot into UE5

[简体中文说明](mesh-workflow.zh-CN.md) · [Camera and footage](workflow.md) · [Small scene JSON](../references/unreal.md)

For dynamic indirect light and final renders, use the same bundle with [Lumen and Movie Render Queue](mrq.md).

Use this route after deciding which surfaces, furniture, openings and light sources to model. If you need a first preview of registered landmarks, start with `sparse_scene.py`. A finished model still needs scene-specific authoring. The bundle transfers visible geometry at the first frame, named material instances and one animated perspective camera into a **new** local UE project. [Translating assemblies](moving-shots.md) can follow independent world-space paths. Unmarked objects retain their initial shape and pose. Object rotation, animated scale, skeletal animation and deformation still need separate work.

For a changing TV or monitor, [attach the display track](screens.md) after packing and before importing. Use the resulting bundle with `--lumen` and MRQ.

## Try a complete small example

From the repository root, set `BLENDER` and `UE_EDITOR` to your installed executables. Use a personal Python environment. The PowerShell commands below create new destinations. Keep each path fresh when repeating a step.

```powershell
python -m pip install -r requirements.txt
$py = (Get-Command python).Source
& $env:BLENDER -b --factory-startup --disable-autoexec --python-exit-code 1 --python scripts/example_bundle.py -- --out runs/ring
& $py scripts/import_bundle.py --bundle runs/ring/bundle --out runs/ring-ue --editor "$env:UE_EDITOR" --size 960x540 --frames 0,24,47
```

Look for the yellow sphere, brass hoop, plinth and their reflection as the lens changes. The example writes `study.blend`, `lights.json` and a transfer directory. Open `runs/ring-ue/Studio/Studio.uproject` and load `/Game/Take/L_Scene`. Play `/Game/Take/LS_Shot` with camera cuts enabled. `ue.json` lists the engine version, reload check, part and material counts, lens sample count and captured frame indices. Check the real PNGs too.

## Export your scene

Use a local file you trust. Save the authored scene first. Background export evaluates modifiers and temporarily joins objects in memory. Its output directory must be new. The export never saves over the source file.

```powershell
& $env:BLENDER -b --factory-startup --disable-autoexec "private/scene.blend" --python-exit-code 1 --python scripts/pack_scene.py -- --out runs/model --lights private/lights.json
& $py scripts/import_bundle.py --bundle runs/model --editor "$env:UE_EDITOR" --out runs/editable --frames 0
& $py scripts/import_bundle.py --bundle runs/model --editor "$env:UE_EDITOR" --reuse runs/editable --out runs/film --frames all
& $py scripts/encode_plate.py runs/film/ue --fps 30 --out runs/film/ue.mp4
```

Use the actual integer FPS of your take in the last command. `--reuse` reopens the original build in a separate editor session for capture. Close that project before trying this. The launcher checks the source manifest and creates a fresh output. Keep the original transfer directory intact. A lighting override during reuse allows a temporary change to `exposure` only. For geometry, material, rig or permanent curve changes, build again into a fresh directory. The saved level contains the lens track and the configured base exposure or curve.

- **Scene contract.** One Blender unit equals one metre. Use square pixels, a horizontal sensor fit and zero lens shift. World Z points up. UE uses centimetres, with the Blender Y axis mapping to UE X and Blender X to UE Y. The frame range includes both endpoints. UE index zero maps to the first frame. A camera row holds `[centre, rotation, focal]`. The columns of the rotation are right, down and forward. Focal length is in pixels at an image width of 960. Animate lens changes in Blender. Split cuts and independent solves first.
- **Objects.** Author meshes or convertible curves, text and surfaces. Assign objects an optional shared `part` custom property for an assembly pivot at its bounds. Use `hide_render` or `v2u_skip` to omit helpers. Multi-material meshes keep their slots. Realise instances before export. Keep unique material names, and reserve names starting with `V2U_` and `SM_0000_` for the exporter. The small helpers in `scripts/scene_kit.py` use metres and sRGB hex colours.
- **Materials.** Plain Principled colour, roughness and metallic values and directly connected image colour are supported. Bake layered nodes to ordinary local RGB maps before transfer. Author UVs on the active map. Supported colour maps are PNG, JPEG, TGA and BMP. For normal and roughness maps, see [Surface detail](#surface-detail). Validate procedural projections and transparency sorting separately. Transparent glass, emission, tint and named maps can be set through `scene_kit.mat`. The Blender file stays fully editable. Each UE actor is editable per assembly.
- **Safety.** Use only your own trusted input files, projects and executables. FBX, maps, path logs, camera tracks, caches, captures, audio and editor imports may reveal private data. Store them outside a public checkout. No networking or active-editor attachment is needed for the scene workflow after dependencies and editors are installed.

## Lighting and reflection

Start from the JSON written by the example. Coordinates are in Blender metres. The colour is six-digit sRGB. Point and rectangular sources use candelas. A directional `sun` uses the editor intensity. Calibrate against matched cameras. Default ambient fill is a simple approximation.

```json
{
  "ev": 0,
  "bounce": 0.18,
  "lights": [
    {"type":"rect", "name":"Panel", "p":[-0.9,-0.53,2.7], "aim":[0,0.21,0.32], "size":[1.3,1.3], "color":"FFF3DF", "power":15, "range":5, "shadow":true}
  ],
  "planes": [
    {"material":"Silver", "p":[0.45,1.406,1.16], "normal":[0,-1,0], "gain":0.78, "width":640}
  ]
}
```

A plane needs a dedicated material on its visible face. Point its normal toward the viewer. `p` lies on that face. The script creates a mirrored camera, film track, clip plane and render target. Set `opacity` from 0 to 1 to mix a thin reflection with the surface behind it. A small `ripple` uses the horizontal components of the surface normal on wrinkled horizontal film. Apply it only to suitable meshes. Optional `ranges` are inclusive frame pairs that limit offline probe refresh. Cover entry, exit and mirror-in-mirror views. Each extra capture costs GPU time. When multiple probes are active, the offline renderer refreshes the two preceding poses on first use, after a seek or when a probe re-enters its range. It clamps at frame zero and writes only requested images. Compare isolated samples against a continuous run when one reflective surface appears in another. Untracked free cameras and multiple reflections can differ from the shot.

For a static environment reflection, add e.g. `"environments":{"room":"Env_Room.png"}` and `"paint":{"Brass":{"environment":"room","gloss":0.25}}`. Supply `--environment-dir private/probes` at export time. Provide your own 2∶1 equirectangular colour captures in that directory. The centre faces Blender +Y. Use local `Env_name.png` or `Env_name.jpg` filenames. A single panorama approximates far reflections and has no local parallax. Optional paint keys include `rgb` in linear space, `rough`, `metal`, `alpha`, `emit`, `bounce` and the diffuse `transfer` scale.

### Optional soft diffuse pass

Install `python -m pip install -r requirements-bake.txt` in your own Python environment. Pass `--bake-python "$py"` after Blender's `--` on the example to try it. For a custom scene include a `vertex` object in the light settings and supply the same flag to `pack_scene.py`.

```json
{"vertex":{"spacing":0.07,"samples":14,"ao_samples":28,"scale":3.0,"power":0.92,"dynamic":0.11}}
```

This CPU path uses Embree rays for diffuse visibility from rectangular and point lights, plus short-range ambient occlusion. It estimates direct diffuse light with a constant fill. A smaller spacing adds vertices to low-density assemblies. Increase samples for smoother soft shadows. `scale` sets the encoded lighting range. `dynamic` retains a fraction of the lights for shading. It replaces the transfer copy's vertex colours. Keep a separate original if you use vertex paint. Re-export after moving lights or occluders. Hair, thin shells, custom normals, transmittance, emissive bounce and indirectly lit mirrors may need manual work. For movable objects use the dynamic route.

## Inspect and correct

For per-light runtime controls, material response, filtering reflective surfaces, native-size defect checks and depth-aware finishing, see [Final review](final-review.md).

Run `uv_check.py` in Blender before exporting. With a report only, the script scans original mesh UVs before modifier evaluation. It reports missing maps and polygons with negligible texture area. It does not detect arbitrary overlap or prove tangent quality after FBX conversion.

```powershell
& $env:BLENDER -b --factory-startup --disable-autoexec private/scene.blend --python-exit-code 1 --python scripts/uv_check.py -- --report runs/uv.json
& $env:BLENDER -b --factory-startup --disable-autoexec private/scene.blend --python-exit-code 1 --python scripts/uv_check.py -- --part Bay --out runs/fixed.blend --report runs/uv-fixed.json
```

Use exact assembly names, repeat `--part` as needed and inspect the corrected copy. It unfolds collapsed faces along a surviving UV edge. A fully collapsed or missing mapping gets face-local coordinates. Small side textures can change. Check seams before accepting it.

Compare complete base and probe renders with `scan_luma.py` using the same aligned reference. Change only exposure by a known amount between renders. Use a constant base EV and a positive step, verify actual pixel response, and exclude held-out frames. For example,

```powershell
& $py scripts/fit_shot_ev.py runs/base-scan.json runs/brighter-scan.json --base 0 --step 1 --skip 7 21 --limit 1.5 --out runs/ev.json
```

Copy the resulting `exposure` array into a full lighting file for a fresh build. Set `--breaks` to frame indices where a measured exposure jump should not be smoothed. The fit uses display luma and local response. It rejects a segment with no response. Reinspect clipping, colour, darker regions and abrupt motion. Check local image regions even when frame averages match.

Use `--size` at the original aspect ratio. The capture path reads back the transient target and the actual PNG dimensions, then removes any padding after PNG IEND. Start with a few full-size frames and budget disk space for every output. For comparisons, `wipe.py --pan-camera runs/model/manifest.json --shutter 0.30` optionally approximates short rotational motion blur on the rendered side only. It uses image-space filtering. Keep the original render for geometry, lighting and temporal review. See [comparison](workflow.md#compare).

## Surface detail

```python
plaster = mat("Lime", "FFFFFF", tex="lime.png", normal_tex="relief.png", rough_tex="rough.png")
```

Use PNG, TGA, JPEG or BMP. Prefer lossless data maps. A single file can fill multiple roles in `scene_kit.mat`. The exporter separates them and UE uses the slot to set colour space and compression. Inspect `checked_textures` in `ue.json` after reload. On opaque solids, supply OpenGL tangent normals (+Y) and linear roughness. UE flips the green normal channel and uses red for roughness. Bake complex node graphs first.
