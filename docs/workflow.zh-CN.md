# 从实拍到验收

[English](workflow.md) · [语言设置](languages.zh-CN.md) · [公寓示例](../examples/apartment/README.zh-CN.md)

相机注册后优先核对[白模结构](structure.zh-CN.md)，先留出验收机位，再调墙、开口和管线。

## 建立时间轴

在仓库根目录激活[使用环境](../README.zh-CN.md#第一次使用)。选有静止纹理和横向移动的片段，预留几帧验收。每次使用新输出目录。

```sh
python scripts/footage.py map clip.mov --fps 30 --out runs/timing
python scripts/normalize.py clip.mov --fps 30 --out runs/plate
```

第一条按显示时间戳匹配最近帧。检查 `manifest.json` 的起止时间、像素宽高比、旋转、尺寸与最大时间误差。第二条可选，用带 BT.709 标记的 8 位 SDR、方形像素、偶数尺寸视频生成静音工作片并记录映射。HDR、Log 和镜头畸变先单独处理。旋转过的视频要用正向工作片重新建索引并解算。保留原始音轨和时间戳。可传 `--fps 30000/1001`。

## 相机解算

先安装 `requirements-solve.txt`。选定焦距稳定的一段，编号从 0 开始，含终点。变焦时可用 `--start 30 --end 90 --step 3` 分段，`--focal-px` 按输入画幅宽度指定初值。有可靠标定时再锁焦距。

```sh
python scripts/solve_camera.py runs/timing --out runs/solve --step 6 --width 1440
python scripts/sparse_scene.py runs/solve --part 0 --points 500 --out runs/markers.json
```

先看 `report.json` 再选分段。`keyposes.json` 的记录为中心、旋转和焦距。未注册处为空。旋转列向量分别指右、下、前，焦距折算到 960 像素宽。`points.ply` 是同组稀疏点云。各分段原点与比例不同，按[相机说明](../references/camera.md)用共同证据对齐，不能按原帧号直接拼接。

```powershell
python scripts/build_scene.py runs/markers.json --out runs/inspection --validate-only
python scripts/build_scene.py runs/markers.json --out runs/inspection --editor "$env:UE_EDITOR"
```

定位点预览只使用成功注册的姿态，按 6 fps 紧凑播放。用 `source_indices` 找到对应原片时间。

<a id="flow"></a>
## 补齐连续镜头的中间机位

新时间索引记录原片哈希。旧数据重新生成 map、normalize 和 solve 后再混用。尾帧重复同一次曝光时保留最后的输出机位，补帧复用同一姿态。

先对同一段原片按相同帧率运行上面的 map 和 normalize。保留两份时间目录。在没有切镜的短镜头中，让解算包含首尾帧和每个选定机位。整段必须属于一个相机分段。

```sh
python scripts/densify.py runs/solve runs/plate/source.mp4 runs/timing --part 0 --out runs/dense
```

检查映射相同后，工具保留已解算关键帧。同一张输入图像对应的所有输出使用同一姿态。默认只处理间隔不超过八帧的机位，在相邻机位共有的点上双向跟踪，剔除往返不一致的点。两端位置和焦距按源帧索引插值，旋转做球面插值并用光流残差校正。flow.json 记录每帧支持点数、角度和光流残差。motion.json 使用原分段坐标，定标、旋转和平移时与模型应用相同变换。中间位置是估计值。弱视差、移动遮挡、明显变焦或快速平移时先增加注册机位。检查留出视角和全片的近景遮挡。

实拍特征轨迹可能在同一帧有多个观测。survey_structure.py 在解算图片像素坐标内合并包围盒对角线不超过 2 像素的同帧组，其余组整帧跳过。检查 observations.merged_views 和 ambiguous_views。不要在人工标注中重复计算同一帧。

## 建模和核验

选同一个静止角点，从多个有平移的机位标注。把 `[[帧号,u,v], ...]` 存为 `runs/marks.json`，按实际标注图尺寸运行下列命令。裁切或缩放后同步变换坐标。另留机位复核。

```sh
python scripts/fit_point.py runs/solve/part_0/keyposes.json runs/marks.json --size 1920 1080
```

用真实长度给场景定尺。按[几何检查](../references/first-pass.md#可选的几何快检)核实遮挡、支撑和数量。可选[基础体](editors.zh-CN.md)或[完整网格与动态焦距](mesh-workflow.zh-CN.md)。按[光照流程](../references/light-balance.md)固定相机、渲染设置和几何，在独立机位复测，完成后按[成片检查](final-review.zh-CN.md)看实际编码。

## 对比

准备尺寸、起点、帧率、帧数一致的两路干净片。在支持 H.264 的浏览器本地打开生成的 HTML，保留相对路径。如果本地起服务器，要支持分段请求。

```sh
python scripts/scan_luma.py runs/plate/source.mp4 render.mp4 --fps 30 --threshold 20 --min-seconds 0.5 --tile-threshold 35 --out runs/luma.json
python scripts/wipe.py runs/plate/source.mp4 render.mp4 --fps 30 --out runs/wipe.mp4
python scripts/make_slider.py runs/plate/source.mp4 render.mp4 --fps 30 --lang zh-CN --movie runs/wipe.mp4 --out runs/review.html
```

复核回归可给扫描和交互页传 `--previous earlier.mp4`。检查第一帧、最后一帧、快速转身和留出机位。双语标签见[语言设置](languages.zh-CN.md)，影音同步见[对比片说明](../references/comparison.md)。

## 本地数据

工具在本地读写。安装包、编辑器和 Agent 服务可能访问网络。索引和报告可能包含绝对路径或实拍预览，默认留在本地。清理帧序列需事先登记、审核清单并显式确认，详见[缓存流程](../references/cleanup.md)。

## 竖屏对比

竖屏相机同样使用水平传感器适配。导入和 MRQ 出片时保持原比例，9∶16 的竖屏 UHD 使用 `--size 2160x3840`。从 1080 × 1920 放大的参考画面仍受原始分辨率限制。

```powershell
python scripts/normalize.py walk.webm --fps 25 --width 2160 --start 68 --stop 85 --out runs/upright
python scripts/wipe.py runs/upright/source.mp4 render.mp4 --fps 25 --portrait-pair --left 实拍 --font font.ttf --out runs/desk.mp4
```

按实际素材修改时间、帧率和字体路径。并排模式将两张完整竖幅放进 3840 × 2160 画布，标签放在两侧。需要足够窄的竖幅和较短的标签。去掉 `--portrait-pair` 就会保留原尺寸并使用移动分界线。用 `make_slider.py` 生成交互页面时，把两个净片放在页面旁边。

若 VP8 的解码帧矩阵为 5，但流的色域、传递函数和矩阵均明确标为 BT.709，先核对已知色彩参照。脚本默认拒绝冲突。决定采纳流标记后，给 `normalize.py` 添加 `--vp8-container-matrix`。清单会保留原始值和转换选择，其他冲突及中途变化仍会报错。仅凭标签无法确认拍摄时的真实色彩。
