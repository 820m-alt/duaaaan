# RTX PRO 6000 Blackwell Server Edition · 96 GB 实卡

[雨夜纸舟](rain-silent.mp4) · [雪林赤狐](fox-silent.mp4) · [07 快捷配方](../../source/magi2-studio/examples/stream/07-rain-five.studio.json) · [07 可编辑 ComfyUI 画布](../../source/magi2-studio/examples/stream/07-rain-five.ui.json)

在 AutoDL 的独立实例通过 OpenSSH 实际运行 MAGI-2 Preview 114B Stream。使用单张 RTX PRO 6000 Blackwell Server Edition，驱动 595.71.05，nvidia-smi 显示 97,887 MiB，SM 12.0，主存上限 120 GiB，数据盘 110 GiB。这里的 96 GB 指 GPU 型号规格。没有测试旧款 Quadro P6000、官方 482B，或 Preview Pro 的 100 步工作流。

## 测量

| 依执行顺序点击查看报告 | 引擎秒数 | 提交到轮询秒数 | 设备峰值 MiB | 样本数 | 主存匿名峰值 MiB | 含缓存峰值 MiB |
|---|---:|---:|---:|---:|---:|---:|
| [06 雪林 · Studio API](studio.json) | 207.486 | 209.259 | 17,155 | 418 | 11,058 | 30,944 |
| [06 雪林 · 原生 API](comfyui.json) | 158.534 | 160.303 | 17,919 | 320 | 16,495 | 36,387 |
| [07 纸舟 · Studio API](rain.json) | 161.878 | 163.717 | 17,777 | 327 | 15,618 | 35,628 |

Studio 1.1.0-rc.4、ComfyUI 0.46.0、PyTorch 2.12.1+cu130、Triton 3.7.1、PyAV 18.1.1，OMP_NUM_THREADS=8。用 CPU 和 GPU 分层加载 NVFP4 和专用 Qwen3.5-27B、Wan2.2 视频 VAE、Stable Audio Open 音频 VAE、8-NFE LoRA。底层采用 Stream 单分支 Euler。所有运行均未设置分配器上限，报告的 allocator_limit_gib 为 null。layer_profile 的 48 GB 是 [ND 最高档参数名](../../source/magi2-studio/tools/nd_profiles.py)，不能将它解读成分配器限制或 48 GB 实卡测试。

同一区域克隆了现有工作环境和已校验数据。初次开机期间数据盘仍在复制，待四个模型名称和长度齐全后重算 SHA-256。复用的四个基础文件共 94,338,479,424 字节，另有内置 LoRA。使用独立空工作区，先通过 NVFP4、224 组适配、13 组图检查和色条测试，真实任务强制禁用 ComfyUI 节点缓存。每份报告的 cached_nodes 均为空。没有重置磁盘页缓存。入口差异、显卡差异与冷热启动均可能影响耗时。设备每 0.5 秒采样，可能遗漏短峰。

[之前的 24 GiB 分配器实验](../stream-96-cap24/)在同一型号但不同的软件和主机状态下运行。[近黑的 Pro 试片](../pro-pilot/)也保留供比较。两者没有混入本表。

## 看样片时注意什么

三支均为内置首帧、896×512、目标 5 秒、61 帧、12.5 fps、实际画面 4.88 秒，H.264 + 44.1 kHz AAC。雪林种子 42，纸舟种子 603。已重新读取三份原始有声文件，核对容器 SHA-256、完整解码、曝光、首中尾帧和音轨。页面两份无声样片通过 FFmpeg 直接移除音轨，视频逐帧解码哈希与各自的 Studio 原片一致。

