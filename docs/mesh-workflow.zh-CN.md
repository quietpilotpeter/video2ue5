# 从 Blender 模型到 UE5 镜头

[English and JSON examples](mesh-workflow.md) · [原片与相机](workflow.zh-CN.md) · [白模工具](editors.zh-CN.md)

遇到画面变化的电视或显示器，在导出模型后、导入 UE 前[绑定动态屏幕材质](screens.zh-CN.md)。用新生成的目录配合 `--lumen` 和 MRQ 出片。

需要动态间接光、虚拟阴影和整段出片时，把同一份模型数据交给 [Lumen 与电影渲染队列](mrq.zh-CN.md)。

视频提供机位、比例和可见关系。相机解算后，需要按实拍补齐几何、材质、灯光和镜面。场景导出脚本读取首帧静态几何，并把相机的位置、方向、焦距逐帧写到 UE 序列。整套工具只在新目录建工程。已启动的编辑器、游戏运行和打包验收另行处理。

## 先验证工具

准备自己的 Blender 和 UE5，设置环境变量 `BLENDER` 和 `UE_EDITOR`。在仓库根目录的 PowerShell 里运行。使用独立的 Python 环境，每次给新的输出路径。

```powershell
python -m pip install -r requirements.txt
$py = (Get-Command python).Source
& $env:BLENDER -b --factory-startup --disable-autoexec --python-exit-code 1 --python scripts/example_bundle.py -- --out runs/ring
& $py scripts/import_bundle.py --bundle runs/ring/bundle --out runs/ring-ue --editor "$env:UE_EDITOR" --size 960x540 --frames 0,24,47
```

打开 `runs/ring-ue/Studio/Studio.uproject`，进入 `/Game/Take/L_Scene`，在 `LS_Shot` 中锁定相机切换轨道并播放。检查球、铜环、底座和镜面里对应的移动。`ue.json` 会记录工程重读、模型与材质数量、镜头关键帧和实际导出的帧号。三张抽帧都应与镜头比例一致。

## 换成自己的素材

