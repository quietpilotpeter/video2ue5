# Lumen, virtual shadows and Movie Render Queue

[中文](mrq.zh-CN.md) · [Author a mesh bundle](mesh-workflow.md)

Use this path for a continuous shot with changing indirect light, contact shadows and reflections. Tested on Windows with Unreal Editor 5.4.4, DX12, Shader Model 6 and the bundled Movie Render Queue plugin. Allow time to compile shaders and build mesh distance fields. Use a fresh local project for each lighting setup. The standard preview route remains available.

## Reproduce the small shot

Install `requirements.txt`, then set `BLENDER` and `UE_EDITOR` to the two executables. Run from the repository root. Skip the Blender command if the example already exists.

```powershell
& $env:BLENDER -b --factory-startup --disable-autoexec --python-exit-code 1 --python scripts/example_bundle.py -- --out runs/ring
python scripts/import_bundle.py --bundle runs/ring/bundle --out runs/lit --editor "$env:UE_EDITOR" --lumen --size 960x540
python scripts/render_mrq.py --build runs/lit --out runs/proof --editor "$env:UE_EDITOR" --start 9 --stop 18
python scripts/render_mrq.py --build runs/lit --out runs/film --editor "$env:UE_EDITOR" --size 3840x2160
python scripts/encode_plate.py runs/film/ue --fps 24 --out runs/film.mp4
```

The example has 48 frames at 24 fps. Use the actual frame rate and camera aspect for your own shot. A 4:3 shot at 3840 pixels wide needs `3840x2880`. Use new output directories. Keep the generated project closed while rendering. The build writes the scene and checks it on reload. The renderer opens it in a separate offscreen editor. The range includes the start and excludes the stop. A short proof has different temporal history, so render the complete sequence continuously for delivery.

## Calibrate the shot

- `--lumen` enables software Lumen GI and reflections, distance fields and virtual shadow maps in the generated project. It omits the vertex diffuse pass and sets synthetic bounce to zero. Preview lights scaled for baking can be much brighter here. Start with the original lamp `power`, check `shadow`, and tune the optional `indirect` multiplier from 0 to 6. Inspect explicit emissive materials separately.
- Copy the lights file and pass `--lighting runs/custom.json` to the import command. Measure window highlights, floor falloff, contact pairs and shadow widths before changing exposure. Set `pane_opacity` by unique part name for single-slot glass, for example `{"pane_opacity":{"WestWindow":0.26}}` as part of the lighting object. A value near one increases the glass material contribution. Verify the view behind the glass.
- For a measured colour transition, set `white_temp_keys` in the lighting JSON to one finite value per frame, 1500–15000 K. For a three-frame shot try `[6500, 6600, 6700]`. This curve takes precedence over `white_temp`. Use a neutral surface visible across the transition. Check the rendered colours on held-out frames. Leave it unset for fixed balance.
- Set `lens_flare_intensity` from 0 to 8. The cinematic default is 0.03. Compare a lamp passing a frame edge at 0 and at the chosen value before changing bloom. A flare cannot fix a misplaced source. On a fresh build check `saved_white_temp_keys`, `saved_exposure_keys` and `lens_flare_intensity` in `ue.json`. A non-cinematic preview without an explicit flare value reports null. Rebuild when changing these settings.
- Match individual sources and white balance before refining the exposure curve. Optional `white_temp` spans 1500 to 15000 K. `film_slope`, `film_toe`, `film_shoulder`, `vignette` and `motion_blur` accept 0 to 1. Native blur defaults to 0.35. Avoid applying a second shutter pass to the same image.
- Check `verified.json` before encoding. The renderer checks frame numbers, image dimensions and PNG integrity. `runtime.jsonl` records effective resolution, TAA, warm-up and console settings for each output frame. The default uses 100% screen percentage, 8 engine warm-up frames, 36 render warm-up samples (`--warmup`), and one temporal and one spatial sample. Review `editor.log` for shader failures or page pool warnings. A settings check cannot establish visual fidelity.
- Compare the decoded export at matching times in the same color range. Report both absolute brightness error by region and error after subtracting each frame mean. Include difficult transitions and untouched views. Check motion and silhouettes at full size. See [final review](final-review.md).
