# 从原片提取静态印刷品

[English](prints.md) · [实拍示例与来源](../examples/corridor/README.zh-CN.md) · [动态屏幕](screens.zh-CN.md)

电视、海报、标识和包装优先使用清晰原片局部。只在对应模型上绑定局部图文。严禁整帧投影。现场人物和动物及其影子、倒影要排除。画中人物和动物保留。运动节目走动态屏幕流程。

~~~sh
python scripts/print_textures.py private/walk.webm --recipe examples/corridor/prints.json --out runs/prints
~~~

示例复现公告栏、人物插画和异形纸条。查看 `prints.json` 的原帧、时间基准、四角、候选清晰度和实际贡献像素。替换素材时复制[配方](../examples/corridor/prints.json)，从新建的 `normalize.py` 或 `footage.py map` 时间清单抄入原片 `source_sha256`。使用有色彩标签的 8 位 BT.709 SDR 视频。

| 字段 | 用法 |
| --- | --- |
| 顶层 size | 可选。标注时转正后的画幅，宽高比须和原片一致。 |
| material、size | 唯一材质原名和目标贴图宽高。每边 4–4096 像素。 |
| views | frame 是原始解码序号，从 0 开始。quad 是左上、右上、右下、左下四点。可给多个候选。 |
| 每帧 exclude | 拉正后归一化 UV 多边形列表，原点在左上。标出遮挡、投影或高光。脚本比较清晰度、取样面积与过曝程度，优先采用最佳视图，仅用其他帧填被排除部分。缺口未填满会报错。 |
| 每帧 light | 可选，按四角顺序填相对中性面的线性光照比值，范围 0.125–8。先拉正，再按双线性插值分离光照。表面照明未知时另找光照均匀的帧。 |
| white、outline | 有白纸基准时可填目标白值 1–255。outline 是异形裁切的单个 UV 多边形。 |
| key | 用于粉笔字或彩色线稿。例 `{"bgr":[0.114,0.587,0.299],"low":46,"high":97}`。透明度按 BGR 加权值在两个阈值间变化，可用 color 指定六位 RGB 印色。 |

加 `--bundle runs/model` 输出一份新 UE 导入目录。材质须已分配、名称唯一、使用不透明或剪贴材质，UV 正向铺满一次。原模型目录保留。用 Blender 制作时可先将单独提取的 PNG 赋给对应材质，再导出。二次取材时在同一份配置中保留已采样表面，保证记录完整。动态屏幕可接在静态取样之后。遮挡标注与光照估计需人工或 Agent 判断，输出后复核近景、斜视与换光。
