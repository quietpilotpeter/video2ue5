# 动态屏幕材质

[English](screens.md) · [网格导出](mesh-workflow.zh-CN.md) · [Lumen 与电影渲染队列](mrq.zh-CN.md)

电视、显示器或电子标牌的内容变化时，用 [screen_atlas.py](../scripts/screen_atlas.py) 从原片逐帧拉正显示区，按输出帧生成图集和新的模型导入目录。UE 导入时自动绑定屏幕材质，在序列中写入 `DisplayFrame` 关键帧。内容静止时直接用一张[局部贴图](../references/appearance.md#局部实拍纹理)。

## 准备屏幕

- 把显示面单独分组，使用一个不透明、无光照、自发光强度大于零的专用材质。用 Blender 的 [scene_kit](../scripts/scene_kit.py) 时，可用 `group("Display")` 建组并给显示面指定 `mat("PanelImage", "FFFFFF", kind="unlit", emit=2.)`。UV0 正向铺满屏幕一次。边框、玻璃和前方遮挡物分开建模，显示面做薄，避免侧面漏光。
- 按镜头实际帧数和整数帧率导出模型与相机。复用相机使用的时间映射目录。即便工作片已经缩小，脚本仍从原片分辨率取材。
- 只标记有效显示区，排除前景人或动物、眩光和边框。节目里的人或动物作为材质画面保留。严禁把整张实拍画面投影回场景。

## 已有模型和相机时

在 `private/screen.json` 填写首帧显示面的四个 Blender 世界坐标，单位为米，顺序为左上、右上、右下、左下。以下坐标须换成实测值。

```json
{
  "material": "PanelImage",
  "corners_m": [[-0.8,3,1.8],[0.8,3,1.8],[0.8,3,0.9],[-0.8,3,0.9]]
}
```

脚本根据导出的相机、焦距和分组平移逐帧计算屏幕位置。使用与正向原片匹配、主点居中的针孔相机。此模式省略 `size` 和 `quad`，仍可用 `keys` 设置 `visible` 和 `gain`。遮挡范围需单独标记。在最接近屏幕及斜视角度最大的机位复核四角。

## 用画面坐标标记四角

下面以 90 帧的 `private/screen.json` 为例，坐标须按镜头实测。缺少可靠的三维坐标，或需要微调图像对齐时，用这种方式。脚本本身不自动检测电视。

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

- `material` 填 Blender 材质原名。`size` 是标记时所用的正向画幅宽、高，省略时使用转正后的原片尺寸。比例和裁切须与原片一致。
- `frame` 从输出帧 0 开始。`quad` 按左上、右上、右下、左下排列，像素原点在图像左上角。只有一个标记时四角固定，否则按帧号递增并覆盖可见区间。四角、可见范围和增益在标记间线性插值。运动转折处加标记，必要时逐帧标记。画面按原片时间戳映射取样，保留重复帧。
- `visible` 表示拉正后屏幕的可用矩形，按从左上角起算的归一化坐标 `[左, 上, 右, 下]` 填写，默认使用整个显示区。靠遮挡边缘稍留余量。仅提取矩形内的画面，在边缘留少量像素供过滤，未知部分保持暗色。整屏被挡住时可在顶层加 `"hidden": [[20, 30]]`，对应第 20 至 29 帧。
- 只有确认另一帧的局部是**相同静态图案**时，才在顶层加 `"patches": [{"source":89,"frames":[0,25],"uv":[0.7,0,1,1]}]`。这会用输出第 89 帧的实测区域补第 0 至 24 帧的缺失部分，保留当前帧可见画面。先匹配亮度，不跨节目补图，不复制运动中的人脸。
- 可选的顶层 `gamma` 在逐帧线性增益 `gain` 之前调节取样 RGB，两者默认均为 1。镜头曝光变化时检查自发光和实际出帧，避免烘入屏幕反光。

## 生成与核验

安装基础依赖，准备三秒、30 fps 的 BT.709 SDR 原片，已导出的 `runs/model` 和配置好的 UE 编辑器。已有 `normalize.py` 时间映射目录时直接复用，截取范围与相机一致。

```powershell
python scripts/normalize.py private/walk.mp4 --fps 30 --out runs/index
python scripts/screen_atlas.py private/walk.mp4 --timing runs/index --track private/screen.json --bundle runs/model --out runs/timed
python scripts/import_bundle.py --bundle runs/timed --editor "$env:UE_EDITOR" --out runs/lit --lumen
python scripts/render_mrq.py --build runs/lit --editor "$env:UE_EDITOR" --out runs/film
```

每次指定新目录。多屏时逐块处理，上一份输出作为下一份模型输入，独立分组和材质。默认 `--tile auto` 从 512×256、256×128、128×64、64×32 中选择可容纳全片的最大规格，分别最多 512、2048、8192、32768 帧，默认每边留 6 像素。检查实际图集尺寸和远处窄条。需要保留细节时显式指定 `--tile 512x256` 并按镜头分段，超限会停止。单边上限 8192，注意多屏显存占用。

使用含 `source_sha256` 的新 `normalize.py` 清单，旧时间目录须按原片和相同参数重建。即使编码、尺寸和时间戳相同，也必须核对原片内容。

在 `Screen_*.json` 查看原帧序号、时间戳、取样范围、增益和图集校验值。导入器重开关卡后检查贴图、材质槽、父级绑定和每个关键帧的时间与取值，结果见 `ue.json` 的 `screens`。用 MRQ 渲染，核对换画面、遮挡、图集换行和最后一帧。Blender 保留原始材质。该流程用于 UE 过场序列，游戏运行时播放需另行验证。
