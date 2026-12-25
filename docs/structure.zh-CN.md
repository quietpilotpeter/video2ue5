# 从多视角观测到可编辑白模

[English](structure.md) · [六机位复核页](../examples/passage/sample/blockout/review.html) · [输入示例](../examples/passage/sample/structure.json) · [相机解算](workflow.zh-CN.md)

## 先固定测量条件

先问自己，转过墙角时哪条边会遮住哪个物件，左右墙脚线会在画面多高处消失，哪根管线应当从另一端重新出现。把预期写在建模之前。对同一段视频采用固定画幅、去畸变针孔图像和从零开始的输出帧号。中心主点，方形像素。移动物体先遮罩。镜头切换或坐标系不同时拆开处理。

每个重要转角选近、中、远三层参照。至少留下接近、掠过和背离时的若干机位，不拿这些帧调白模。每条关键边尽量另选三个以上有水平视差的机位拟合。工具按 `holdout` 帧号整帧排除观测。相机解算可能已经用过留出帧，因此报告只声称几何观测留出。根据分辨率、标记误差和运动模糊选 `tolerance_px`。变更阈值或机位集合后另记一次。

## 运行六机位示例

```powershell
python examples/passage/run.py --lang zh-CN --out runs/passage
python scripts/build_scene.py runs/passage/blockout/scene.json --out runs/check --validate-only
```

打开 `runs/passage/blockout/review.html`，切换 F0 和 F5，观察隔墙怎样挡住并露出后面的面板。切到俯视图检查相机方向、门洞与管线。示例从解析投影生成已知尺寸的观测和相机，包含三个平面、一个真实开口、三通管、不同焦距和两个留出机位。没有加载影片或编辑器。近零残差只检验坐标、拟合和结构逻辑。要演示漏判风险，可复制 `structure.json`，删除 `Feed` 的一条边、保留接头预期数量，再用下方命令重建。报告会记录断开的节点。

## 先固定参照，再搭场景

在看候选模型之前，按原片另存 [evidence.json](../examples/passage/sample/evidence.json)。列出墙、实体、洞口和管线的预期名称。无此类对象时明确填空列表或空字典。用 `source` 记录素材与时段，`holdout` 和 `tolerance_px` 记录独立机位和像素容差。不要从待验模型反向生成清单。省略清单时仍输出诊断白模，状态为 `review` 或 `fail`。

- `openings` 按名称指定所属 `wall`。`face` 为 -1、0 或 1，代表沿墙从 A 到 B 的左法线负侧、中面或正侧。`views` 中每行按帧号、A 侧下角、B 侧下角、B 侧上角、A 侧上角给四个像素坐标对。至少两个留出机位才能确认。用生成的洞口投影复核四角。`size_m` 和 `tolerance_m` 可增加独立的宽高限制。参照线只用于诊断，不能证明真实开口吻合。
- `routes` 按组给出预期节点对。`positions` 检查节点坐标，`diameters` 检查管径。`bounds` 复测箱体或整墙的中心、三轴尺寸与绕 Z 朝向。整墙外轮廓按开洞后保留的各个实体墙段计算。缺少独立证据的部位仍需目视复查。
- 可用 `"anchor_marks": {"Floor": [[2, 493.74, 402.28]]}` 在六机位示例中复核已知三维点。按锚点名称给出留出帧的 `[帧号,x,y]`，也适用于直接填写的 `xyz`。标记只参与复核，计入机位覆盖，使用参照与模型两者中更严的容差。锚点通过后仍需核对实际网格。
- `visibility` 可在实体表面前方固定一个 `xyz` 坐标，用 `views` 写明不同留出帧看到或被遮挡的情况。候选模型即使移动锚点，也要通过同一组视线验证。参见示例的 `PanelFace`。拟合时会排除与留出帧相同的重复机位，门洞标注请选不同相机位置。
- 已有墙段可用 `jambs` 和 `max_offset_m` 代替 `along` 与 `z`，指定 A 侧下角和 B 侧上角两个三维锚点及可接受离墙距离。有三帧以上完整矩形观测时，可按[实拍示例](../examples/corridor/README.zh-CN.md)的 `fitted_walls` 联合拟合门洞。墙厚和向两侧、下方、上方扩展的边距由用户或 Agent 标明依据。训练帧与留出帧禁止重叠。
- 对直接提供的 `xyz` 用 `note` 说明测量或推断依据。未标来源的点会进入 `untraced` 并要求复核。`fits` 与 `fitted_walls` 记录来源和拟合误差。复测时加 `--baseline runs/white/report.json`，防止参照、机位、画幅或容差跟着模型变化。若已按留出帧调过模型，另选新留出帧。
- Blender 重开后生成 `geometry.json`，核对可见网格、沿预期轴的实际范围和每个洞口的 25 条穿透射线。抽样可能漏过细小遮挡。UE 重开后核对基础体变换和材质。精模仍须在实际成片复测。

