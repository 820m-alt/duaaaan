# INT8 ConvRot · 单独的 Preview 引擎

这个版本提供与其他 Studio 相同的快捷创作、节点画布、任务队列、历史记录、原生 ComfyUI 和 HTTP 接口。推理改由 [HiddenSwitch 的可安装 ComfyUI 分支](https://github.com/hiddenswitch/forks-pip-and-uv-installable-ComfyUI/tree/bbd354d4a59212c8a725d03437cf9ea38a0f390e) 0.50.0.4 处理。使用 [appmana 的 MAGI-2 Preview INT8 ConvRot](https://huggingface.co/appmana/MAGI-2-preview-int8/tree/14bd09837669a3921cb4c7d530ab5c20085d4097)、[Qwen3.5 27B INT8](https://huggingface.co/appmana/Qwen3.5-27B-int8/tree/a266f9737edfef5faf6bcac207b5ae3a27406ec9) 和 [独立音频检查点](https://huggingface.co/Comfy-Org/stable-audio-open-1.0/tree/3eb100708b423cf59fc5bf2a152f5cc1e7718062)。

可选的 [INT4 逐头解码模式](int4.md) 通过独立子命令激活，使用不同的工作区和访问码。默认启动的 INT8 版不加载该实验插件。

## 选机与目标

- 建议先用 80–96GB 级 NVIDIA 单卡、120GB 以上主存和高性能 SSD，在受控条件下测一次短片。目标是兼容 INT8 格式及在主机、磁盘与 GPU 之间分配内存。基础模型的三个分片共有约 115.55 GB，8 位权重依旧需要卸载和分块。仅根据标称显存不能判断能否完成长视频。
- 推荐数据盘总量 180 GB 以上，系统盘建议 30 GB 或更大。磁盘余量还要容纳出片和临时文件。首次可在无卡模式下载。主机无 GPU 时管理页可工作，生成按钮会要求检查环境。
- 适用 Linux x86-64、Python 3.12、PyTorch 2.12.1+cu130 和 TorchVision 0.27.1+cu130。CUDA 13 运行环境要求主机驱动匹配。留意分支本身所需依赖较多，首次部署需预留安装时间与网络流量。

| 目标 | 命令 | 磁盘内容 | 文件数 |
|---|---|---:|---:|
| 文生视频 | `./studio weights --only text` | 148.76 GB | 7 |
| 文生与首帧图生 | `./studio weights` | 151.58 GB | 8 |
| 完整含精修 | `./studio weights --refiner` | 158.38 GB | 9 |

三个档位共用已有文件。选择「基础模型」会为仅文生目录补齐约 2.82 GB 的 Wan 参考编码器。精修另加约 6.80 GB。未勾选精修时只运行基础阶段。完整的文件路径、字节数、修订和校验记录见 [文件清单](../resources/models-int8.json)。

## 安装与首次启动

从专用镜像创建的实例跳过第一条安装命令。源码安装需先按 [SSH 部署](commands-checklist.md) 上传并解压到干净目录。

```bash
cd /root/magi2-studio
./studio setup int8
cat edition.txt
./studio weights --plan --only text
./studio validate
```

预期版本为 `int8`，计划显示 7 个文件及已存在的未校验项。结构检查使用临时文件名和真实的模型索引，验证器逐一校验 13 种组合和 6 个原生 UI 图。验证需要导入 Torch，在 2 GB 内存的无卡实例上可以留到 GPU 开机再做。

阅读每个模型的 [许可说明](credits.md)，再按需要执行以下命令。

```bash
./studio weights --only text --source cn
./studio weights --plan --only text
```

预期文生缺失项变成空列表。中断后重复原命令，已完成的分段保留。已有目录使用 `./studio weights --reuse /已有模型目录 --only text --verify`，会验证并建立链接。容器和服务运行时都要能访问链接目标。使用官方 HF 可把 `cn` 换成 `hf`。

```bash
cd /root/magi2-studio
./studio gpu-check
./studio start
./studio status
./studio probe --wait
./studio key
```

首条检查真实 GPU 的有符号 INT8 矩阵乘法及模型模块导入。服务启动后需要等待引擎完成注册。自检成功应写入 320×180、25 帧、2 秒、H.264 加静音 AAC 的色条。自检与完整推理分别记录。

按 [连接助手](connect.html) 或 [SSH 转发](commands-checklist.md) 访问 6006。输入访问码后直接进入快捷创作。点击顶部 ComfyUI，按 W 选择个人「MAGI-2 Studio」文件夹的 00–05 号流程。与其他 Studio 版本一样，8188 只在环回地址监听。

## 第一个实际任务

```bash
./studio run --prompt '清晨，赤狐在积雪上停步，树枝轻轻摇动。微风，细碎的雪声，无音乐。' --preset draft --seconds 2 --steps 8 --seed 42 --wait
./studio history
```

预期经过排队、编码、采样、解码、封装和媒体检查。成片在数据盘 `output/Studio` 中。任务失败时先查看实例的 `logs/comfy.log` 和任务卡上的报错。要按已测试的参数结构提交 API，可直接使用 [文生请求体](../examples/int8/01-text-draft.studio.json)、[图生请求体](../examples/int8/02-image-draft.studio.json) 或 [完整原生图](../examples/int8/01-text-draft.ui.json)。示例调用使用实例终端中的专属访问码，仅在自己的机器操作。

```bash
curl -fsS http://127.0.0.1:6006/api/tasks \
  -H "Authorization: Bearer $(./studio key)" \
  -H "Content-Type: application/json" \
  --data-binary @examples/int8/01-text-draft.studio.json
```

返回 HTTP 202、`task_id` 和 `prompt_id`。用 `./studio wait TASK_ID` 继续跟踪。实际耗时依硬件和内存压力而变。时间步长为 0.5 秒，目标长度 1–10 秒。视频采用潜变量时间压缩。以常见目标片长为例，2 秒基础档约 2.00 秒，5 秒约 4.88 秒，10 秒约 10.00 秒。精修时约为 1.96、4.84 和 9.96 秒。音轨与视频的长度可能略有不同。

## 与其他版区分

- 主模型由 UNETLoader 选择 `magi2_preview_int8_convrot.safetensors.index.json`。索引与三个 .safetensors 分片需要在同一个 diffusion_models 目录。
- 文本编码器为 CLIPLoader 的 magi2 类型，首帧使用 Magi2ImageToVideo。视频解码使用 Turbo VAE，音频用 CheckpointLoaderSimple 的第三个输出接入 VAEDecodeAudio。视频与音频的引导独立设置。基础和精修分别为 12.5 与 25 帧每秒。
- 独立分支的 requests、Pydantic 与 Transformers 版本不同。服务程序和 ComfyUI 运行在独立的 Python 环境。请保留 `resources/int8-cu130.txt` 指定的环境，不要安装 ND 或 Colnb83 同名节点。
- 默认仅启用单卡，使用 `--guess-settings` 并限制主机锁页内存。资源不足时，两边队列空闲后用 `./studio stop` 正常停止，再执行 `INT8_SAFE=1 ./studio start` 尝试无锁页内存和无缓存模式。此选项可能变慢。
- 数据盘下的 `engine-int8/custom_nodes` 专属于本应用，只保留通道自检节点。外部插件请使用其他独立环境。与独立下载的 `Preview-INT8/int8` 命令包不要同时启动。那个包直接启动原生 8198 端口，Studio 的完整产品入口固定从 6006 进入。

[运行与排查](faq.md) · [后端与鉴权](api-usage.md) · [验证记录](verification.md)
