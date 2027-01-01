# MAGI-2 Preview 114B · INT8 ConvRot 独立工作流

**用途**　用 HiddenSwitch 的可安装 ComfyUI 分支运行 appmana 的 Preview INT8 ConvRot 权重。提供原生画布和 HTTP 请求体。模型需另下，未包含在本包。这里不加载 482B 正式版，也不使用旧的 ND 或 NVFP4 节点。

**验证范围**　在独立 ARM64 CPU 环境安装了指定分支，实际启动服务，读到原生节点，运行免权重自检并取回音画潜变量。五套 UI 均可由该分支转换回匹配的 API 图。完整模型尚未下载，未做 NVIDIA GPU 出片、浏览器交互或 8GB 显存验收。详见 [验证记录](VERIFICATION.md)。

## 1　选择硬盘和显卡

| 准备范围 | 命令档位 | 文件数 | 精确字节 | 十进制大小 |
|---|---|---:|---:|---:|
| 文生视频，含 1 秒载入测试 | text | 7 | 148,760,249,498 | 148.76 GB |
| 另加首帧图生 | image | 8 | 151,579,029,723 | 151.58 GB |
| 再加视频精修 | refiner | 9 | 158,376,365,402 | 158.38 GB |

后一个档位包含前一个档位的文件。完整模型约 147.50 GiB。磁盘还要容纳软件、下载缓存与输出，建议模型数据盘至少留出 190 GB，可写安装区另预留 25 GB 以上。若安装与数据共盘，建议至少 220 GB 可用空间。按实际安装与存储开销调整。用已挂载的持久盘可减少重复下载。

主模型三片合计约 115.55 GB，单张 96GB 显卡也需卸载或并行。8GB 显卡没有本包实测保证，内存不足会导致频繁读盘。减少步数主要减少运算次数，权重大小不会变。切勿把 1 秒、2 步自测当成画质预设。需要普通用户开箱即用时，优先选择已在目标显卡实测的版本。

## 2　隔离安装