## 使用自己的机位

1. 按实拍流程得到一个已注册的 `part_N`。在 [basis.json](../examples/passage/sample/basis.json) 的副本中换成自己的三组地面角点。`origin` 为原点，`x` 定义正 X，`x_metres` 是这两点的实测米数。`floor` 位于同一平面的正 Y 半边。三点不要接近共线。标注行均为 `[帧号,x,y]`，使用 `size` 所示像素坐标。`ref_width` 对应记录焦距时的图像宽度，本工具解算为 960。不能确定尺度时保留相对单位的稀疏预览，不猜米制尺寸。
2. 从相机解算的单个分段提取约束。只用非留出视角重新三角化轨迹，默认至少三个观测，最大误差 2.5 像素，最小视差检查 1.5°。RANSAC 默认平面距离 0.025 m、至少 24 个不同三维点，用 `--tolerance`、`--minimum` 按场景修改。报告会列出低视差、点在相机背后和重投影不一致的数量。
3. 查看 `survey.json` 的法线、支撑点数、残差、范围和位置。平面方程为 `normal · xyz + d_m = 0`。标签按与水平或垂直方向相差 8° 分类。共面的不相连区域可能合并，点云边界不能证明墙边或开口。逐个确认前后面与遮挡关系。换一份测量结果时重新核对平面编号。
4. 参照示例填 `layout.json`。复用测量结果时传 `--survey`，核对相机内容、画幅、留出帧和焦距基准。已经调平定标的相机也可直接使用第二条命令，省去 `--survey` 和所有平面编号。相机列表每帧是 `[相机中心XYZ,相机到世界3×3旋转矩阵,像素焦距]`，旋转列依次为右、下、前。缺失帧保留 `null`。

```powershell
python scripts/survey_structure.py runs/solve basis.json --part 0 --out runs/level
python scripts/structure.py runs/level/motion.json layout.json --survey runs/level/survey.json --evidence evidence.json --lang zh-CN --out runs/white
python scripts/build_scene.py runs/white/scene.json --out runs/inspect --blender "$env:BLENDER" --editor "$env:UE_EDITOR"
```

第三条按需执行，可单独指定一个编辑器。白模单位为米，Z 向上。`scene.json` 仅保留已解算机位，`source_indices` 对应原输出帧号。`fps` 是检查序列播放速率，默认 6。该序列会跳过空帧。正式出片使用[完整镜头流程](mesh-workflow.zh-CN.md)，按时间映射补齐镜头并复核。

## 结构输入与误差定位

