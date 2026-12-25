# Video to UE5

[English](README.md) · **简体中文** · [v1.0.1](CHANGELOG.md) · **[下载技能](https://github.com/quietpilotpeter/video-to-ue5/releases/download/v1.0.1/video-to-ue5-open-v1.0.1.zip)** · [交给 Agent](#交给-agent)

用照片或视频还原可编辑的 Blender 和 UE5 场景。工具负责解算相机运动，并用预留视角检查几何。模型和布光由制作者或 Agent 完成。

## 实拍与 UE5 对比

每组左侧为实拍，右侧为同机位 UE5 渲染。下载完整视频，可以跟着移动的分界线对照两边的细节。

**海滩漫步** · 52.7 秒 · [下载 4K 对比片](https://github.com/quietpilotpeter/video-to-ue5/releases/download/v1.0.1/Beach-4K.mp4) · [海浪、沙地和逆光是怎么做的](examples/beach/README.zh-CN.md)

[![海滩救生塔与近岸浪花，左为实拍，右为 UE5](examples/beach/preview.webp)](examples/beach/README.zh-CN.md)

**慕尼黑地下通道** · 17 秒 · [下载 4K 对比片](https://github.com/quietpilotpeter/video-to-ue5/releases/download/v1.0.1/Cellar-4K.mp4) · [横屏并排版](https://github.com/quietpilotpeter/video-to-ue5/releases/download/v1.0.1/Cellar-Side-by-side-4K.mp4) · [楼梯转角是怎么校正的](examples/cellar/README.zh-CN.md)

[![地下通道顶棚管线和楼梯转角，两组均为左实拍、右 UE5](examples/cellar/preview.webp)](examples/cellar/README.zh-CN.md)

**礼堂走廊** · 16.27 秒 · [下载 4K 对比片](https://github.com/quietpilotpeter/video-to-ue5/releases/download/v1.0.1/Corridor-4K.mp4) · [相机解算与电视画面同步](examples/corridor/README.zh-CN.md)

[![彩墙入口和玻璃门出口，两组均为左实拍、右 UE5](examples/corridor/preview.webp)](examples/corridor/README.zh-CN.md)

<details open>
<summary>单图示例 · 用 Blender 还原六枚透明骰子</summary>

<table>
  <thead>
    <tr>
      <th width="50%" align="center"><a href="examples/dice/README.zh-CN.md#来源与许可">实拍原图 · CC0</a></th>
      <th width="50%" align="center"><a href="examples/dice/match.png?raw=true">Blender Cycles 重建</a></th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td width="50%" align="center"><a href="examples/dice/reference.jpg?raw=true"><img src="examples/dice/reference-preview.webp" width="100%" alt="六枚透明骰子的实拍照片"></a></td>
      <td width="50%" align="center"><a href="examples/dice/match.png?raw=true"><img src="examples/dice/match-preview.webp" width="100%" alt="相同机位的六枚骰子重建图"></a></td>
    </tr>
  </tbody>
</table>

[查看相机拟合与近景细节](examples/dice/README.zh-CN.md)

</details>

## 选一条最短路径

| 任务 | 从这里开始 |
| --- | --- |
| 只检查或对比已有结果 | [审片](references/first-pass.md#独立盲审) · [合成对比](references/comparison.md) |
| 单图还原 | [近景](references/close-up.md) · [材质细节](references/micro-materials.md) |
| 相机与白模 | [实拍流程](docs/workflow.zh-CN.md) · [结构复核](docs/structure.zh-CN.md) · [运动中的结构](docs/alignment.zh-CN.md) |
| 完整场景 | [首轮制作](references/first-pass.md) · [编辑器](docs/editors.zh-CN.md) · [网格与材质](docs/mesh-workflow.zh-CN.md) |
| 特定内容 | [印刷图文](docs/prints.zh-CN.md) · [动态屏幕](docs/screens.zh-CN.md) · [运动物体](docs/moving-shots.zh-CN.md) |
| 最终出片 | [Lumen 与 MRQ](docs/mrq.zh-CN.md) · [成片检查](docs/final-review.zh-CN.md) · [实测范围](docs/validation.zh-CN.md) |

贴图可直接复用、局部采样或自行生成。屏幕和印刷图文优先取自清晰原片，保留其中的人或动物。现场的人和动物不建模。

## 第一次使用

压缩包内含[礼堂走廊 4K 对比片](examples/corridor/Corridor-4K.mp4)和[骰子近景](examples/dice/review.html)。海滩和地下通道影片通过上方链接单独下载。观看示例无需安装依赖。如果已有 Python，执行 `python demo.py --lang zh-CN` 即可看到两个文件的本机路径。

要复算近景和核验视频，在仓库根目录使用 64 位 Python 3.13。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe tools/doctor.py
.\.venv\Scripts\python.exe examples/dice/run.py --out runs/photo --lang zh-CN
.\.venv\Scripts\python.exe scripts/footage.py check examples/corridor/Corridor-4K.mp4 --fps 30 --size 2160 3840 --frames 488
```

- [近景 · 透明骰子](examples/dice/README.zh-CN.md)　用 46 个标注点拟合相机和六枚骰子的摆位。打开 `runs/photo/review.html` 对照原图和随包提供的渲染图。
- [视频 · 礼堂走廊](examples/corridor/Corridor-4K.mp4)　最后一条命令解码检查全部 488 帧、画幅和时间戳。镜头解算、建模与正式渲染见[制作说明](examples/corridor/README.zh-CN.md)。

macOS 或 Linux 用 `python3 -m venv .venv` 和 `source .venv/bin/activate`，后续命令把解释器改成 `python`。Windows 可用 `.\.venv\Scripts\Activate.ps1` 激活环境。再次运行时换个新输出目录。

## 用自己的视频

带平移的连续镜头适合定位。按[相机流程](docs/workflow.zh-CN.md#相机解算)检查变焦、分段和缺帧。独立解算的分段可能属于不同坐标系。先用[留出视角](docs/structure.zh-CN.md)核对开口、遮挡和支撑，再从代表区域扩展到完整场景。已有工程请先确认[插件与写入位置](docs/editors.zh-CN.md#已有工程)。

## 交给 Agent

中英文共用 `video-to-ue5-open`。明确指定语言时优先按指定语言交付，其他时候跟随提问语言。网页默认跟随浏览器，生成时也可选 `--lang zh-CN` 或 `--lang en`。[查看语言规则](docs/languages.zh-CN.md)。

技能目录名为 `video-to-ue5-open`。用 Git 克隆时，运行 `git clone https://github.com/quietpilotpeter/video-to-ue5.git video-to-ue5-open`。让 Agent 读取仓库里的 [SKILL.md](SKILL.md)。也可将干净的完整仓库复制到独立的同名空技能目录。不要将环境和测试输出一起安装。

> 用 $video-to-ue5-open 检查这段视频，找出变焦和适合解算的范围。先给我相机覆盖和缺帧情况，选三个机位留出验收。在独立目录搭白模，核对各转角的净宽与前后遮挡，保留首轮结果。

局部修改只复核受影响的区域。交付影片前按[验收方法](references/acceptance.md)检查原帧和成片。可玩性、导航、碰撞和性能需要单独验证。

## Token 用量

直接看示例、自己运行随包脚本或在本地渲染，都不消耗模型 token。下表是用 Codex 制作示例时的两次实测用量（约数）。

| 任务 | 未缓存输入 | 缓存输入 | 输出 |
| --- | ---: | ---: | ---: |
| [骰子](examples/dice/README.zh-CN.md) · 在已有场景上做第二轮精修 | 9 万 | 758 万 | 3.1 万 |
| [礼堂走廊](examples/corridor/README.zh-CN.md) · 从原片重建到 16.27 秒 4K 对比成片，含 3 个评审 Agent | 44.2 万 | 3,016 万 | 7.9 万 |

同一段上下文可能在多个步骤中反复计入缓存输入。实际用量随查看的帧数和修改轮次变化。想节省 token，可以先让 Agent 用几张关键帧核对机位和布局，再决定是否完整重建。

## 许可

代码、文档和自行渲染的骰子图采用 [MIT](LICENSE)。海滩对比片和预览图见[素材使用说明](examples/beach/README.zh-CN.md#素材使用)。[公寓录像和衍生媒体](examples/apartment/README.zh-CN.md#素材使用)单独保留权利，转发前需确认授权。[骰子参考照片](examples/dice/README.zh-CN.md#来源与许可)采用 CC0 1.0。[走廊原片](examples/corridor/README.zh-CN.md)由 Angoca 以 CC0 1.0 发布。Pittigrilli 拍摄的[慕尼黑地下通道](examples/cellar/README.zh-CN.md#素材和渲染)原片同样采用 CC0 1.0。两条对比片包含实拍片段与 UE5 渲染。原素材的许可不额外授予路人肖像、标识或画面中第三方作品的权利。外部依赖、编辑器、字体和用户素材遵循各自的许可。
