# 看图与实测联合校准

[English guide](../docs/field-guide.md#lighting) · [中文工作流程](../docs/workflow.zh-CN.md)

日常先看两三张同机位，能判断就按 [光影对照](appearance.md#先定光照再调曝光) 解决。只查明暗用 [同帧测量](lighting.md#只查误差)。下面用于多项偏差相互影响、观感与数值矛盾或用户要求实测优化时。

## 只测需要的项

先看拟合帧，找能跨视角辨认的墙、路面或布料。区分偏色、玻璃透射、逆光雾幕与物体遮挡。光向和明暗已经合适时保留原灯。原版始终参与比较。

沿用 [清单](lighting.md#选数据)。每个 `fit` 帧提供基线和启用项的同名 `probes`，每次只改一项。灯组以档计，+0.5 表示强度乘以 √2。只调相机可省去灯组并传空 rig。没有相机偏差就省去全部相机字段。

以下是可选的相机设置例子，按需选字段。默认整段一套参数，只有曝光或色偏随视角稳定变化才分段。

```json
{
  "max_stops": 0.15,
  "camera_controls": {"temp":650,"tint":0.075,"exposure":0.5,"contrast":-0.135,"sat":-0.18,"lift":0.009},
  "camera_bounds": {"lift":[0,0.0055]},
  "looks": [
    {"name":"迎光","span":[0,10]},
    {"name":"背光","span":[21,60],"bounds":{"exposure":[0,0],"contrast":[0,0],"lift":[0,0]}}
  ]
}
```

- `max_stops: 0` 冻结灯组。相机增量依次为 White Temp、White Tint、手动曝光补偿、全局对比度 W、饱和度 W、Offset W。先确认手动曝光、白平衡模式、体积和相机覆盖。无法确认时跳过相机探针。
- 每段 `span` 含端点，互不重叠且至少有一个拟合帧。留出过渡帧做平滑插值。`bounds` 只可收窄全局范围，`[0,0]` 保留原值。灯组始终整段一致。
- 在 `fit` 帧上可加 `"anchors":[{"label":"阴影里的路面","real":[0.41,0.76,0.79,0.95],"ue":[0.42,0.77,0.8,0.96],"weight":0.8}]`。矩形按左、上、右、下归一化。未给 `ue` 时沿用实拍位置。每个矩形至少覆盖两个有效格心。权重范围为大于 0 且不超过 3。参照面只影响求解权重。
- `test` 必填 `real`、`ue` 和 `corrected`，有历史版时全组加 `previous`。用 `cohort` 区分回归 `repeat`、新增 `fresh` 和最终预留 `holdout`。测量前不能用测试图定取样区域或剔除不利样本。

## 试渲与验证

独立 UE 会话先 [记录灯组](lighting.md#ue-内临时调灯)，保留 PP 快照。按 [缓存登记](cleanup.md#先登记再渲染) 设新输出路径。下例接入场景的异步 MRQ 驱动，每项结束恢复后再提交下一项。

```python
import ue_look
from ue_light_patch import TemporaryLights
original = ue_look.capture(ue, level)  # 唯一启用的无边界体积，或传明确的 label
look = ue_look.TemporaryLook(ue, original)
queue = ue_look.render_steps(job_path, rig)  # 第二轮传第三个参数 candidate_path
frame_id, kind, output, plan, offsets = queue[0]
lights = TemporaryLights(ue, plan) if plan["lights"] else None

def restore():
    try:
        look.restore()
    finally:
        if lights:
            lights.restore()

try:
    actual = lights.begin() if lights else {}
    camera = look.begin(offsets)
    # 记录 actual 与 camera 后提交单项 MRQ。在完成、失败和取消回调中调用 restore()
except Exception:
    restore()
    raise
```

无相机探针且没有 PP 体积时跳过 `look` 相关调用。临时参数保持到作业结束，成功、异常、取消都恢复，不保存改动。独立渲染进程需在实际出帧进程内应用和 [回读](ue-readback.md)。检查地图与序列未被重写。

```powershell
python -B "$scripts/light_balance.py" fit job.json candidate.json
# 用 candidate.json 驱动实测重渲，完成后再运行下一条
python -B "$scripts/light_balance.py" verify job.json comparison.json --plan candidate.json
```

按实际重渲结果判断。弱响应、重复项看 `ignored`，触及边界时复核非线性。不要以拟合预测或像素调色代替出帧。

## 需要盲评时

重渲后可用 `python -B "$scripts/light_review.py" job.json blind` 生成对照图。评审只看 `blind` 目录，不看分数或答案。左上实拍，其他画面随机排列。比较冷暖、绿洋红、暗部、反差与材质，忽略移动物体差异。按 `votes.json` 另写 `judged.json`，`best` 可并列，`reject` 只写明显变差的版本，`reason` 给出可见理由。完成后再解码。脚本不联网，不会自行看图。

```powershell
python -B "$scripts/light_review.py" job.json blind --decode comparison.json blind/judged.json review.json
```

需要对照页时用 `python -B "$scripts/light_compare.py" review.html --scene "场景名称" job.json comparison.json review.json`，没有盲评时最后一个参数填 `-`，多场景重复 `--scene`。

## 如何决定

逐机位核对，再看分组均值。亮度误差用分区显示 RGB 的加权 Y′ 绝对差，色度误差用分区 Lab 的 a*、b* 距离。反差误差取亮度 P90 减 P10 的跨度差绝对值。偏色使用实拍与原版共同的近中性格，缺少时退回全图并标记低可信度。a* 正向偏洋红，b* 正向偏黄。这些是显示域差异，不能推断物理照度。

检查 `flags` 和逐帧结果，按[联合验收](acceptance.md#如何处理分歧)检查目标与原本准确的区域。明显退步、盲评更偏好旧版或无明显改善都先保留原版，查清原因再决定。用看过的机位调过参数后，该组只算复测，另留未看过的机位做验证。只交静帧做到这里即可。

需要出片才用 `ue_look.camera_at(plan, frame)` 驱动相同曲线，检查连续镜头的色温、黑位和曝光跳变。禁止按测试分数逐帧换版本。
