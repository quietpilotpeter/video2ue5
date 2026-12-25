# 连续镜头中的运动物体

只跟踪门、车辆等物件。现场的人或动物按遮挡排除，不建模或制作动画。屏幕内的影像变化走[动态屏幕流程](screens.zh-CN.md)。

[English](moving-shots.md) · [几何和材质](mesh-workflow.zh-CN.md) · [电影渲染队列](mrq.zh-CN.md)

## 保留原片时间轴

先索引完整原片，再输出选定区间。下面以 30 帧每秒输出第 5 秒起、到第 27 秒之前的画面。

```powershell
python scripts/footage.py map original.webm --fps 30000/1001 --out runs/full
python scripts/normalize.py original.webm --start 5 --stop 27 --fps 30 --cfr-grid --width 3840 --out runs/plate
```

第一条命令按素材实际帧率填写。起止时间相对首张显示帧，可用分数。建议让区间时长乘帧率得到整数，脚本会四舍五入，最少输出一帧。`source_map.json` 保留原片的解码序号，`manifest.json` 记录原始和输出尺寸、区间、重复帧数和最大时间误差。参考片无声，放大原片时请明确说明。

默认按实测时间戳取最近帧。有些固定帧率素材的时间戳会取整到毫秒。`--cfr-grid` 逐帧确认时间戳偏差在半个时间刻度以内，再按标称帧率的有理数时间轴采样，避免取整造成的连续跳帧和重复。帧率转换仍有可能需要重复帧。可变帧率素材省略此选项。

## 分开解算相机和主体

选择不同深度的固定地标，用已知尺寸定标，再用第二处独立约束验证。大型前景物体移动时，按轮廓绘制遮罩，保留可见的桥墩、地面等固定参照。在解算尺寸下，为每张实际选中的独立关键帧准备一张 8 位灰度图。第 42 帧对应 `f00000042.jpg.png`。黑色排除特征，白色保留。

```powershell
python scripts/solve_camera.py runs/full --start 60 --end 180 --step 10 --width 960 --mask-dir private/masks --seed-pair 90 110 --out runs/background
```

初始化选择两张已选中、存在匹配且有真实视差的关键帧。`--init-min-angle` 以度指定初始三角化角度，降低门槛会增加深度误差风险。独立解算段的原点、比例可能不同。原地摇摄时可用固定背景方向拟合旋转，约束相机中心，在多张重叠视图上验证。统一世界坐标后再混合两段姿态。用未参与拟合的轨道边缘、立柱和遮挡关系检查，不能只看平均重投影误差。

## 导出整组平移

对只平移的刚性组合，在 Blender 中为对象或父级设置关键帧。组内所有要导出的对象共用一个 `part`，至少在一个成员上添加标记。

```python
mesh["part"] = "Carriage"
mesh["v2u_translate"] = True
```

[导出脚本](mesh-workflow.zh-CN.md)按整数帧读取求值后的世界变换，检查同组位移一致、旋转和缩放保持不变。含运动的版本 2 清单用 `translation` 保存相对首帧的 XYZ 位移，单位为米。纯静态清单沿用版本 1。UE 为每个运动组生成一条线性变换轨道，回读关键帧时间和位置，预览抽帧也使用对应位移。检查 `ue.json`，并核对片头、交错遮挡处与结尾的实渲位置。相机和物体使用从零开始的输出帧号。运动组不能配静态顶点光照。车轮自转、转弯和骨骼形变需另行处理。

```powershell
python scripts/import_bundle.py --bundle runs/model --out runs/build --editor "$env:UE_EDITOR" --lumen --max-turn 2 --max-step 0.5
```

示例将每帧最大转角设为 2 度，最大位移设为 0.5 米。两项均可选，根据实际镜头与帧率调整。超限时在启动 UE 前指出相邻帧号，检查单位、坐标、时间轴和剪辑点。峰值写入 `job.json` 的 `continuity`。

## 户外材质与成片检查

把材质的 `v2u_kind` 设为 `cutout`，把带透明通道的 PNG 或 TGA 路径写入 `v2u_path`，材质整体不透明度保持 1。在交付尺寸下检查镂空边缘。平行光可用 `angle_deg` 调整阴影软硬。灯光配置可加入 `"haze": {"density": 0.008, "start_m": 20, "falloff": 0.2, "max_opacity": 0.5, "color": "92A3BA"}` 创建指数高度雾。`height_m` 调整雾层高度，`cutoff_m` 可让远处的天空穹顶不受雾影响。

按[成片检查](final-review.zh-CN.md)分别扫描原始序列和编码后净片。`scan_blocks.py` 的 `near_black_frames` 单独列出整帧最大显示亮度低于或等于阈值的区间，含首尾帧。对照原片和相邻帧排查缺帧与正常淡出。另查相机衔接、远景重复几何、细小高光、支撑关系和最终对比片。
