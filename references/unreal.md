# Editable builds in Blender and Unreal Engine 5

For meshes, UVs, an animated focal length or planar reflections, see [the Blender transfer path](../docs/mesh-workflow.md) and [中文说明](../docs/mesh-workflow.zh-CN.md). The JSON examples below use primitives.


Use the editor executable installed on your own machine. Run from the repository root. Install the [Python tools](../README.md#quick-start) separately from the editors' embedded Python. The bridge uses only native editor modules and the standard library inside each editor.

[简体中文](../docs/editors.zh-CN.md)

## Scratch project

The [apartment](../examples/apartment/README.md) diagnostic is a 25-frame TV-corner exercise at 30 fps with four primitives. Its fixed lens approximates the measured poses. The complete walkthrough is a separate render.

Run `python demo.py --geometry-only --out runs/geometry` once. Set paths to real executables. In PowerShell, `$env:BLENDER` and `$env:UE_EDITOR` should point to Blender and UnrealEditor including the executable name. Omit an editor argument to build only the other one.

```powershell
python tools/doctor.py --blender "$env:BLENDER" --editor "$env:UE_EDITOR"
python scripts/build_scene.py runs/geometry/scene.json --out runs/take01 --blender "$env:BLENDER" --editor "$env:UE_EDITOR" --frames 0,12,24
```

The output folder must be new. Without `--project` the runner creates an empty content-only `Studio/Studio.uproject` beside `scene.blend`. It reads `Engine/Build/Build.version` relative to the editor binary. The tested layout is `Engine/Binaries/Win64/UnrealEditor.exe`. Open `/Game/VideoToUE5/Take01/L_Scene` and play `LS_Shot` in Sequencer. Camera keys start at 0 in UE and 1 in Blender.

Use `--frames all` for both image sequences, or omit `--frames` for editable files only. Blender uses Cycles on CPU with 16 samples by default. For a cleaner test use `--samples 32`, optionally `--optix` on supported NVIDIA hardware. UE exports per-pose SceneCapture2D LDR previews. The sequence is saved separately. These captures do not invoke Movie Render Queue. For a full-quality shot review [MRQ](../docs/mrq.md) and test temporal behaviour.

```sh
python scripts/encode_plate.py runs/full/blender --fps 30 --out runs/full/blender.mp4
python scripts/encode_plate.py runs/full/ue --fps 30 --out runs/full/ue.mp4
```

Both commands above expect a complete `--frames all` run with `--out runs/full`. Output PNG filenames are zero-based. Render `before.json` into a separate take with the same settings to reproduce the misplacement. For custom comparisons use [the player](../docs/workflow.md#compare).

## Existing project

Use a trusted, closed, backed-up .uproject. Opening any UE project may run its startup scripts, build shaders and write normal caches, logs and settings. Use a scratch project for isolation. Python Editor Script Plugin, Editor Scripting Utilities and Sequencer Scripting must be available. The launcher does not enable disabled plugins in an existing .uproject. Avoid project and repository paths with shell metacharacters.

```powershell
python tools/doctor.py --project "$env:UE_PROJECT" --folder /Game/Experiments/Take02
python scripts/build_scene.py runs/geometry/scene.json --editor "$env:UE_EDITOR" --project "$env:UE_PROJECT" --folder /Game/Experiments/Take02 --out runs/take02 --validate-only
python scripts/build_scene.py runs/geometry/scene.json --editor "$env:UE_EDITOR" --project "$env:UE_PROJECT" --folder /Game/Experiments/Take02 --out runs/take02
```

The map, sequence and Paint folder go to a new package directory. Existing or linked targets are refused. Each path segment starts with a letter and contains ASCII letters, digits and underscores. Check `ue.json` and `blender.json` for reload results. On failure inspect `exception.txt`, `editor.log` or `blender.log` in the new run. A failure can leave partial assets. Inspect them before retrying into a fresh folder. No auto-save of unrelated packages, source-control submission or recursive deletion is requested.

## Scene format

```json
{
  "version": 1, "width": 960, "height": 540, "fps": 24, "focal": 845,
  "target": [0, 0, 0.5],
  "eyes": [[-1, -4, 1.5], [0, -4, 1.5], [1, -4, 1.5]],
  "objects": [
    {"name":"Plinth","shape":"box","rgb":"237069","p":[0,0,0.5],"size":[1,1,1],"rot":[0,0,0]}
  ]
}
```

- Metres, right-handed. X right, Y forward, Z up. UE uses centimetres and swaps X/Y. `p` is the centre. `size` gives full local extents before rotation. Shapes are `box`, `sphere` and Z-aligned `cylinder`. Use unique simple identifiers and six-digit sRGB colours. Rotations use XYZ Euler degrees. Single-axis rotations transfer directly. Verify combined rotations against an asymmetric reference before using them for a custom build.
- `eyes` gives one camera centre per frame. The default camera looks at `target` with Z up. Avoid vertical look directions. Optional `rotations` override the target with one 3×3 camera-to-world matrix per sample, with right, down, forward columns. `focal` is in pixels at the declared width, principal point centred. Use constant intrinsics per shot.
- See [the diagnostic generator](../demo.py) for a complete example. Blender adds small bevels. UE uses built-in primitive meshes, coloured material instances with a small emissive contribution and two directional lights. This simple lighting rig illustrates the interchange. Custom meshes, textiles, glass and calibrated lighting require further authoring. No runtime code, character rig, navigation or performance budget is supplied.

## 中文速查

先执行 `demo.py --geometry-only` 生成布景清单。`--blender`、`--editor` 分别指定自己的程序路径，可只选一个。未指定 `--project` 时会在新输出目录建空白 UE 项目。指定已有工程时先关闭该工程、核实插件和目标目录，用 `--validate-only` 检查，再正式写入。不要向已有资源目录重复写入。UE 关卡为 `L_Scene`，序列为 `LS_Shot`。`--frames` 以 0 为起点，`all` 才会输出完整序列。实际出片、材质、阴影及运动稳定性需另行验收。
