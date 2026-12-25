# Apartment corner calibration

[简体中文](README.zh-CN.md) · [Home](../../README.md)

```sh
python demo.py --geometry-only --out runs/target --lang en
```

The public package includes numeric measurements and bilingual chapter labels. This exercise fits the upper-right TV corner using four of 25 camera samples and checks three separate views. `scene.json` contains a wall, floor, TV and marker. The baseline point was intentionally offset. The full apartment was built separately.

If you have the matching local `source.mp4` and `ue.mp4` with permission, put both here and run `python demo.py --apartment --out runs/local`. Optional `--solve` also needs `requirements-solve.txt`. The timing and marks are specific to that shot. For other footage use the [main workflow](../../docs/workflow.md).

## Media use

The public package and code licence exclude apartment recordings and derivative media. Keep local copies outside the release.
