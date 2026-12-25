# 验证范围和资源开销

[English](validation.md) · [公寓实拍说明](../examples/apartment/README.zh-CN.md)

## 走廊成片

[4K 实拍与 UE5 对比](../examples/corridor/Corridor-4K.mp4)从 4320 × 7680 原片重新解算。UE 5.4.4 以 2160 × 3840 渲染 488 帧。逐帧检查了编码后的两路画面、对比片时间戳与分界线位置。下方命令可核对随包 MP4 的尺寸、帧数和时间戳。场景尺度推断和局部差异见[制作说明](../examples/corridor/README.zh-CN.md)。

## 历史记录

[六机位示例](structure.zh-CN.md)可独立复现开口、遮挡、接触和留出误差。下表保留旧版实拍与编辑器记录，这些记录无法预测新素材的还原效果。公开包不带公寓媒体。

| 检查项 | 本机结果 | 适用范围 |
| --- | --- | --- |
| 视频 | 每路 494 帧，1280 × 960，30 fps，静音 H.264，BT.709 | 历史示例使用现成样片，完整工程另行制作 |
| 电视右上角 | 960 × 720 标注图上，3 帧复测平均误差由 66.007 降到 0.449 像素 | 起点刻意偏移，另用 4 帧拟合。只说明单个角点的定位 |
| 分段解算 | 第 111–171 帧选取的 21 个机位都注册成功，一次运行平均误差约 0.55 像素 | 求解结果可能略有浮动。角点实验单独使用既有机位 |
| 编辑器 | Blender 4.5.3 和 UE 5.4.4 重开 4 个物件，UE 读回 25 个相机采样，两边输出局部第 0、12、24 帧 | 验证基础导入和预览 |
| 离线页面 | Chrome 检查中英文、播放、逐帧、章节、分界线和首尾。另查近景与两种光照页面 | 保留相对路径。自建服务器需支持分段请求 |
| 亮度 | 两路逐帧平均亮度之差的绝对值均值为 0.66，范围 0–255 | 不衡量同一帧内的局部差异，仍需检查高光、反射和接触阴影 |

## 复现

```sh
python -m pip install -r requirements-solve.txt -r requirements-bake.txt
python tools/doctor.py --solve
python -m unittest discover -s tests -v
python examples/dice/run.py --out runs/photo --lang zh-CN
python scripts/footage.py check examples/corridor/Corridor-4K.mp4 --fps 30 --size 2160 3840 --frames 488
```

[静物测试](../tests/test_still.py)使用部分遮挡的椭圆轮廓和透明球，检查留出点、透射颜色、尺度换算和光向变化。未安装 `requirements-bake.txt` 时跳过透明球测试。

设置环境变量 `BLENDER` 后可额外验证后台 Blender 的支撑、穿插、间隔、相机覆盖和原文件保护。测试还覆盖取帧、亮度、清理清单变化、双语参数、章节和输出防覆盖。线上 CI 状态须单独核实。

[近景示例](../examples/dice/README.zh-CN.md)使用 3887 × 2592 标注坐标。46 个标注点的拟合平均误差约 4.34 像素，两个留出点分别为 12.83 和 10.06 像素。照片只有一个方向，尺度和背面仍有推断。历史[网格导入](mesh-workflow.zh-CN.md)测试在同一编辑器版本核验了 3 个组件组、5 个材质实例和 48 个焦距关键帧。运行时碰撞、导航和性能另测。

## 资源

Python 示例如已安装依赖可离线运行。Blender 和 UE 需另行安装，首次着色器编译可能耗时。494 帧未压缩 RGBA8 图片在 1280 × 960 下约 2.26 GiB，在 3840 × 2880 下约 20.35 GiB。预留解算数据库、多遍渲染和引擎缓存空间。仅在用户要求时处理[已登记的帧缓存](../references/cleanup.md)。

## 可复现的结构复核

[实拍出口](../examples/corridor/README.zh-CN.md)与[解析走廊](structure.zh-CN.md)分别检查拟合和结构退步。测试还主动缩窄门洞、降低门楣、漏掉整组管线、改接支路、替换同名实体尺寸、移动 Blender 中的墙体。最后一项需设置 BLENDER。重建旧的时间清单后再跑动态屏幕和光流。CI 不启动 UE，最终画面须在目标引擎复核。
