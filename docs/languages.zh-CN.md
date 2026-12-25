# 语言设置

[English](languages.md) · [中文首页](../README.zh-CN.md) · [技能说明](skill.zh-CN.md)

**一个技能，中英文共用。** 用 `$video-to-ue5-open` 提问，明确指定的语言优先。未指定时跟随提问语言。可以说“用中文沟通，交付英文报告”。路径、参数、资产名、JSON 字段和实测数字保持原样。遇到报错，用选定语言解释并保留原始诊断。

**离线页面。** `structure.py`、`demo.py --out runs/watch`、`examples/dice/run.py`、`make_slider.py`、`compare_details.py`、`light_compare.py` 和 `light_report.py` 统一支持 `--lang auto`、`--lang zh-CN` 和 `--lang en`。自动模式下，中文浏览器使用简体中文，其他语言回退到英文。参数只指定初始语言。页面上的语言按钮会保留帧号、分界线、放大位置或报告选项。切换无需联网。

## 自定义双语标签

```sh
python scripts/make_slider.py runs/reference.mp4 runs/ue.mp4 --fps 30 --lang auto --mark "0,50,Entry" --mark "106,50,Living room" --labels captions.json --out runs/bilingual.html
```

先将下面的内容保存为 `captions.json`。章节用 `--mark` 中的帧号对应，可选的 `rightLabel` 用于右侧标签。缺失字段沿用命令行传入的值或内置默认值。

```json
{
  "en": {"title":"Apartment","leftLabel":"Footage","note":"Check the window.","chapters":{"0":"Entry","106":"Living room"}},
  "zh-CN": {"title":"公寓","leftLabel":"实拍","note":"请留意窗边。","chapters":{"0":"入户","106":"客厅"}}
}
```

完整示例见[公寓章节配置](../examples/apartment/labels.json)。近景页可加 `--paired-labels`，所有视图和区域名称都按 `"Photo · 实拍"`、`"Edge · 边缘"` 这样的格式填写。不加该选项时保留原名。个人备注、评审原文和项目名保留输入语言。

视频角标在合成时写入，不能随网页切换。公寓对比片采用 CAM 和 UE5。制作中文版可在 `wipe.py` 上指定 `--font <含中文字形的字体> --left 实拍 --right UE5`。命令帮助、底层日志和机器可读数据可保留英文。两种语言共用同一套坐标、帧号、阈值和验收标准。
