# Language settings

[简体中文](languages.zh-CN.md) · [English home](../README.md) · [Skill](../SKILL.md)

**One workflow, two languages.** Use the same `$video-to-ue5-open` skill for English or Simplified Chinese. State the output language explicitly or write in your preferred language. A prompt such as “用中文沟通，交付英文报告” keeps the conversation in Chinese and the report in English. Copy paths, CLI options, asset names, schema keys and measurements exactly. Explain errors in the chosen language and retain the original diagnostic for troubleshooting.

**Offline views.** `structure.py`, `demo.py --out runs/watch`, `examples/dice/run.py`, `make_slider.py`, `compare_details.py`, `light_compare.py` and `light_report.py` accept `--lang auto`, `--lang en` or `--lang zh-CN`. Auto selects Chinese for a Chinese browser locale and English otherwise. Explicit flags set the initial display. The language button preserves the current frame, split, zoom or report selection. Switching uses bundled text and does not call a translation service.

## Localize your own labels

```sh
python scripts/make_slider.py runs/reference.mp4 runs/ue.mp4 --fps 30 --lang auto --mark "0,50,Entry" --mark "106,50,Living room" --labels captions.json --out runs/bilingual.html
```

Save this example as `captions.json`. The keys are frame numbers from `--mark`. The optional `rightLabel` field works like `leftLabel`. An omitted field falls back to the CLI value or the built-in default.

```json
{
  "en": {"title":"Apartment","leftLabel":"Footage","note":"Check the window.","chapters":{"0":"Entry","106":"Living room"}},
  "zh-CN": {"title":"公寓","leftLabel":"实拍","note":"请留意窗边。","chapters":{"0":"入户","106":"客厅"}}
}
```

For the full route see [labels.json](../examples/apartment/labels.json). Still pages accept `--paired-labels` with captions like `"Photo · 实拍"` and `"Edge · 边缘"` on every view and region. Without this option the supplied labels remain literal. User notes, review text and project names stay in their original language. MP4 labels are baked in. Use `wipe.py --left Footage --right UE5` or specify a Chinese font and Chinese labels. The example film uses CAM and UE5.

Command help, low-level logs and machine-readable data can remain in English. Both editions use the same coordinates, frame numbering, thresholds and validation rules.
