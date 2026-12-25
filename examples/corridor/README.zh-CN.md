# 从彩墙走到玻璃门 · 4K 走廊对比

[观看 4K 实拍与 UE5 对比](Corridor-4K.mp4) · [下载 MP4](https://github.com/quietpilotpeter/video-to-ue5-open/releases/download/v1.0.0/Corridor-4K.mp4) · [English](README.md) · [返回首页](../../README.zh-CN.md)

[![入口彩墙和出口玻璃门，每组左侧为实拍，右侧为 UE5](comparison.jpg)](Corridor-4K.mp4)

**竖屏 2160 × 3840，30 fps，488 帧，16.27 秒，静音。** 分界线左侧为实拍，右侧为 UE5。分界线移出画面时，可以看清其中一侧的全幅画面。网页无法预览时，下载 MP4 或解压后用支持 H.264 的播放器打开。

## 看哪里

- **0–5 秒**　看近处弧柱移出画面时，蓝色长椅、公告栏和彩墙如何依次显露。
- **5–11 秒**　沿右侧墙缝看透光和地面反光，再看远端玻璃门的位置是否稳定。
- **11 秒到片尾**　看弧墙转角、坡道防滑条、门框遮挡和右侧电视里的动态画面。

## 制作与局限

从 [Angoca 的 8K 走廊录像](https://commons.wikimedia.org/wiki/File:FCE-310-1-AccessAuxiliarAuditoriumsFromMainAuditorium.webm)重新[解算相机](../../docs/workflow.zh-CN.md)。按原片时间戳将完整镜头对齐到 30 fps。83 个采样机位全部注册，再用光流补齐运动。建模和布光需要人工或 Agent 判断。

在 Blender 中按多视角观测重建墙体、坡道、出口和陈设。[公告栏和海报](../../docs/prints.zh-CN.md)使用局部取样，[电视](../../docs/screens.zh-CN.md)使用同步画面。纹理分别贴到对应模型，没有把整帧实拍投回场景。现场人物只在实拍侧出现，图文和屏幕里的人物保留。

将[网格和材质](../../docs/mesh-workflow.zh-CN.md)导入 UE 5.4.4，重开工程核对绑定，用 [Lumen、虚拟阴影贴图和电影渲染队列](../../docs/mrq.zh-CN.md)逐帧输出 4K。出口高度按约 2.2 米估算。地面亮带使用局部补光，反射的宽度和色调仍有差异。玻璃门外的植被和远景做了简化。

原片由 Angoca 以 [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) 发布，可单独下载[原始 WebM](https://upload.wikimedia.org/wikipedia/commons/9/9b/FCE-310-1-AccessAuxiliarAuditoriumsFromMainAuditorium.webm)。示例随包提供对比片和预览图。8K 原文件、场景工程和渲染缓存留在制作端。

<details>
<summary>可选的门洞测量自检</summary>

从仓库根目录运行，输出到新目录。

~~~sh
python examples/corridor/run.py --out runs/exit --lang zh-CN
~~~

这个[结构检查](../../docs/structure.zh-CN.md)单独使用[存档的 8 个机位](source.json)。[门洞拟合](structure.json)使用局部奇数帧，[验收](evidence.json)使用偶数帧。864 × 1536 标注图上共检查 16 个留出角点，容差为 6 像素。留出只针对角点拟合。成片制作重新解算了相机，未使用这组存档机位。另有[局部取样配置](prints.json)可配合原片单独使用。

</details>

[海滩漫步](../beach/README.zh-CN.md) · [慕尼黑地下通道](../cellar/README.zh-CN.md)
