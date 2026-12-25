# 本轮渲染缓存

[English guide](../docs/field-guide.md#cleanup) · [中文工作流程](../docs/workflow.zh-CN.md)

仅清理本轮新建、已登记且可重渲的临时编号帧。保留原片、取样、模型、贴图、相机、工程、参数、日志、各版成片、首中尾原帧和全部交付引用。用户要保留、没有合格成片、仍需验证或返工、保留可变帧率时推迟清理。

## 先登记再渲染

`$scene` 和 `$scratch` 是持久工作目录与本次临时父目录。先核对各盘余量，避开联接、符号链接、项目 Content 与原素材。使用本任务新建的登记文件，不接管历史目录或执行外来计划。

```powershell
$tool = Join-Path $scripts 'cleanup_frames.py'
$run = [guid]::NewGuid().ToString('N')
$job = Join-Path $scene "render-log-$run"
$main = Join-Path $scratch "main-$run"
$tail = Join-Path $scene "flight-$run"
python -B $tool reserve $job $main --series cine 0 754 --sample cine
if ($LASTEXITCODE) { throw '主镜头登记失败' }
python -B $tool reserve $job $tail --series lit 0 120 --series wire 0 120
if ($LASTEXITCODE) { throw '演示帧登记失败' }
```

每个新缓存目录先 `reserve` 再输出。`--series` 给前缀、首帧号、帧数。按实际文件指定 `--digits`（默认 5）和 `--ext`（png、exr、jpg）。每个主镜头用 `--sample` 留首中尾。参数、取样、引用帧和作业记录放在缓存之外。

## 审阅清单后再清理

完成 [画面与音轨验收](comparison.md#验收)，确认渲染、导入、编码及其他读写已结束。将依赖帧转存并更新引用，或加入 `--keep`。脚本无法判断外部引用和画面质量。

`plan` 需 [出片环境](comparison.md#建立同一时间轴)。每部交付列为 `--movie 路径 宽 高 fps 帧数 audio|silent`，按实际替换示例。`--keep` 保护原片、工程源、贴图、相关 UE 资产及其他交付，选具体文件或子树，避开含缓存或任务记录的父目录。

```powershell
# $source、$model、$textures、$ueAssets、$real、$ue、$compare 为本次实际文件或源目录
python -B $tool plan $job --keep $source $model $textures $ueAssets `
    --movie $real 3840 2160 30 754 audio `
    --movie $ue 3840 2160 30 754 silent `
    --movie $compare 3840 2160 30 994 audio
if ($LASTEXITCODE) { throw '源文件或成片验收未通过，保留帧序列' }
Get-Content -LiteralPath "$job/plan.json" -Raw | ConvertFrom-Json | Select-Object -ExpandProperty summary
```

`plan` 全量解码、校验音画规格，记录文件身份、保护哈希及按硬链接去重的字节数。核对目录、交付数量和保留清单。默认在清单处停止。仅在用户要求清理、已检查路径和保留项后才执行下一步。

```powershell
python -B $tool apply $job --confirm-delete
if ($LASTEXITCODE) { throw '缓存清理或回读未完成，检查本次记录' }
Get-Content -LiteralPath "$job/result.json" -Raw
```

- `apply` 复查标记、文件身份、大小、修改时间、硬链接和受保护文件哈希。只逐文件删除按登记规则重新推导出的条目，跳过有外部硬链接或受保护副本的整组文件。不递归删目录，不清空盘符、UE 共享缓存或以前的工作区。
- 验收失败、序列不全、文件变化或路径不明时先保留，解决问题后再处理。若已开始删除后中断，查看 `started.json` 和 `deleted.txt`，核对剩余文件，避免盲目重跑或扩大范围。完成后重复执行返回原回执。
- 核对 `result.json`，简述各盘释放量、留存样帧与重渲条件。实际空闲量会受同期写入影响。

## 处理旧场景

仅按用户明确指定的范围做一次性清理。按场景和版本核实已交付的成片、原始素材、编辑工程、重渲参数和历史引用。先全量解码成片并保存源文件及成片哈希。独立列出实际输出目录、已知前缀、帧号和文件身份，排除仍在使用的文件、保留样帧和链接引用，按卷与文件 ID 去重。遇到联接要在授权范围内核对真实位置。仅按核实过的清单逐个处理并回读保护文件，禁止按目录名、扩展名或修改日期批量清空。
