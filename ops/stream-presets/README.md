<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Stream 分镜预设与尾帧接镜

针对 MAGI-2 Preview 114B Stream 8-NFE。可以先试构图，再输出横屏或竖屏镜头，按镜号管理种子，最后把上一镜的尾帧用作下一镜的首帧。借鉴的是多镜头制作方法。生成的文件只使用 Stream 的模型、编码器、采样器和节点。

[直接下载六套预设](https://github.com/820m-alt/duaaaan/releases/download/stream-presets-v1.0.0/Stream-Presets.zip) · [安装方式](INSTALL.md) · [H3 对照](../../docs/H3-to-MAGI2-Stream.md)

下载包包含下方五组及一个单独导出的第二镜。后者取自[96 GB 雪林无声副本](../../evidence/rtxpro6000-stream/fox-silent.mp4)第 61 帧，按解码 RGB 核对，种子为 46。预设只引用这一帧，使用时不必重新提取。

## 一次导出五组预设

在仓库根目录，用已安装 Studio 后端依赖的 Python 3.12 执行。不需要 GPU 或模型权重。命令只向全新的目录写文件，不启动服务，也不会生成影片。

```bash
python3 -B ops/stream-presets/presets.py --out shots
```

| 文件名前缀 | 目标画面 | 基准种子 | 用途 |
|---|---|---:|---|
| quick | 480×272，2 秒 | 42 | 用雪林首帧快速检查构图 |
| wide | 896×512，5 秒 | 42 | 沿用内置 06 雪林赤狐参数 |
| rain | 896×512，5 秒 | 603 | 沿用内置 07 夜雨纸舟参数 |
| tall | 512×896，5 秒 | 120 | 以茶杯首帧测试竖屏微距 |
| story | 896×512，5 秒 | 42 | 用本地规则整理三段动作和环境声 |

如果程序目录单独解压，可加 `--studio /root/magi2-studio-update`。部分旧 RC4 更新包只有 06，整套导出会略过缺失的 07。已完成的旧测试见 [06 与 07 的实测记录](../../evidence/rtxpro6000-stream/)。六套配方已在既有云端工作区通过 CPU 原生结构检查，next 另经 Studio API 实卡生成，见[接镜原始测量](../../evidence/rtxpro6000-stream/next46.json)。5 秒是请求值，已有样片为 61 帧、12.5 fps、4.88 秒。预览时也请检查原声是否混入额外人声。

## 怎样使用每组文件

- `index.json` 列出构图、种子、首帧和目标时长。
- `*.studio.json` 在快捷台导入。提交前确认仍显示正确首帧。
- `*.ui.json` 拖进对应 Stream 的原生 ComfyUI，种子控件为固定模式。
- `*.api.json` 供已有的原生 API 客户端使用，外层含 `prompt`。首次导入画布请用 UI 文件。
- `input/` 保存配方引用的首帧。内置图片通常随 Studio 提供。自订图片和提取的尾帧使用 32 位小写十六进制文件名，跨机器要连同文件名保留。请核对图像、提示及工作流的使用范围再分享。

## 用自己的首帧和分镜

```bash
python3 -B ops/stream-presets/presets.py --out tea-shot \
  --first-frame cup.png --shot 1 --variants 3 --seed 120 --story \
  --prompt '镜头一：镜头贴近白瓷杯沿。镜头二：茶汤缓缓落入杯中。镜头三：水流变细，最后一滴落下。环境声：只听见倒茶声和最后一声水滴。'
```

自订图片可用 PNG、JPEG 或 WebP，最大 16 MiB。默认根据图片方向选择横屏或竖屏。加 `--preset quick` 可先做 2 秒的小尺寸构图测试。用 `--seconds` 调整 1 至 10 秒的目标时长，间隔为 0.5 秒。固定 8 次单分支前向、视频与音频引导均为 1，不使用负向分支。

`--story` 调用 Studio 离线规则，按 30%、40%、30% 划分同一镜头的三个动作阶段。5 秒的分界在 1.5 秒和 3.5 秒。分段只用于提示，不保证模型逐帧严格遵守。单组的提示与种子都可改。每个镜号保留 4 个种子，第一镜基准 120 的三个候选是 120、121、122，第二镜从 124 开始。同种子有助于做对照，不能锁定角色外貌。

## 用上一个镜头的最后一帧

```bash
python3 -B ops/stream-presets/presets.py --out second-shot \
  --tail first.mp4 --shot 2 --seed 42 --story \
  --prompt '延续画面中的方向和机位，赤狐轻抬前爪，缓慢越过雪地上的树枝，再停下来嗅一嗅。只保留踏雪声。'
```

这里直接复用 [本地尾帧工具](../shot-lanes/EDIT.md)，需要 FFmpeg 和 ffprobe。只用自己的可信本地 H.264 MP4，输入须为固定帧率、无旋转标记的单视频轨。程序提取最后一帧并核对 RGB 像素。请先看 `second-shot/input/` 中的 PNG。若最后一帧有运动模糊或变形，可另选清晰的一帧，以 `--preset next --first-frame 清晰帧.png` 替代 `--tail`。这里没有同时锁定首尾帧，也不传递上一段的音频或隐藏状态。

若在实际运行 Studio 的机器上制作预设，可以在以上自订首帧或接镜命令加 `--input-dir "$MAGI_HOME/input"`，请先确认 MAGI_HOME 是本次工作区。该选项只将一张已规范化的新 PNG 放进已有 input 目录。文件重名且内容不同时停止。若先在本地准备，使用时请复制输出中 input 下的 PNG 到目标工作区的 input，保留文件名。

## 离线验证

```bash
python3 -B -m unittest discover -s ops/stream-presets -p test_presets.py -v
```

回归测试使用真实 Studio 的 Submission、配方、API 和编辑器处理函数，核对节点连线、提示词、种子、尺寸、首帧及文件保护。尾帧测试需要仓库中的公开雪林样片和 FFmpeg。没有相应组件时该项显示跳过。

在具备完整 ComfyUI 与 ND 节点的 Stream 环境可再运行以下命令。它会在 CPU 模式调用 `execution.validate_prompt`，只用虚拟模型文件清单，不渲染。请只指定本人信任的程序目录。

```bash
python3 -B ops/stream-presets/validate_comfy.py shots \
  --studio source/magi2-studio --comfy /root/ComfyUI
```

请使用与生成时相同版本的模板和代码。在本次 96GB 实例的无卡模式，上述检查对 demo 和 follow 均已通过。其他机器仍需分别核对安装的节点。工作流导入、实卡速度、主体一致性和声音仍须分开验收。组件许可见 [项目说明](../../NOTICE.md)。Powered by Stability AI
