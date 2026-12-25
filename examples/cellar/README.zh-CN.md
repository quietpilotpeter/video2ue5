# 慕尼黑地下通道

[下载竖屏 4K 对比片](https://github.com/quietpilotpeter/video-to-ue5-open/releases/download/v1.0.1/Cellar-4K.mp4) · [下载横屏 4K 并排版](https://github.com/quietpilotpeter/video-to-ue5-open/releases/download/v1.0.1/Cellar-Side-by-side-4K.mp4) · [English](README.md) · [查看全部影片](../../README.zh-CN.md#实拍与-ue5-对比)

[![经过顶棚管线和楼梯转角，两组均为左实拍、右 UE5](preview.webp)](https://github.com/quietpilotpeter/video-to-ue5-open/releases/download/v1.0.1/Cellar-Side-by-side-4K.mp4)

**17 秒 · 25 fps · 425 帧 · 静音**

镜头扫过配电箱，从管线下方穿过，绕过楼梯转角。竖屏版用移动分界线对照 2160 × 3840 的两幅画面。横屏版在 3840 × 2160 画布上并排展示两个完整视角。

## 为什么要改楼梯转角

第 13 秒，第一版远处的门已经基本对齐，近处的蓝色管件却明显偏右。第二版调整了楼梯侧墙进深和管件位置，让近处墙边掠过镜头的时机更接近实拍。

![第 325 帧，从左到右为实拍、第一版和第二版。白圈标出近处管件，绿圈标出远处门边。](frame-325.jpg)

| 第 325 帧横向坐标 | 实拍 | UE5 第一版 | UE5 第二版 |
| --- | ---: | ---: | ---: |
| 蓝色管件，白圈 | 111 px | 367 px | 114 px |
| 远处门边，绿圈 | 1,454 px | 1,461 px | 1,462 px |

横坐标从 2,160 像素宽的画面左边缘算起。这一帧近处的偏差从 256 像素降到 3 像素，远处由 7 像素变为 8 像素。该机位参与过调整，数据只描述图中的两个位置。连续观看时，走廊宽度、楼梯旁的光照范围和地面反射仍有差异。

## 素材和渲染

选用 [Pittigrilli 拍摄的慕尼黑地下通道](https://commons.wikimedia.org/wiki/File:Walk_through_a_seemingly_endless_cellar_below_an_appartment_block_in_Munich,_Germany.webm) 中 01:08 至 01:25 的片段。实拍原片采用 [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) 发布，分辨率为 1080 × 1920，对比时放大至竖屏 4K。UE5 画面直接以 2160 × 3840 渲染。

用 Blender 搭建管道、线缆和接头，表面使用程序材质。最终在 UE 5.4.4 中用 [Lumen、虚拟阴影贴图和 Movie Render Queue](../../docs/mrq.zh-CN.md) 出片。两个视频均需单独下载。

<details>
<summary>SHA-256 校验值</summary>

- 竖屏版 · `3b60789d61e9eb359af5960f9ba87a5e781b977a118c3c76bce352a66fde789b`
- 横屏版 · `7096d1d0128d8a314a9494eee38938ea906bdfbe3635a01df62f0edbe14cd474`

</details>
