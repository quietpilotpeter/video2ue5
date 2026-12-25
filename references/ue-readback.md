# UE 画质与材质回读

[English guide](../docs/field-guide.md#rendering) · [中文工作流程](../docs/workflow.zh-CN.md)

已有同一作业的有效日志就直接查。只核实材质时跳到 [重开关卡](#重开关卡后核实局部纹理)。`ue_readback.py` 适用于编辑器内经典 MRQ。Movie Render Graph、独立子进程或无 Slate 时查实际渲染进程的管线或日志。

## 在出帧期间观察

核实目标地图与序列。在启动执行器前为当前作业使用唯一名称和缓存外的新 JSONL 路径。

```python
import sys
sys.path.insert(0, str(scripts_dir))
from ue_readback import RenderProbe, audit

name = str(job.get_editor_property("job_name"))
probe = RenderProbe(name, log_path).start()
```

异步期间保持 `probe` 存活，结束、失败、取消、启动异常均调用 `probe.stop()`。需要额外 CVar 时导入 `CVARS` 并传 `cvars=CVARS + extra_names`，其中新增名称用元组。

```python
# 在作业结束回调中，expected 来自本轮选定的技术目标和已验证的试片
state = probe.stop()
if state["error"] or not state["records"]:
    raise RuntimeError(f"无有效运行记录或回读异常，需核对渲染日志 {state}")
report = audit(log_path, name, expected)
```

- `expected` 从验收目标或试片选择相关字段，例如 `mrq.spatial_sample_count`、`mrq.temporal_sample_count`、`mrq.anti_aliasing_method`、`r.ScreenPercentage`。保留类型，CVar 为字符串。用 `shot=` 筛镜头，查 `shots`、`mismatches`、`changed`、`unknown`。
- 记录跳过预热，进度索引不代表磁盘出帧数量。另核对实际文件。单个 CVar 不能证明最终抗锯齿、光追路径或内部分辨率。遇到差异再检查镜头覆盖、动态分辨率、升采样和引擎日志。

## 重开关卡后核实局部纹理

从本次改动清单定位对象、组件和槽位，预期用完整 UE 对象路径。只枚举已绑定对象会漏掉缺失项。

```python
from ue_readback import check_slots

# targets 中每项为 (重开后的组件, 槽号, 预期材质实例对象路径, {全局参数名: 预期纹理对象路径})
rows = check_slots(targets)
problems = [row for row in rows if not row["matches"]]
```

核对预期行数、缺失项和错槽。该函数检查常量材质实例的全局纹理参数，动态或分层材质另查实际图表。绑定正确但画面异常时查开关、强度、UV 和色彩空间。

遇到[玻璃专项检查](appearance.md#玻璃专项检查)时，按组件、槽和实际父材质逐项回读，分开看玻璃板、包边、立柱和扶手。查投影标记、混合方式、粗糙度、透射与自发光参数。若依赖灯光函数，再核对光源绑定、数据纹理和光向是否仍匹配。用重开后的原机位出帧或对应作业记录确认，难辨时做[局部开关对照](acceptance.md#局部开关对照)。
