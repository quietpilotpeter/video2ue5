# 用一张实拍照片重建六颗透明骰子

[English](README.md) · [本地对照页](review.html) · [近景检查工具](../../references/close-up.md)

| 原始实拍 | Blender Cycles 重建 |
| --- | --- |
| ![六色透明骰子实拍](reference.jpg) | ![同机位渲染](match.png) |

解压后用浏览器打开 `review.html`。切换圆角、凹点、支撑、折射和投影。点击放大，拖动任意一侧同步移动。另有一张[低机位图](side.png)用于观察遮挡和支撑。没有该角度的实拍，不能据此判断背面是否还原准确。

## 复现

按[快速开始](../../README.zh-CN.md#第一次使用)安装 Python 依赖。在仓库根目录执行，每次选新目录。

```powershell
python examples/dice/run.py --out runs/photo
python examples/dice/run.py --blender "$env:BLENDER" --out runs/dice
```

第一条命令用手工标注重算镜头与摆位，复用包内渲染图生成独立对照目录。第二条还会新建可编辑的 `scene/dice.blend`，渲染两个角度并重开模型检查形态和接触。将 `BLENDER` 设为本机 Blender 可执行文件路径。默认使用 CPU，支持 OptiX 的显卡可在第二条命令末尾加 `--optix`。随包示例使用 Blender 4.5.3、2400 × 1600、64 次采样。

- [标注与拟合](solve.py)在 3887 × 2592 的同画幅预览上记录 46 个参与求解的圆心。假设等边、水平桌面和上下两层，约束了相机注视高度、焦距和红色骰子的估计朝向。单图无法确定真实尺度，边长暂取 16 毫米。
- [网格生成](shell.py)制作带圆角、真实凹点和独立漆面的封闭网格。[场景构建](build.py)创建可编辑的骰子、纸面、材质、灯光与相机。照片只用于观察和对照。背面按相对两面点数之和为七推断。漆层背面、透射阴影与小气泡都有近似处理。
- `layout.json` 记录拟合参数及两处留出的顶面标记。参与拟合的点平均误差约 6.12 像素，两处留出点误差约 16.41 和 9.32 像素。单位是标注图像素。三组读数都来自同一张照片。
- `shape.json` 应测得每颗骰子一个连通外壳。`contacts.json` 按 0.012 毫米容差检测，四颗直接接触纸面，两颗通过相邻物件连接到纸面。几何连接无法证明堆叠在受力时一定稳定。

示例针对骰子这一类物件编写。换照片后需要重新标注、确定形状约束、建模和调材质。包内近景图由 Blender 渲染。需要 [UE 版本](../../docs/mesh-workflow.zh-CN.md)时应重新确认透明材质、折射和引擎实际输出。

## 来源与许可

实拍来自 Emanuel Jöbstl 和 Martin Thoma 的 [Six coloured dice.jpg](https://commons.wikimedia.org/wiki/File:Six_coloured_dice.jpg)，拍摄日期为 2016 年 11 月 30 日，原作者采用 [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)。包内 `reference.jpg` 保留原始分辨率、色彩配置和压缩图像数据，移除 EXIF、XMP 和 Photoshop 元数据后逐像素核对。照片沿用 CC0。项目原创代码、说明和示例渲染采用 [MIT](../../LICENSE)。
