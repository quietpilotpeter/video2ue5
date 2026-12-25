# Changes · 更新记录

## v1.0.2 · Video2UE5

- Use `$video2ue5` in Codex. Cloning the repository or extracting the skill ZIP gives you a `video2ue5` directory. The comparison pages now show the same name.
- 在 Codex 中用 `$video2ue5` 调用。克隆仓库或解压技能包后，目录名均为 `video2ue5`。对照页同步使用新名称。
- New UE projects default to `/Game/Video2UE5/Take01`. Pass `--folder` for a different destination. Use the version that registered a render cache to clean it up.
- 新建 UE 场景默认写入 `/Game/Video2UE5/Take01`，可用 `--folder` 指定其他位置。清理已登记的渲染缓存时请使用登记时的版本。

## v1.0.1 · Still life · 静物还原

- Fit visible landmarks and silhouette limits together. Leave cropped or hidden edges out and check separate points before adjusting material detail.
- 用特征点和可见轮廓共同约束静物摆位，忽略遮挡或裁切的边缘，先检查留出点再调材质。
- Optionally bake focused light from transparent solids onto a flat surface. Regular photo and video work needs no additional packages.
- 静态透明物件可以按需烘焙平面上的焦散。常规照片和视频流程无需增加依赖。
- Rebuilt the [dice example](examples/dice/README.md) with full-resolution comparison and a low-angle check. Both homepages preview the beach, basement and corridor films. All four 4K downloads are available separately.
- 更新[骰子示例](examples/dice/README.zh-CN.md)，支持原尺寸对照和低机位检查。中英文首页可预览海滩、地下通道和礼堂走廊，四个 4K 文件均可单独下载。

## v1.0.0 · First public release · 首个公开版本

- Reconstruct editable Blender and UE5 scenes from reference footage or photographs. The guides cover camera solving, structural checks, materials, lighting and synchronized output in English and Simplified Chinese.
- 从照片或视频还原可编辑的 Blender 和 UE5 场景。中英文流程涵盖相机解算、结构复核、材质、灯光和同步出片。
- Run `python demo.py` to locate the 4K corridor film and the dice comparison. Add `--out` with a new folder to copy both for offline viewing.
- 运行 `python demo.py` 查看走廊 4K 成片和骰子近景的文件位置。用 `--out` 指定新目录即可复制两份示例，供离线查看。

### Corridor film · 走廊成片

- Watch the [4K comparison](examples/corridor/Corridor-4K.mp4) directly. The release check decodes the entire movie.
- [4K 走廊实拍与 UE5 对比](examples/corridor/Corridor-4K.mp4)可直接播放。外发检查逐帧解码成片。

### Workflow · 使用流程

- Choose the deliverable first. Optional surface probes and independent anchor clicks help diagnose structural gaps. Texture import now follows the material slot, including when two slots share an image.
- 按交付目标选择入口，按需检查连续表面和独立标记。贴图按材质槽处理，支持同一张图兼作颜色和数据。

### Geometry and reproducibility · 结构与复现

- Separate source inventory, jointly fitted openings, projected held-out corners, missing groups, topology and physical readback. A [real CC0 example](examples/corridor/README.md) replays the measurements offline.
- 独立清单、门洞联合拟合、实际开口的留出角点、整组缺失、连接和重开复测。[实拍练习](examples/corridor/README.zh-CN.md)支持离线复现。
- Added [printed surface sampling](docs/prints.md), source identity checks, adaptive display tiles, repeated endpoint support and local package verification.
- 新增[静态图文取样](docs/prints.zh-CN.md)、原片校验、长镜头图集自适应、重复尾帧处理及外发包检查。

### Local textures · 局部实拍纹理

- Prefer clear original artwork on displays, posters, signs and packaging. Preserve people and animals in these textures and leave them out of 3D modelling.
- 电视、海报、标识与包装图案优先使用清晰原片。保留材质中人或动物的影像，不对人或动物做三维建模。
- [Timed displays](docs/screens.md) use the source timestamp map, measured corners and a dedicated emissive material. The UE importer verifies the saved sequence before rendering.
- [动态屏幕](docs/screens.zh-CN.md)依据原片时间戳和实测四角生成独立自发光材质。UE 导入器在出片前回读并核对序列。

- Correct the reconstruction instructions. Local texture sampling is allowed by default, including screen content for emissive materials. Full-frame projection onto the scene remains prohibited.
- 修正中英文重建指引。默认可提取实拍局部纹理，包括屏幕自发光贴图。严禁整帧实拍投影回场景。

### Camera tracking and alignment · 相机跟踪与对齐

