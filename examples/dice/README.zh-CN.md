# 用一张实拍照片重建六颗透明骰子

[English](README.md) · [本地对照页](review.html) · [近景检查工具](../../references/close-up.md)

<table>
  <thead>
    <tr>
      <th width="50%" align="center"><a href="#来源与许可">实拍原图 · CC0</a></th>
      <th width="50%" align="center"><a href="match.png?raw=true">Blender Cycles 重建</a></th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td width="50%" align="center"><a href="reference.jpg?raw=true"><img src="reference-preview.webp" width="100%" alt="六枚透明骰子的实拍照片"></a></td>
      <td width="50%" align="center"><a href="match.png?raw=true"><img src="match-preview.webp" width="100%" alt="相同机位的六枚骰子重建图"></a></td>
    </tr>
  </tbody>
</table>

点击任一图片查看 5413 × 3609 原图。[下载技能包](https://github.com/quietpilotpeter/video-to-ue5-open/releases/download/v1.0.1/video-to-ue5-open-v1.0.1.zip)并解压，打开 `examples/dice/review.html` 即可同步放大两张图。选择「凹点」看漆面，选择「投影」看彩色光斑。[低机位图](side.png)用于检查骰子之间的接触，只有主机位有实拍参考。

## 复现

按[快速开始](../../README.zh-CN.md#第一次使用)安装 Python 依赖。在仓库根目录运行以下命令，每次使用新的输出目录。

```powershell
python examples/dice/run.py --out runs/photo
```

这条命令会重新拟合相机和骰子摆位，用随包渲染图生成离线对照页。要从网格和灯光重新渲染，先将 `BLENDER` 设为 Blender 可执行文件路径，再安装光线追踪依赖。

```powershell
python -m pip install -r requirements-bake.txt
python examples/dice/run.py --blender "$env:BLENDER" --out runs/dice
```

重建脚本保存可编辑的 `scene/dice.blend`，重新打开后渲染两个角度并检查几何。默认使用 CPU，支持的 NVIDIA 显卡可追加 `--optix`。追加 `--preview` 可先以 900 × 600 试渲染。随包图片使用 Blender 4.5.3 和 Cycles 自适应采样。主图为 5413 × 3609，最多 384 次采样。低机位图为 2100 × 1400，最多 144 次采样。

## 如何看这组对照

- **相机和轮廓**　[拟合脚本](solve.py)调用[通用投影与轮廓函数](../../scripts/still_fit.py)，使用 3887 × 2592 预览中的 46 个手工标注圆心和可见轮廓，估计相机横滚、骰子摆位、尺寸和点阵偏差。标称边长取 16 毫米，单图无法确定真实尺度和隐藏深度。
- **点位误差**　按标注图坐标计算，参与拟合的圆心平均误差为 4.34 像素。紫色和黄色骰子各留出一个顶面点，误差分别为 12.83 和 10.06 像素。两点来自同一张照片，参数见 `layout.json`。
- **接触关系**　[网格脚本](shell.py)将圆角外壳和凹陷点漆连成一体，隐藏面按相对两面点数之和为七推断。[场景脚本](build.py)把四枚骰子放在纸面，另两枚放在上层。查看 `shape.json` 可核对六个连通外壳。`contacts.json` 在 0.012 毫米容差下记录四处直接支撑和两处间接支撑。几何接触无法证明堆叠受力稳定。
- **彩色光斑**　[光照脚本](photons.py)调用[通用焦散烘焙](../../scripts/caustics.py)，沿主光方向追踪 2816 万条光线，把穿过骰子网格后落在纸面上的光照打包进工程。[材质脚本](optics.py)近似处理树脂散射和点漆背面的颜色。实拍照片仅用于测量与对照。只换机位可以直接渲染。移动骰子或主光后，请先把 **Paper** 材质中的 **Emission Strength** 调为 0，重算光照贴图后再启用。

示例针对这组骰子的形状和材质编写。更换照片后需要重新标注、建模和调材质。[转入 UE5](../../docs/mesh-workflow.zh-CN.md) 时还需重新确认透明材质和光照。

## 来源与许可

实拍来自 Emanuel Jöbstl 和 Martin Thoma 的 [Six coloured dice.jpg](https://commons.wikimedia.org/wiki/File:Six_coloured_dice.jpg)，拍摄日期为 2016 年 11 月 30 日，原作者采用 [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)。包内 `reference.jpg` 保留原始分辨率、色彩配置和压缩图像数据，移除 EXIF、XMP 和 Photoshop 元数据后逐像素核对。照片沿用 CC0。项目原创代码、说明和示例渲染采用 [MIT](../../LICENSE)。
