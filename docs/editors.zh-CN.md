# Blender 与 UE5 编辑器

[English](../references/unreal.md) · [实拍流程](workflow.zh-CN.md) · [完整网格](mesh-workflow.zh-CN.md)

## 独立工程

在仓库根目录使用已激活的 Python 环境。环境变量指向本机 Blender 和 UnrealEditor 可执行文件。两个编辑器可只传其中一个。下面的[公寓校准练习](../examples/apartment/README.zh-CN.md)以固定中位焦距输出 25 帧小场景，包含墙、地板、电视和标记。

```powershell
python demo.py --geometry-only --out runs/geometry --lang zh-CN
python tools/doctor.py --blender "$env:BLENDER" --editor "$env:UE_EDITOR"
python scripts/build_scene.py runs/geometry/scene.json --out runs/take01 --blender "$env:BLENDER" --editor "$env:UE_EDITOR" --frames 0,12,24
```

在新目录查看 `scene.blend`、`Studio/Studio.uproject`。UE 中打开 `/Game/VideoToUE5/Take01/L_Scene` 与 `LS_Shot`。UE 和输出文件从第 0 帧开始，Blender 内部从第 1 帧开始。不传 `--frames` 只生成可编辑文件，传 `all` 输出整段。Blender 默认 CPU Cycles 16 个采样，UE 预览来自 SceneCapture2D。正式渲染见 [MRQ](mrq.zh-CN.md)。

## 已有工程

使用已关闭、可信、有备份的工程，先检查 Python Editor Script Plugin、Editor Scripting Utilities 和 Sequencer Scripting。工程启动可能执行启动脚本并写入缓存。为每次构建使用新的资源目录。

```powershell
python tools/doctor.py --project "$env:UE_PROJECT" --folder /Game/Experiments/Take02
python scripts/build_scene.py runs/geometry/scene.json --editor "$env:UE_EDITOR" --project "$env:UE_PROJECT" --folder /Game/Experiments/Take02 --out runs/take02 --validate-only
python scripts/build_scene.py runs/geometry/scene.json --editor "$env:UE_EDITOR" --project "$env:UE_PROJECT" --folder /Game/Experiments/Take02 --out runs/take02
```

核对 `ue.json` 和 `blender.json` 的重开结果。若失败，先查看日志和部分文件，换新目录重试。现有工程中的插件状态不会自动更改。

## 场景格式

参照[场景 JSON](../references/unreal.md#scene-format)。右手系，米制，X 向右，Y 向前，Z 向上。UE 转为厘米并交换 X、Y。物件中心为 `p`，`size` 为旋转前完整尺寸，`rot` 用 XYZ 欧拉角度。支持 `box`、`sphere`、`cylinder`。每个名字唯一，颜色用六位 sRGB。`eyes` 为逐帧机位，默认看向 `target`，也可用 `rotations` 指定右、下、前三列方向。`focal` 为声明宽度下的像素焦距。变焦镜头走[网格流程](mesh-workflow.zh-CN.md)。