| 输入 | 用法与限制 |
| --- | --- |
| `anchors` | 每个短英文名选一种类型。`point` 是同一实体点的多帧标记，可用 `z` 固定高度。`vertical` 在同一实体竖边任意高度打点，只拟合 XY，参考高度 `z` 默认 0。`planes` 取三个平面或两个平面加 `z`，用 `marks` 提供独立验证点。`xyz` 是给定坐标，用 `note` 写明实测或推断。不要拿圆柱随视角移动的轮廓拟合直边。 |
| `walls` | `a,b` 是墙中心线端点的锚名，`z` 是绝对下上界，`thickness` 为总厚度。拍到的通常是墙表面，先补半墙厚的偏移。`openings` 依次给出从 a 沿墙到两端的米数 `along` 和高度区间 `z`，不能重叠。工具拆分墙段和过梁，用有向盒检查其他实体是否堵住洞口。管线采用半径扩张的保守检测，边角需人工复查。 |
| `boxes, contacts` | 箱体用锚名、可选世界偏移 `offset`、尺寸 `size` 和绕 Z 的角度 `yaw`。在 `contacts` 填两个输出盒体名和允许区间 `gap_m`。正数分离，负数穿插。按分离轴测量，斜向间隙并非欧氏最短距离。 |
| `routes` | 每组使用直径 `diameter`、预期节点度数 `degree` 和实际节点对 `edges`。末端、转弯、三通通常分别为 1、2、3。重复边、自连、缺支路及孤立子网会被识别。交叉但不相连的管道使用不同节点。每条边导出为可编辑直圆柱。弯管半径、套管、支架和保温层另建。 |
| `spans` | 左右边各给一对有限线段端点。在 `marks` 填 `[帧号,行高,左x,右x]`，每个转角尽量测两个高度。出画边界截到 0 或画宽。分别检查左右位置和净宽，避免两边一起偏移。线段不与该行相交时会报错。 |
| `visibility` | 用 `target` 和 `views` 指定锚点在各帧预期为 `clear`、`outside`、`blocked` 或最近遮挡物的输出名。射线检查盒体和圆柱。目标放在可见表面，别放在物体内部。白模视线只说明指定点，完整轮廓出画请用[成片复测](alignment.zh-CN.md)。相机中心只查注册机位和连续帧之间的直线。 |

报告中 `pass` 表示给定约束都满足，`review` 表示缺少留出证据或存在弱约束，`fail` 表示有超限或结构冲突。后两种情况保留诊断白模并返回非零状态。复核页可临时选择本地 `f00000012.jpg` 等同画幅参考图，按帧号叠加，刷新即清除。线框包含背面。打开 `report.json` 查看失败帧、挡住视线的物件和宽度偏差。优先修大轮廓、开口与近远景关系，再查管线、投影和反射。

## 可选的连续表面检查

怀疑拼缝露底时，重开实际模型检查。将连续截面两端的世界坐标按同一方向写入 `strip.json`，转弯处多给几对。只列应连续的网格，避开设计开口。示例名称、坐标、间距与容差按场景替换，单位为米。

```json
{"objects":["Deck","Landing"], "sections":[[[-1,0,0],[1,0,0]],[[-1,2,0.1],[1,2,0.1]]], "spacing_m":0.02, "tolerance_m":0.005}
```

```sh
blender -b --factory-startup --disable-autoexec shot.blend --python-exit-code 1 --python scripts/blockout_readback.py -- strip.json --coverage --out coverage.json
```

脚本沿局部法线探测容差内的实际三角面。`missed` 统计落空的采样点，按 `examples_m` 回查原机位和相邻帧。小于间距的缝可能漏检，结果只覆盖指定范围。

## 保留首轮证据

首次完整输出单独保留。按[首轮评测记录](../examples/passage/benchmark.json)记录素材、时间窗、工具版本、首轮用时、人工介入次数、缺失机位、超限项和盲评意见。未知值保留 null。每轮使用独立目录和同一套标记。比较不同 Agent 时提供相同的原片和任务约束，不提供既有工程或评审结论。复测前若根据留出帧调整过模型，再选一组未参与调整的帧。对样本有限的项目分别报告已有证据和未验证关系。
