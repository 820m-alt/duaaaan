# 雪林赤狐 · RTX 3090 三机位实测

[14.64 秒快剪](snowline-3-shots.mp4) · [离线交互包](https://github.com/820m-alt/duaaaan/releases/tag/magi2-3090-views-v1.0.0) · [安装原生 ComfyUI](../../ops/magi-comfy/) · [更换机位与运镜](../../ops/multi-angle/)

| 镜头 | 从首图到成片 | 种子 | 引擎秒数 | 提交至轮询秒数 | 全卡采样峰值 | 文件 |
|---|---|---:|---:|---:|---:|---|
| 01 侧面跟拍 | [首图](snow-views/input/dc87304dcebdc687c7ae4d462db18f54.png) → [视频](view-01.mp4) | 3160 | 297.939 | 299.125 | 15,360 MiB | [画布](snow-views/angle-01.ui.json) · [报告](view-01.json) |
| 02 转向镜头 | [首图](snow-views/input/f693f2ceee79ac78c2b5f63fcc00dbc4.png) → [视频](view-02.mp4) | 3161 | 296.502 | 297.757 | 15,706 MiB | [画布](snow-views/angle-02.ui.json) · [报告](view-02.json) |
| 03 高位俯拍 | [首图](snow-views/input/da3e31f47df6d98e076dc960bb708df7.png) → [视频](view-03.mp4) | 3162 | 292.113 | 293.276 | 15,406 MiB | [画布](snow-views/angle-03.ui.json) · [报告](view-03.json) |

![01 侧面跟拍，起始、中间和末帧](frames-01.jpg)
![02 转向镜头，起始、中间和末帧](frames-02.jpg)
![03 高位俯拍，起始、中间和末帧](frames-03.jpg)

### 直接使用

- **想看效果**　完整下载、解压后用 Chrome 打开 `gallery.html`。可以切换镜头、同步播放或点“复用镜头”。修改种子和文字，下载新的 ComfyUI 画布与首图。页面不发起推理。网页中改动只保存在本页内存中。
- **想复现视频**　准备下方环境。原生入口加 `--views` 会装好三张图和三组画布。手工安装时，将 [input/](snow-views/input/) 里的三张 PNG 复制到正在运行的工作区 input，不改文件名。拖入 [UI JSON](snow-views/)，按 01、02、03 逐镜生成。提交 API 时发对应 `.api.json` 的整个对象。快捷台可读 `.studio.json`，另核对选图。
- **想重做首帧**　独立的 [Qwen 图片工作流](still-graphs/) 从同一张 [snowline.png](../../source/magi2-studio/frontend/public/snowline.png) 开始。先把原图复制到图片端 input，检查五个图片模型的相对路径。重新生成的首帧需在 21 号节点手动选用。随包首帧可直接跳过本步骤。
- **想做新题材**　把任意一张自有横图上传到 21 号节点。在 2 号节点只写一个连贯动作。先用 480×272、目标 2 秒的草稿检查方向，再决定是否消耗一次标准片的算力。

### 视频环境和计时

NVIDIA GeForce RTX 3090，24,576 MiB，驱动 595.71.05，主机内存配额 90 GiB，数据卷 130 GiB，另有系统卷和 VAE 所在目录。PyTorch 2.12.1+cu130、Triton 3.7.1、ComfyUI 0.46.0、PyAV 18.1.1。新装请为所有依赖、缓存及输出单独留余量。[五个文件](../../docs/COMFY.md#模型放哪里)共 94,535,630,301 字节。

采用 Preview 114B 的 NVFP4 权重、ND24 逐层卸载、配套 27B NVFP4 文字塔、Wan2.2 VAE、音频 VAE、v2 8-NFE 蒸馏 LoRA 和 PyTorch SDPA。检查通过 224 组适配器层。未启用精修、外部插帧或额外注意力包。这里没有正式 482B、INT4、INT8 或 8B 替代编码器的速度数据。

在 [Ampere 兼容工作区](../../ops/stream-ampere/LAUNCH.md) 以 `start --no-cache` 启动，使用 [benchmark.py](../../source/magi2-studio/tools/benchmark.py) 的原生 ComfyUI 通道运行每条 `.studio.json`。实际执行图与随包 API 图除 SaveVideo 保存前缀外一致。按原生 execution_start 到 execution_success 取差，每 0.5 秒采集一次 GPU。所有生成节点缓存命中为零，未清除系统文件页或编译缓存。连续测三条不同内容，每条一次。设备采样不是瞬时峰值或显存下限。

### 首帧从哪里来

[左转请求](still-graphs/left45.json)、[右转请求](still-graphs/right45.json) 和 [俯拍请求](still-graphs/topdown.json) 来自另一张 RTX 5090 D 32 GB 的 ComfyUI 0.50.0，分别耗时 73.539、47.127、46.558 秒，GPU 采样最高 30,147 MiB。Qwen Image Edit 2509、7B 视觉语言编码器、图片 VAE、角度与 Lightning LoRA 各一件。4 步，种子 3159，1360×768。视角权重与公开同名版本的哈希不同，不能保证同像素复现。上面的 3090 成绩从准备好的 PNG 开始。实拍多机位也可用。

### 看样片时留意

第一镜向右走了多步，靠后有金色拉丝。第二镜有明显白雾，耳朵动作不明显。第三镜俯视构图清晰，雪地没有形成清晰的连续脚印。每镜独立生成，相机角度未经几何标定，不能保证跨镜背景和角色完全一致。

每镜目标 5 秒。H.264 为 61 帧、12.5 fps、4.88 秒，原始 AAC 为 44.1 kHz、约 4.90 秒。实听第一条出现旁白，第二条有额外乐声，第三条接近静音。公开 MP4 仅保留原视频轨，逐帧解码比对相同。报告 `media` 记录原始带音轨文件，`silent_copy` 对应公开副本。快剪按 03 → 01 → 02 [直拷拼接](../../ops/shot-lanes/EDIT.md)，[校验记录](cut.json)含 183 帧与 H.264 包逐一比对结果。未使用单次长视频推理或转场。Powered by Stability AI · [许可](../../NOTICE.md)

### 文字塔附加实验

[文字对照](text-62.json) 与 [单独运行说明](../../ops/qwen-62/) 涉及 62 层实验路径。上表三段均使用原来的 64 层路径。 另见[同一机位的 64 层复验、62 层独立运行和逐帧对照](decode-control/)。