1. 用 [原片流程](workflow.zh-CN.md) 建时间映射。按切镜和变焦划分稳定区间。分段结果要靠共同标点定向定尺，弱纹理处可用光流、直线和已知平面补充约束。单独留出未参与拟合的视角。
2. 在 Blender 内先确认门洞、地面、顶面、遮挡和数量，再做家具与材质。单位用米，场景单位缩放为 1。相机用透视、水平传感器、方形像素和整数帧率，镜头偏移为零。先保存源文件。
3. 需要在 UE 内整体移动的对象共用 `part` 自定义属性，省略时按对象名分组。排除辅助模型可用 `hide_render` 或 `v2u_skip`。每个组导出为一个带独立材质槽的静态网格，枢轴位于包围盒中心。用 [v2u_translate](moving-shots.zh-CN.md) 传递整组平移动画。旋转、缩放、骨骼、形变和未实现的实例需要另行处理。
4. 材质可取基础颜色、粗糙度、金属度和直接连入基础颜色的本地图像。复杂节点先烘成贴图，使用有效 UV。脚本建模可调用 `scripts/scene_kit.py`，支持组、盒、管线、旋转体和带 UV 的网格。颜色用 sRGB 十六进制，直接填 `rgb` 参数时使用线性值。保留材质名唯一，避免使用 `V2U_` 等导出器前缀。
5. 复制示例输出中的 `lights.json`，按现场改光源和镜面数据。矩形灯以米计尺寸，点光与矩形灯强度用坎德拉。镜面应独占一个材质。`p` 取反射面上一点，`normal` 朝向观察者。`opacity` 控制透明反射叠加量，`ripple` 适合水平薄膜，`ranges` 为离屏刷新区间，含起止帧。自由移动的观察者和多重反射仍需另测。材质可引用自有环境全景图，详见 [字段示例](mesh-workflow.md#lighting-and-reflection)。

```powershell
& $env:BLENDER -b --factory-startup --disable-autoexec private/scene.blend --python-exit-code 1 --python scripts/pack_scene.py -- --out runs/model --lights private/lights.json
& $py scripts/import_bundle.py --bundle runs/model --editor "$env:UE_EDITOR" --out runs/editable --frames 0
& $py scripts/import_bundle.py --bundle runs/model --editor "$env:UE_EDITOR" --reuse runs/editable --out runs/film --frames all
& $py scripts/encode_plate.py runs/film/ue --fps 30 --out runs/film/ue.mp4
```

最后一行替换为实际帧率。`--reuse` 用同一份导出目录和首次工程生成新一轮画面，工程应先关闭。试片需要全新曝光时可传完整 `--lighting`，复用时只允许临时修改 `exposure`。模型、灯组或正式曲线变更请另建工程。导入工具需要本地可信的输入，不要运行来源不明的工程。

## 画面和交付检查

单灯控制、反射面柔化与排除、亮暗面积、原尺寸异常检测和按场景深度估算相机位移见[成片检查](final-review.zh-CN.md)。

- **贴图。** `uv_check.py` 在 Blender 后台检查修改器之前的原始网格。仅传 `--report runs/uv.json` 会生成报告。需要修复时再提供一个或多个 `--part 组名` 和全新的 `--out runs/repaired.blend`。脚本会把压成线的面沿已有边展开，缺图时生成面内坐标。纹理接缝、任意重叠和最终切线需要人工复查。
- **柔光。** 需要静态漫反射时安装 `requirements-bake.txt`，在示例脚本的 `--` 之后追加 `--bake-python "$py"`。正式导出再按 [配置说明](mesh-workflow.md#optional-soft-diffuse-pass) 在灯光文件中加入 `vertex`。这一步用 CPU 计算面光源可见度和近场遮蔽，顶点颜色写在导出副本里。移动灯具和遮挡物后要重算。动态场景可以跳过这一步。
- **测光。** 选基线和只增加一档曝光的 UE 全片，用同一实拍各跑一次 `scan_luma.py`。检查像素读数确实改变。用 `fit_shot_ev.py` 拟合有上下限的曝光曲线，`--skip` 写预留帧，`--breaks` 写需保留的曝光突变点。把输出中的 `exposure` 列表放入全套灯光文件，再用新输出验证。均值接近仍要看局部高光、遮挡和色偏。
- **跳帧检查。** 镜子映到玻璃时，离屏抽帧可能混入上次机位的反光。多块反射面同时启用时，首次采集、跳帧或反射面重新启用都会先在前两个机位刷新反射，片头不足时沿用第一帧。只写出所选帧。请将独立抽帧与连续渲染逐帧核对，多次反射仍有近似。
- **分辨率。** 全片先做低成本预览和[独立盲审](../references/first-pass.md)，再按最终尺寸试渲。`--size` 保持原画幅。离屏采集会同时核对渲染目标和写出 PNG 的实宽高，避免编辑器静默把大图限制成方图。
- **对比。** [滑块和合成](workflow.zh-CN.md#对比) 支持同起点、同帧数、同尺寸的干净片。可选 `wipe.py --pan-camera runs/model/manifest.json --shutter 0.30`，仅对展示片的渲染侧按相机角速度近似转动拖影。保留干净版检查逐帧细节。预览无法证明碰撞、导航、交互或成品性能。
- **隐私。** 原片、识别标点、绝对路径、音频、贴图、工程、日志和私人对比页留在本地。外发包只收录核对过的示例媒体。

## 表面细节

```python
plaster = mat("Lime", "FFFFFF", tex="lime.png", normal_tex="relief.png", rough_tex="rough.png")
```

普通图片按用途导入。可直接使用 PNG、TGA、JPEG 或 BMP，数据贴图推荐无损。通过 `scene_kit.mat` 给同一图片分配多种用途时，工具会自动分开颜色与数据。UE 按槽位设置颜色空间，重开后在 `ue.json` 的 `checked_textures` 中记录核验结果。不透明实体材质的 OpenGL 切线法线会翻转绿通道，线性粗糙度取红通道。复杂节点先烘焙。
