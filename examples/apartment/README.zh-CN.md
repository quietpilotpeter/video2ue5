# 公寓角点校准

[English](README.md) · [中文首页](../../README.zh-CN.md)

```sh
python demo.py --geometry-only --out runs/target --lang zh-CN
```

公开包只提供数值标记和双语章节配置。练习从 25 个相机样本中选取 4 帧拟合电视右上角，用另外 3 帧复测。`scene.json` 包括墙、地板、电视及标记。起点为刻意偏移的对照点。这个练习不重建完整公寓。

若本机已有获准使用的原配套 `source.mp4` 和 `ue.mp4`，可放入本目录运行 `python demo.py --apartment --out runs/local`。可选 `--solve` 还需安装 `requirements-solve.txt`。这些参数与章节绑定到特定片段。其他影片走[实拍流程](../../docs/workflow.zh-CN.md)。

## 素材使用

公寓实拍和衍生媒体不包含在公开包及 MIT 代码授权中。请勿把本机副本带入发布目录。
