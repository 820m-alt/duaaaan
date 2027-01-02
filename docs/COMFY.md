# 从首图到成片 · MAGI-2 Preview 原生 ComfyUI

[返回首页](../README.md) · [06 雪林 JSON](../source/magi2-studio/examples/stream/06-snow-five.ui.json) · [示例首帧](../source/magi2-studio/frontend/public/snowline.png) · [编码器选择](TEXT_ENCODER.md)

这里讲 **114B Preview、ND 逐层卸载、8-NFE 蒸馏** 的一套固定组合。用同名 MAGI 节点替换其中任一部分，可能导入成功但模型不兼容。请保留现有 ComfyUI，先在独立环境复现。

[直接安装原生画布和三机位](../ops/magi-comfy/) · [复制示例或做自己的四种运镜](../ops/multi-angle/) · [实际成片与日志](../evidence/rtx3090-angles/)

## 一张图怎样流过 12 个节点

```mermaid
flowchart LR
  A["首图 · LoadImage"] --> B["MAGI2TextEncode<br/>27B 与首帧条件"]
  V["Wan2.2 VAE"] --> B
  T["文字描述"] --> B
  M["UNETLoader<br/>主模型"] --> L["StudioPreviewEight<br/>LoRA 与 8 次前向"]
  B --> L
  L -->|guider, sampler, sigmas| S["SamplerCustomAdvanced"]
  N["RandomNoise"] --> S
  D["EmptyMAGI2Latent<br/>宽、高与秒数"] --> S
  S --> I["VAEDecode"]
  V --> I
  S --> U["MAGI2AudioDecode"]
  I --> C["CreateVideo"]
  U --> C
  D -->|fps| C
  C --> O["SaveVideo"]
```

**首次先复用原图。** 下载 `.ui.json` 拖入原生 ComfyUI。API 客户端用 `.api.json` 的 prompt。Studio 快捷台导入 `.studio.json`。将首帧存为对应文件名，放到本次运行的 input 文件夹。标准 Studio 启动时会准备示例图。只想从文字开始，可用 [01 文生](../source/magi2-studio/examples/stream/01-text-draft.ui.json)。

| 图中编号 | 需要检查的值 |
|---|---|
| 1 | UNETLoader，使用 magi2_preview_nvfp4_comfy.safetensors，weight_dtype 保持 default |
| 2、10、21 | MAGI2TextEncode 的 kind 选 prompt，文字编码器选下方 27B。首帧与视频 VAE 分别接 image 和 vae |
| 4 | EmptyMAGI2Latent，896×512、batch_size 1、seconds 5，和节点 2 同宽高。原始 06 目标 5 秒，实际 4.88 秒 |
| 5 | StudioPreviewEight 同时输出 guider、Euler 和 9 个噪声时间点。无需额外的 CFG、负向分支、通用 LoRA 加载器或另一套调度器 |
| 8、9 | RandomNoise 固定 42，SamplerCustomAdvanced 接 5 的三个输出和 4 的联合潜变量 |
| 11、12、13、14 | 同一份采样输出分给视频与音频解码器。CreateVideo 的 fps 接 4，SaveVideo 输出 MP4。直接把 12.5 改成 25 只会让同样的帧快放 |

## 模型放哪里

路径相对于同一个 WEIGHTS_DIR。表中采用十进制 GB。下载前核对仓库、版本、权限及磁盘余量。启动器按路径与内容校验，不要更改文件名来绕过检查。