以下命令在 Linux x86-64 的干净目录中执行，需 Git、Bash、Python 3.12、[uv](https://docs.astral.sh/uv/getting-started/installation/) 和支持 CUDA 13.0 的 NVIDIA 驱动。请先进入本说明所在目录。不要把本包放入已有 ComfyUI 的 custom_nodes。请为每种环境单独解压一个目录。

```bash
chmod +x ./int8
export INT8_HOME=/root/autodl-tmp/magi2-int8
export INT8_PORT=8198
mkdir -p "$INT8_HOME"
df -h . "$INT8_HOME"
nvidia-smi
uv --version
./int8 plan text
```

预期看到目标 GPU、可用空间与 7 项模型文件。普通 Linux 主机可把 INT8_HOME 改成任意独立持久目录。每次进入新终端要沿用相同的 INT8_HOME 和 INT8_PORT。若不设置，默认数据目录为本包下的 runtime，默认端口 8198。

```bash
./int8 setup 2.14.1
./int8 env
./int8 inspect
```

安装器固定来源为 [HiddenSwitch ComfyUI 0.50.0.4](https://github.com/hiddenswitch/forks-pip-and-uv-installable-ComfyUI/tree/bbd354d4a59212c8a725d03437cf9ea38a0f390e)，使用独立的 .venv，并运行 uv pip check。预期打印 Torch 2.14.1+cu130、TorchVision 0.29.1+cu130、PyAV 18.1.1 和设备名。此组合参考上游 [NVIDIA CI 配置](https://github.com/hiddenswitch/forks-pip-and-uv-installable-ComfyUI/blob/bbd354d4a59212c8a725d03437cf9ea38a0f390e/docs/compatibility.md)，上游 CI 为 Windows，不是 Linux GPU 实测。若要对照已有 2.12.1 环境，可在另一份干净目录执行 `./int8 setup 2.12.1`，配套 TorchVision 0.27.1+cu130。两个版本都已做 Linux Python 3.12 x86-64 的依赖解析。源码声明 Python ≥3.10，未给出针对 MAGI 的硬性 Torch 下限。不要据此假设其他 Torch 组合一定可用。

inspect 调用内置图生精修模板的 dry-run。它列的是 6 项引用，其中一项是含 3 个分片的索引。即使缺文件也可能正常退出。完成性以 verify 为准。ComfyUI 输出里偶尔把 text_encoders 显示成 clip，两者在此分支映射到同一种模型类型。

## 3　先做免权重自检

```bash
./int8 serve-cpu
```

等控制台输出 Server ready，另开一个远端终端并沿用上文的目录和环境变量。

```bash
./int8 send probe --submit
```

拿到 prompt_id 后查询，按实际返回替换下面的 ID。

```bash
curl -fsS http://127.0.0.1:8198/api/history/PROMPT_ID
ls -lh "$INT8_HOME/output/int8-test/"
```

若 history 尚为空，几秒后再查。预期 completed 为 true，并出现视频、音频各一份 .latent。该测试只验证真实的空潜变量节点、音画分离、队列及写盘，不会产生 MP4。按 Ctrl+C 停止这次 CPU 服务。若在云主机测试，停止进程并不会停止实例计费。

## 4　选择性下载和校验

请先阅读 [许可说明](#许可与来源)。只有 fetch 命令会下载模型。它不携带用户令牌，逐文件核对 SHA-256 后才启用，遇到不匹配的已有文件会停止并保留原件。以下以文生档为例，按需把 text 换为 image 或 refiner。

```bash
./int8 plan text
./int8 fetch text
./int8 verify text
```

下载中断后可重跑同一条 fetch，保留当前模型缓存。verify 会重新读取大文件做全量校验。预期输出每个文件的 SHA-256 OK，最后通过索引检查。手动拷贝时按 [models-int8.json](models-int8.json) 的 path 放置，基准目录为 INT8_HOME/models。不要把三个分片放在不同的目录。

| 模块 | 文件位置（相对 models） |
|---|---|
| 主模型 | diffusion_models/magi2_preview_int8_convrot.safetensors.index.json |
| 同目录必需的分片 | magi2_preview_int8_convrot-00001-of-00003.safetensors，以及 00002、00003 |
| 文本编码器 | text_encoders/qwen3.5_27b_int8_convrot.safetensors |
| 视频解码器 | vae/magi2_turbo_vae.safetensors |
| 音频检查点 | checkpoints/stable-audio-open-1.0.safetensors |
| 首帧编码器 | vae/magi2_wan2.2_vae_fp32.safetensors |
| 精修 | diffusion_models/magi2_refiner_int8_convrot.safetensors |

主模型加载器请选择完整的 .index.json 文件。文字编码器使用 CLIPLoader 的 magi2 类型。音频检查点由 CheckpointLoaderSimple 的第三个输出接至 VAEDecodeAudio，不能把它误放到 vae 或改用 ND 节点。

## 5　GPU 启动和原生画布

```bash
./int8 serve
```

预期在 127.0.0.1:8198 启动。服务禁用自定义节点和自动获取已知模型。无需启动 NVFP4 Studio，两个应用也不会共享任务。不要同时在同一张显卡运行大型模型。需从客户端访问时，在自己的电脑执行以下命令，将 PORT 与 HOST 换成平台提供的实际 SSH 端口和主机名。

```bash
ssh -N -L 127.0.0.1:8198:127.0.0.1:8198 -p PORT root@HOST
```

浏览器打开 [本地原生画布](http://127.0.0.1:8198)，将 workflows 中的 .ui.json 拖入画布，或从“打开工作流”选择文件。图生时请在 LoadImage 节点选择自己有权使用的图片。首次载入建议先做免权重测试，再确认模型文件齐全。此服务未加多用户鉴权，请保持回环监听。

| 工作流 | 输入与输出 |
|---|---|
| 00-latent-only | 无需权重，生成两个 .latent 自检文件 |
| 00-load-check | **需要文生档完整权重**。256×160，目标 1 秒，2 步，仅测试加载及工作链路 |
| 01-text | 文字描述，896×512，目标 10 秒，100 步，12.5fps |
| 02-image | 首帧加描述，896×512，100 步，跳过精修 |
| 03-image-refiner | 首帧加描述，先 100 步预览，再 5 步精修到 1920×1088，25fps |

有声工作流中的音轨取自预览阶段。时间长度以模型帧数和输出文件为准。图生时应同时调整节点 5 和 7 的预览尺寸。精修另用 31 号节点设置输出尺寸。默认使用 42 作为预览种子，43 作为精修种子。上游有 [分布式文档](https://github.com/hiddenswitch/forks-pip-and-uv-installable-ComfyUI/blob/bbd354d4a59212c8a725d03437cf9ea38a0f390e/docs/distributed.md)，本包的启动封装只面向单实例，未验证多机和并行加速。

## 6　命令行和 API

保持 GPU 服务运行。在第二个远端终端中运行以下示例。不传 --submit 只会打印请求 JSON，不消耗推理资源。下面的正式命令各自会提交一次生成，请按需选用。

```bash
./int8 send text --prompt '雨后的红纸船漂在水上，镜头缓慢前移，听见雨声。' --seed 23
./int8 send check --submit
./int8 send text --prompt '雪松林中一只赤狐回头，脚步声逐渐停下。' --seed 42 --submit
```

图生要先准备首帧。下方将本机已有示例图放在当前实例的 input 目录，替换路径后使用。

```bash
cp /path/to/your-frame.png "$INT8_HOME/input/reference.png"
./int8 send image --image reference.png --prompt '主体轻轻转动，远处树叶发出微弱的沙沙声。' --submit
```

API 版文件含一层 prompt，可直接作为 POST /api/prompt 的请求体。先查状态，再决定是否另行提交。

```bash
curl -fsS http://127.0.0.1:8198/api/system_stats
curl -fsS -H 'Content-Type: application/json' --data-binary @workflows/01-text.api.json http://127.0.0.1:8198/api/prompt
curl -fsS http://127.0.0.1:8198/api/history/PROMPT_ID
```

若连接超时，用已打印的 prompt_id 查询原任务，不要连续重复提交。成片默认写入 INT8_HOME/output/video/INT8。图生提示词在节点 5 的 prompt 字段，文生在节点 5 的 text 字段。原生接口和 Studio 的 /api/tasks 不通用。

## 许可与来源

**音频组件 · Powered by Stability AI**

- ComfyUI 分支采用 [GPL-3.0-or-later](licenses/GPL-3.0.txt)。请参阅 [来源与修改说明](NOTICE)、[上游工作流文档](https://github.com/hiddenswitch/forks-pip-and-uv-installable-ComfyUI/blob/bbd354d4a59212c8a725d03437cf9ea38a0f390e/docs/magi2.md)。安装命令下载固定提交的源代码。
- [Sand AI MAGI-2 Preview](https://huggingface.co/sand-ai/MAGI-2-preview)、[appmana 量化模型](https://huggingface.co/appmana/MAGI-2-preview-int8/tree/14bd09837669a3921cb4c7d530ab5c20085d4097) 和 [Qwen INT8](https://huggingface.co/appmana/Qwen3.5-27B-int8/tree/a266f9737edfef5faf6bcac207b5ae3a27406ec9) 的模型卡使用 Apache 2.0。两份转换模型许可证均保留在 licenses/。
- [Stable Audio Open](https://huggingface.co/Comfy-Org/stable-audio-open-1.0/tree/3eb100708b423cf59fc5bf2a152f5cc1e7718062) 使用独立的 [社区许可](licenses/Stable-Audio-Open-LICENSE.md)。其仓库历史名称带 _repackaged。商用前请核对[当前许可](https://stability.ai/community-license-agreement)中的注册、收入门槛、分发与展示要求。不要将整套工具笼统标注为 Apache 2.0。
- 该方案是独立的 INT8 分支演示包，没有接手、启用或声明任何平台的托管工作流服务。