- Measure [sloping edges](docs/alignment.md#segments) at two fixed columns and flag reversed slopes.
- [斜边检查](docs/alignment.zh-CN.md#segments)可测量两端高度与倾角误差，标出方向反转。
- Merge nearby COLMAP observations from one frame before triangulation. Omit ambiguous duplicates and record both counts. Manual marks remain strict.
- Add [optical flow between registered views](docs/workflow.md#flow) and [circular silhouette checks](docs/alignment.md#arc). Keep repeated exposures fixed, require compatible timing, flag weak angular coverage and verify the native output before changing thin geometry.
- 测量前合并同一帧邻近的重复特征，剔除有歧义的组，分别统计数量。人工标点仍要求一帧一个观测。
- 增加[相邻机位光流校正](docs/workflow.zh-CN.md#flow)和[弧墙轮廓检查](docs/alignment.zh-CN.md#arc)。对齐时间映射、锁定重复帧的姿态，提示视角不足。调整细条结构前先看原尺寸画面。

### Scene structure · 场景结构

- [Metric structure](docs/structure.md) adds floor calibration, reserved-view triangulation, plane proposals and explicit intersections. Reconstruct editable walls, openings and branched pipework from declared observations. Check width at multiple heights, sight lines, contact, obstructions and camera crossings.
- The [analytic structure check](docs/structure.md) has six views, changing focal lengths and a bilingual local inspector. Optional local frame overlays stay in the browser. The public package omits the apartment footage, derivative media and player. Use `demo.py --geometry-only` for the existing TV marks.
- [结构流程](docs/structure.zh-CN.md)增加地面定标、多视角三角化、候选平面和交点，按标注搭建可编辑墙体、开口和分支管线。提前核对净宽、遮挡、接触、开口占用与相机穿越。
- [六机位结构检查](docs/structure.zh-CN.md)包含变化焦距、中英文复核页和本机参考帧叠加。公开包排除公寓录像、衍生媒体和对应播放器，可用 `demo.py --geometry-only` 复现电视角点校准。

## Earlier internal test builds · 早期内部测试记录

### 0.9.0

- [Structure in motion](docs/alignment.md) adds a vertical edge fit with variable observation heights, a near and far landmark check and signed event timing. The guides cover occlusion, changing silhouettes and evidence from clean frames.
- [Lighting](docs/mrq.md) accepts one white balance value per frame and an explicit lens flare intensity. UE checks the saved keys and flare setting on reload. Wide screens give the title room when comparing a previous portrait take.
- [运动中的结构检查](docs/alignment.zh-CN.md)支持在不同高度标记同一条竖直边，拟合平面位置，核对近远景偏差和出画帧差。补充转角遮挡、管线连接和成片复测方法。
- [灯光流程](docs/mrq.zh-CN.md)支持逐帧白平衡和可调镜头光斑强度，重开 UE 工程后检查保存的曲线和参数。竖屏版本对照页为标题预留换行空间。

### 0.8.0

- Added [opaque surface maps](docs/mesh-workflow.md#surface-detail) for normal and roughness data. Tube caps now have disk UVs and the lengthwise seam uses separate coordinates.
- The [portrait workflow](docs/workflow.md#portrait-comparisons) preserves both complete frames in a desktop UHD comparison. The player puts controls beside tall clips on wide displays. VP8 sources with conflicting decoder and stream matrices can use an explicit, logged override after verification.
- [表面细节](docs/mesh-workflow.zh-CN.md#表面细节)支持不透明材质的法线和粗糙度贴图，修复管线端盖和接缝的 UV。[竖屏对比](docs/workflow.zh-CN.md#竖屏对比)支持画面完整的横屏 UHD 并排展示。核对过色彩标记的 VP8 素材可显式选择使用流标记，结果写入清单。

### 0.7.0

- [Moving subjects](docs/moving-shots.md) can carry a translation track from Blender into a UE Level Sequence. The importer checks reloads and preview positions and handles a single FBX mesh.
- Added timed, aspect-preserving reference exports, a verified CFR grid for timestamp quantization, background masks, camera seed selection and optional travel and rotation checks. Full-frame near-black intervals appear in block scans.
- Added texture alpha cutouts, directional source angle and atmospheric haze. Wipe labels now use their own widths at the moving edge.
- [运动镜头](docs/moving-shots.zh-CN.md)支持按时间输出参考片、校验固定帧率、屏蔽运动前景、指定初始化帧及检查相机跳变。可把整组平移传给 UE 并回读关键帧，增加单网格导入、镂空贴图、日光角度、远景雾和整帧近黑检查。

### 0.6.0

- Added [English and Chinese](docs/languages.md) to the skill, comparison pages and lighting reports. Video players accept localized titles, notes and chapters. The switch works offline.
- The [apartment](examples/apartment/README.md) pairs a real walkthrough with an existing UE5 render. The point fit tracks a TV corner. The optional camera solve uses one lens segment. See [media terms](examples/apartment/README.md#media-use) before sharing.
- 中英文共用一个技能。视频、近景、光照校准和版本对照页均可离线切换语言。[公寓走拍](examples/apartment/README.zh-CN.md)提供全片、逐帧对比、角点校准和分段解算。

### 0.5.0

- Added a [single-photo example](examples/dice/README.md), an editable Blender reconstruction and a standalone [high-resolution comparison](examples/dice/review.html). Running the quick demo uses prepared marks and bundled images. The Blender option rebuilds and renders.
- Added [close-up checks](docs/close-up.md) for dimensions, repeated geometry, support chains and aligned crops. Reports use new output files. The geometry tools run in background Blender and the still viewer uses Pillow.
- Added [material diagnostics](docs/micro-materials.md) and [scene review](docs/first-pass.md) with independent reviewers when available and an explicit self-check path. English and Chinese entry points are in the readme.
- Kept the [camera workflow](docs/workflow.md) and [Lumen and Movie Render Queue](docs/mrq.md) available alongside the close-up route.

The [reference photo](examples/dice/README.md#source-and-reuse) is CC0 1.0. The project code and documentation use the [MIT licence](LICENSE).
