# 用 Lumen、虚拟阴影和电影渲染队列出片

[English](mrq.md) · [模型导出与导入](mesh-workflow.zh-CN.md)

适合需要室内反弹光、接触阴影和连续反射的镜头。已在 Windows、UE 5.4.4、DX12 和 SM6 上验证。需要引擎内置的 Movie Render Queue 插件。首次运行要编译着色器、构建网格距离场。原有的快速预览流程仍然可用。

## 跑通自带示例

安装 `requirements.txt`，把环境变量 `BLENDER` 和 `UE_EDITOR` 指向各自的可执行文件。从仓库根目录运行。已生成示例时跳过第一条命令。

```powershell
& $env:BLENDER -b --factory-startup --disable-autoexec --python-exit-code 1 --python scripts/example_bundle.py -- --out runs/ring
python scripts/import_bundle.py --bundle runs/ring/bundle --out runs/lit --editor "$env:UE_EDITOR" --lumen --size 960x540
python scripts/render_mrq.py --build runs/lit --out runs/proof --editor "$env:UE_EDITOR" --start 9 --stop 18
python scripts/render_mrq.py --build runs/lit --out runs/film --editor "$env:UE_EDITOR" --size 3840x2160
python scripts/encode_plate.py runs/film/ue --fps 24 --out runs/film.mp4
```

示例共 48 帧，每秒 24 帧。换成自己的视频后，按原帧率编码，保持镜头宽高比。4∶3 的镜头在宽度 3840 时应填 `3840x2880`。每次指定新目录。导入脚本新建工程并重载核查，渲染脚本单独启动离屏编辑器。渲染时关闭同一工程的交互编辑器。试片包含起始帧，排除结束帧。由于历史帧会影响反射和抗锯齿，交付时应连续渲染整段。

## 校准室内光影

- `--lumen` 在新工程内开启软件 Lumen 全局光照、反射、距离场和虚拟阴影贴图，关闭静态光照，跳过顶点漫反射并清零模拟补光。灯具按 `power` 发光，先检查 `shadow`、光源尺寸及自发光，再用 `indirect` 单独调节每盏灯对间接光的贡献，取值 0 至 6。
- 复制灯光文件，在导入时追加 `--lighting runs/custom.json`。分开检查窗外高光、地板受光、家具落影。玻璃如果共用一个材质，可以在灯光配置中加入 `"pane_opacity":{"WestWindow":0.26}`。键是唯一部件名，部件只能有一个玻璃材质槽，值越大玻璃材质占比越高。
- 有明确的色温过渡时，在灯光 JSON 中填写 `white_temp_keys`，每帧一个 1500 至 15000 K 的有限数值。三帧示例为 `[6500, 6600, 6700]`。该曲线优先于 `white_temp`。用转场前后都可见的中性表面校准，在留出帧检查实际色彩。固定白平衡可省略此项。
- `lens_flare_intensity` 取 0 至 8，电影渲染默认 0.03。灯具接近边缘时，对照关闭与开启光斑的画面，再调泛光。光斑无法修正光源位置。新建工程后在 `ue.json` 中核对 `saved_white_temp_keys`、`saved_exposure_keys` 和 `lens_flare_intensity`。普通预览没有显式设置光斑时回报 null。改变这些设置后重新构建。
- 先调灯和白平衡，最后调整逐帧曝光。`white_temp` 为 1500 至 15000 K。`film_slope`、`film_toe`、`film_shoulder`、`vignette` 和 `motion_blur` 均为 0 至 1。引擎运动模糊默认 0.35，避免再次叠加快门模糊。
- 编码前查看 `verified.json`。程序核查序号、尺寸和 PNG 完整性。`runtime.jsonl` 逐帧记录分辨率、抗锯齿、预热及运行时渲染配置。默认以 100% 屏幕比例输出，使用 TAA、8 帧引擎预热、36 次渲染预热（`--warmup`），时间和空间采样均为 1。在 `editor.log` 中检查着色器失败和虚拟阴影页池告警。
- 对最终视频解码，按同一时刻、同一亮度范围对照实拍。分别汇报分区亮度误差和扣除每帧平均亮度后的误差，检查未用于调参的视角、转场、快速转身和窗框边缘。参见[成片检查](final-review.zh-CN.md)。