| 相对路径 | 大小 | 原始发布 |
|---|---:|---|
| `diffusion_models/magi2_preview_nvfp4_comfy.safetensors` | 71.83 GB | [NeuralDreamer 的主模型](https://huggingface.co/NeuralDreamer/MAGI-2-Preview-NVFP4-Comfy/tree/11b90a95d15aeb05242c60d7513a9c83e95f986e/comfyui/diffusion_models) |
| `text_encoders/qwen3.5-27b-magi2-preview-nvfp4.safetensors` | 16.25 GB | [语言塔](https://huggingface.co/NeuralDreamer/MAGI-2-Preview-NVFP4-Comfy/tree/11b90a95d15aeb05242c60d7513a9c83e95f986e/comfyui/text_encoders) |
| `vae/wan2.2_vae.safetensors` | 1.41 GB | [图像条件与视频解码](https://huggingface.co/NeuralDreamer/MAGI-2-Preview-NVFP4-Comfy/tree/11b90a95d15aeb05242c60d7513a9c83e95f986e/comfyui/vae) |
| `vae/stable-audio-open-1_magi2-preview_audio_vae.safetensors` | 4.85 GB | [音频解码](https://huggingface.co/NeuralDreamer/MAGI-2-Preview-NVFP4-Comfy/tree/11b90a95d15aeb05242c60d7513a9c83e95f986e/comfyui/vae) · [单独许可](../source/magi2-studio/licenses/Stability-AI-Community-License.txt) |
| `loras/lora_v2_8nfe.pt` | 197.15 MB | [feifeibear 8-NFE v2](https://huggingface.co/feifeibear/MAGI-2-Preview-Distill-LoRA/tree/e77d6a3b3cc3426ddce2b820b276314430cb5533) |

ND 6e1c64ef 在 2 号节点显示的 `text_encoder_device=cpu` 选项只决定 BF16 文件夹路径的行为。选用本表 NVFP4 时，压缩权重驻留主存，按矩阵交给 GPU，还原后参与运算。[对应源码](https://github.com/neural-dreamer/comfyui-nd-magi2-offload/blob/6e1c64eff17e1cd631332336bbb72b6e6ab1a491/nodes_model.py#L582-L604)

五件共 94,535,630,301 字节。另有可选 BF16 精修器约 13.48 GB，基础图不加载。精确哈希见 [主模型及编码器清单](../source/magi2-studio/resources/models-lite.json) 和 [LoRA 清单](../source/magi2-studio/resources/adapter.json)。

## 有现成 ComfyUI 怎么装

1. 优先采用[首页的独立安装](../README.md#从零安装)，保留原系统和已下载的文件。核心版本为 [ComfyUI a277b5b](https://github.com/Comfy-Org/ComfyUI/tree/a277b5bf213e8a44fa34817b7770b54f86ef4cea)。模型库可以共用，不要让两个下载器同时写同一文件。
2. 运行时需要 [ND 的固定提交](https://github.com/neural-dreamer/comfyui-nd-magi2-offload/tree/6e1c64eff17e1cd631332336bbb72b6e6ab1a491) 以及本项目的 [stream_nodes.py](../source/magi2-studio/tools/stream_nodes.py)。前者提供文字条件、潜变量和音频节点，后者提供专用蒸馏采样。不要与 Colnb83 原版同时注册。只装 ND 不会出现 StudioPreviewEight。
3. [本仓库安装脚本](../source/magi2-studio/scripts/setup_host.sh)还会建立独立的 stream_runtime，用 [CPU 暂存补丁](../source/magi2-studio/tools/prepare_stream.py) 先在内存取出音频解码器。原始 ND 仓保持不变。运行时需设置 MAGI2_FORK_DIR 指向这份运行目录，WEIGHTS_DIR 指向模型根目录，MAGI2_LAYER_OFFLOAD=1、MAGI2_COMFY_EXACT_TIMESTEP=1。Studio 和 Ampere 启动器代为处理。
4. 3090 是 SM 8.6。使用[独立 Ampere 启动器](../ops/stream-ampere/LAUNCH.md)，不要只把普通版工作流尺寸调小。若自定义 ComfyUI 根目录有 extra_model_paths.yaml，先排除同名模型、旧路径与冲突插件。

| 常见问题 | 下一步 |
|---|---|
| 节点显示红色 | 查启动日志是否已注册 3 个 ND 节点和 StudioPreviewEight。00 自检还要 studio_probe.py |
| LoRA 放到别的目录却找不到 | [专用节点](../source/magi2-studio/tools/stream_nodes.py) 先查 Studio 自带资源，再查 WEIGHTS_DIR/loras。只改 ComfyUI 的额外 LoRA 路径不够 |
| 看到 48 GB 档位 | 是 40 GiB 以上设备选用的最高分块档位，真正限制另看 allocator_limit_gib |
| 首帧或输出发黑 | 先确认不是旧版 Pro 低步数图，查看[曝光报告](../evidence/pro-pilot/exposure.json)。分开检查原帧、解码与封装 |
| 原声念出提示词 | 导出无声副本，保留原片。不要把后配音当成原生音轨 |
| 想连续出 30 秒 | 用多个短镜头剪接。[尾帧接镜](../ops/stream-presets/) 保留静态画面，不传递速度和声音，不保证无缝 |

[模型许可及组件来源](../NOTICE.md) · Powered by Stability AI
