# 光源反推和同帧测量

[English guide](../docs/field-guide.md#lighting) · [中文工作流程](../docs/workflow.zh-CN.md)

普通微调先看 [光影对照](appearance.md#先定光照再调曝光)。这里只解决灯在哪、哪里偏亮。要试调多项参数时再用 [联合校准](light-balance.md)。

## 选数据

桌面端使用 NumPy、SciPy、OpenCV。相对路径以清单目录为基准。输出用新文件。以下为字段示例，只定位时保留姿态、`source` 和实拍即可。只测量时保留同机位 `fit` 帧的 `real`、`ue` 和可选 `mask`，无需额外试渲。

```json
{
  "coordinates":"z_up", "motion":"motion.json", "reference_width":960,
  "source":{"mode":"sun","min_views":3},
  "grid":[16,9], "controls":{"key":0.5,"sky":0.5}, "max_stops":0.2,
  "level":"/Game/Scene/L_Street", "rig":"lights.json",
  "frames":[
    {"id":3,"split":"source","real":"real/3.png"},
    {"id":5,"split":"fit","real":"real/5.png","ue":"base/5.png","probes":{"key":"key/5.png","sky":"sky/5.png"}},
    {"id":21,"split":"fit","real":"real/21.png","ue":"base/21.png","probes":{"key":"key/21.png","sky":"sky/21.png"}},
    {"id":51,"split":"test","real":"real/51.png","ue":"base/51.png","corrected":"rerender/51.png"}
  ]
}
```

- `id` 为零基输出帧号。`motion.json` 用 [相机约定](camera.md#读结果)，先对齐到 Z 向上，灯位与影长用米制。缺姿态填 `null`。主点默认居中，偏心裁切按帧提供 `principal:[u,v]` 并同步修正焦距。
- 测量用同尺寸、同防抖裁切、同显示变换的 8/16 位 RGB 原帧，避开标签和额外调色。`mask` 白色保留，固定用于各版，按需排除行人、车和错位区域。`source_mask` 单独限制找光源的范围。
- 做拟合时预先分出 `fit` 与 `test`。留出帧不参与定位或求解。机位不足时注明局限。

## 光源反推

```powershell
python -B "$scripts/light_sources.py" job.json sources.json
```

| mode | 输入和含义 |
| --- | --- |
| sun | 自动寻找局部显著的高亮区域，用相机射线做多帧方向聚类，每帧仅投一票。强反光、透过树冠的太阳和亮墙可能竞争。检查观察帧、第二候选和角度分散。可用单帧字段 `source_uv:[u,v]` 替代该帧检测。方位从世界 +X 向 +Y，仰角从水平向上。仅当 UE 坐标是 (X,−Y,Z) 时使用 `ue_if_flip_y`，灯照向物体，方向与看向太阳相反。 |
| shadow | 太阳不可见时，默认给至少三帧加 `"casts":[{"base":[410,380],"tip":[230,460],"height_m":1.6,"z":0}]`。标注竖直物体脚点和垂直正上方点对应的落影末端。把两条射线投到同一水平面，用高度与影长解仰角。可另给每条 cast 加 `"profile":[[250,451],[210,469]]`，沿影长从暗到亮穿过末端，输出 10% 到 90% 过渡的角宽，供软硬比较。运动模糊、地面坡度和纹理会干扰，不能直接当太阳直径。 |
| ceiling | 设 `"source":{"mode":"ceiling","ceiling_z":2.84,"radius_m":0.30}`。将上方亮区投到已知水平灯面，聚合不同视角下稳定的位置。不同标高分开跑。可限制 `xy_bounds:[xmin,ymin,xmax,ymax]` 和 `range_m`。输出中心及表观亮区尺寸，检查镜中虚像、窗和高光。可能一个灯有多个候选。 |

默认至少 3 个视角。两帧时可显式设 `min_views: 2` 并注明证据有限。必要时调 `min_luma`、`contrast`、`top` 和 `tolerance_deg`。检查遮挡、反射和第二候选，歧义、弱视差或证据不足时不自动写入。亮区中心和亮度不能唯一确定真实光源位置与流明。

可用 `--checks centers.json` 在独立视角核对中心。格式如 `[{"id":51,"index":0,"uv":[447,103]}]`，`index` 对应本次候选序号。

## 只查误差

```powershell
python -B "$scripts/light_calibrate.py" measure job.json measure.json
```

看各帧分区误差和 `tone_check`。只有局部异常时先查几何、遮挡或材质。全图同向才考虑曝光。显示亮度不能直接换算成现场照度。

## UE 内临时调灯

仅在独立编辑器会话的目标关卡内执行。排除会被序列、蓝图或自动天空覆盖的灯。`level` 为关卡包路径，无对象后缀。按现场标签分组，原强度沿用 UE 单位。

```python
import sys, json
sys.path.insert(0, str(scripts_dir))  # 本技能 scripts 目录
from ue_light_patch import capture
groups = {"Sun":"key", "SkyLight":"sky"}
rig = capture(ue, level, groups.get)
with open(rig_path, "x", encoding="utf-8") as fp:
    json.dump(rig, fp, ensure_ascii=False)
```

新任务按 [联合校准](light-balance.md) 生成队列并恢复临时值。仅复现旧的单目标亮度实验时使用 `light_calibrate.py fit/verify`、`ue_light_patch.render_steps` 与 `light_report.py`，语法见各工具 `--help`。不要仅凭平均亮度降低决定采用。