- 雪林两次都可以看到赤狐向右迈步，前景树枝移过，主体在首中尾帧清晰。未看到明确回头。两份原音都有提示词未要求的人声。
- 纸舟从画面左侧向中间漂移，雨滴和霓虹倒影可见。背景出租车向左离开，与文字要求方向相反。中段船体折角短暂变形，水花局部呈细线状。原音有明显节拍音乐，未满足只保留雨声的要求。
- [雨声剪辑版](https://github.com/820m-alt/duaaaan/releases/download/preview-stream-96gb-v1.0.0/Rain-07-ambience-edit.mp4)保留纸舟原画面，将原声替换为另用 OpenAI Sound 生成的雨夜环境音，调整音量并淡入淡出。画面和替换后音轨均为 4.88 秒。这个剪辑版不计入模型原生音频效果。报告中的音频测量均来自三支未修改的原片。

## 如何使用

1. 按[部署指南](../../docs/LOW_VRAM.md)完成 Stream 的安装、授权核对和模型校验。旧 RC4 的内置清单截止 06。最新源码另带 07。使用旧版时把 07 的 .studio.json 导入快捷台，或者把 .ui.json 拖入原生画布。确认船的首帧是 boat.png，不能改用另一张图后仍称同配方。
2. 以下是本次在 SSH 终端采用的测量顺序，适用于已装好当前 Stream、已有权重的环境。先核实两个队列空闲。不复用已有测量标签。若使用 RC4，将 07 的路径改为实际导入的文件。此次远端从 02 的纸舟配方创建相同的 07 参数，未修改原装工作流。原生 API 的实跑为 06。
3. 在可信环境运行 `./studio status` 检查 ready，随后实际执行。停止服务后另到控制台关机。

```bash
cd /root/magi2-studio
export OMP_NUM_THREADS=8
unset STREAM_LIMIT_GIB STREAM_SAFE
./studio weights --verify
./studio gpu-check
STUDIO_COMFY_CACHE_NONE=1 ./studio start
./studio status
./studio probe --wait
.venv/bin/python tools/benchmark.py examples/stream/06-snow-five.studio.json --require-no-cache --tag fox
.venv/bin/python tools/benchmark.py examples/stream/06-snow-five.studio.json --require-no-cache --native --tag canvas
.venv/bin/python tools/benchmark.py examples/stream/07-rain-five.studio.json --require-no-cache --tag rain
./studio stop
```

Powered by Stability AI · [项目声明与授权](../../NOTICE.md) · [模型及工具来源](../../source/magi2-studio/docs/credits.md)

## 新增实测 · 从最后一帧接拍第二镜

[双镜无声 MP4](fox-pair-silent.mp4) · [第二镜报告](next46.json) · [逐帧检查](boundary.json) · [六套预设与源码](../../ops/stream-presets/) · [取得同版 ZIP](https://github.com/820m-alt/duaaaan/releases/tag/stream-presets-v1.0.0)

2027-01-02 UTC，使用 AutoDL 同一私有环境与本机浏览器的 JupyterLab 终端，从 GitHub 下载已发布 ZIP。压缩包 SHA-256 为 `5b66c9631906e9b308892f0b37587e9aae00da00102fe5b4745822591815d450`。先在无卡模式校验包内文件，原工作区三张内置图内容相同，新增六张画布和一张尾帧，二次预览无待写文件。六套图通过 ComfyUI CPU validate_prompt，此步骤使用虚拟模型列表。正式开机复查四件模型的已验证清单，无缺件，没有重下权重。通过 Studio 色条自检后，独立提交一次 follow/next。此次没有使用第三方 H3 的模型、画布或提示词。

| 接口 | 种子 | 引擎时间 | 提交到轮询完成 | 设备峰值 | 采样数 | 含缓存主存峰值 |
|---|---:|---:|---:|---:|---:|---:|
| Studio API，8-NFE | 46 | 183.942 秒 | 184.835 秒 | 17,235 MiB | 369 | 31,252 MiB |

- 取上方 06 雪林 Studio 无声副本第 61 帧。解码 RGB 与预设 PNG 逐像素相同。用三段动作提示，沿原方向、抬前爪、越过树枝。工作区、显卡、驱动与前三组一致。未用分配器限额。节点缓存记录为空，未清系统页缓存。下载的原片哈希已核实，报告只删去任务文件路径。
- 896×512、12.5 fps。第二镜 H.264 画面 61 帧、4.88 秒，AAC 44.1 kHz、4.899 秒，音画均可解码。约 0.5 秒可见抬爪，约 1.5 秒落地，随后继续右行。未看到清晰的跨枝动作。**原声出现朗读提示词的中文人声**，不适合作为环境底声。公开样片只留画面。
- 无声快剪共 122 帧，9.76 秒。视频包与解码帧均和两段原片逐一相同。4.88 秒处，狐狸朝向、树木和光线大体延续，接缝附近短暂减速。按 FFmpeg gray8 解码，各对邻帧绝对差的全画面均值在接缝为 2.2149（0–255 标度），两镜各自的中位数为 10.7986 和 5.4691。这个指标只描述亮度变化，不证明动作和身份无缝延续。
- 此次是在已有私有环境安装增量包。不能代表公开镜像开机验收、其余全部模板跑通或三卡合算。其他真实卡仍请对照各自报告。

### 复现

先按 [安装说明](../../ops/stream-presets/INSTALL.md) 执行，明确指向当前 Stream 工作区。在 Studio 程序目录设置 PACK 为解压后的绝对路径。仅在空闲时以禁用缓存模式启动。若已运行，先检查两个队列并避免重复启动。每次测量使用新标签，命令会产生真实 GPU 费用。

```bash
STUDIO_COMFY_CACHE_NONE=1 ./studio start
./studio probe --wait
.venv/bin/python tools/benchmark.py "$PACK/follow/next-s02-v1.studio.json" --require-no-cache --tag next46
```

把第二镜原片保存到本机为 second.mp4，在仓库根目录运行下列命令。输出须使用未占用的文件名。原始生成不保证逐像素复现，拼接工具单独检查拼接前后的视频包和解码帧。

```bash
python3 ops/shot-lanes/assemble.py -o my-cut.mp4 evidence/rtxpro6000-stream/fox-silent.mp4 second.mp4
```
