# 27B 放在哪里，能不能换小模型？

先在 [06 执行图](../source/magi2-studio/examples/stream/06-snow-five.api.json) 找到 2 号节点。这里加载的是与 MAGI-2 Preview 配套的 **Qwen3.5-27B 文字编码器**。它交给视频模型的是一组向量。外部对话模型只负责把分镜整理成文字，二者可以同时存在。

## 名字里相同的数字，做的事不同

| 名称 | 作用 | 在本工作流中的位置 |
|---|---|---|
| [MAGI-2 Preview](https://github.com/SandAI-org/MAGI-2-preview) | 114B 总参数，约 6B 在每个 token 上激活 | 视频与音频联合生成主模型。没有将它裁成 6B |
| [Qwen3.5-27B](https://huggingface.co/Qwen/Qwen3.5-27B/blob/main/config.json) | 64 层，隐藏宽度 5120 | 文字条件。用的是[已合并的 NVFP4 语言塔](https://huggingface.co/NeuralDreamer/MAGI-2-Preview-NVFP4-Comfy) |
| [正式 MAGI-2](https://github.com/SandAI-org/MAGI-2) | 482B 总参数，每 token 约 27B 激活 | 另一套主模型、条件与授权。不是把 114B 版的编码器换成 27B 就能得到 |
| 8B、72B 对话模型 | 可能用来起草分镜，输出自然语言 | 按服务实际能力接入。这里没有证明 72B 可直接在 3090 上运行，也没有将其作为扩散模型 |
| 7B 视觉语言编码器 | 处理图片编辑条件 | 可选的 Qwen Image Edit 2509 换视角流程。新首图确定后即可释放它，随后才用三呆生成视频 |

## 为什么不能随便把文件换成 8B

[官方配置](https://github.com/SandAI-org/MAGI-2-preview/blob/main/configs/magi2_preview.json)要求文本输入宽度为 5120。[官方编码器](https://github.com/SandAI-org/MAGI-2-preview/blob/main/inference/model/qwen35.py)有专用的提示词整理和中文分词逻辑。[ND 的加载代码](https://github.com/neural-dreamer/comfyui-nd-magi2-offload/blob/6e1c64eff17e1cd631332336bbb72b6e6ab1a491/nodes_model.py)使用 skip_layer=2，在 64 层骨干上读取 hidden_states[-3]，对应第 62 个块输出、最终归一化之前的特征。

| 备选 | 层数 / 宽度 | 直接换入结果 |
|---|---|---|
| [Qwen3.5-4B](https://huggingface.co/Qwen/Qwen3.5-4B/blob/main/config.json) | 32 / 2560 | 层数和宽度不匹配 |
| [Qwen3.5-9B](https://huggingface.co/Qwen/Qwen3.5-9B/blob/main/config.json) | 32 / 4096 | 层数和宽度不匹配 |
| [Qwen3-8B](https://huggingface.co/Qwen/Qwen3-8B/blob/main/config.json) | 36 / 4096 | 可改写文字，不能直接对接 5120 维条件 |
| [Qwen3-14B](https://huggingface.co/Qwen/Qwen3-14B/blob/main/config.json) | 40 / 5120 | 即使宽度相同，层级、架构与训练分布仍不同 |

要替换编码器，需要针对该版视频模型训练或验证的特征映射和匹配的节点。只加一个线性层、改文件名、填充零值或修改 clip skip 没有提供这种证据。不要把其他模型家族的投影文件套到 MAGI-2。

## 第 62 层返回的实测结果

在同一张 RTX 3090 24 GB 的两份隔离副本上，原版计算 64 层再取目标特征，实验版只执行前 62 层并关闭隐层历史与 KV 缓存。6、53、515 个 token 三个输入的 5120 维特征均通过完整 SHA-256 对照。长输入的编码中位数从 4.2350 秒变为 3.8653 秒，PyTorch 分配峰值从 3181.9 降至 2866.9 MiB。只测三条文字，编码耗时在整片中占比很小。文件仍是 16.25 GB，默认入口保留 64 层。[实验原理与复验命令](../ops/qwen-62/) · [视频和诊断](../evidence/rtx3090-angles/)

## 现在有哪些可用的节省办法

| 方法 | 硬盘与运行方式 | 验证范围 |
|---|---|---|
| [Preview 原版分片](https://huggingface.co/sand-ai/MAGI-2-preview/tree/main/text_encoder) | 约 55.6 GB 的原始编码器文件 | 供兼容的官方或原生分支使用 |
| [ND NVFP4](https://github.com/neural-dreamer/comfyui-nd-magi2-offload/blob/6e1c64eff17e1cd631332336bbb72b6e6ab1a491/nvfp4_qwen.py) | 本包单文件 16,245,589,888 字节。压缩矩阵在主存，GPU 逐矩阵反量化。跳过视觉塔、语言输出头和 MTP | 本项目的 3090、4090、5090 等实测路径。NVFP4 权重不等于设备执行原生 FP4 矩阵乘法 |
| [AppMana INT8 ConvRot](https://huggingface.co/appmana/Qwen3.5-27B-int8) | 约 27.93 GB，走独立的 HiddenSwitch 环境 | 不是当前 ND 画布可直接切换的下拉选项。见 [INT8 分支](../source/magi2-studio/docs/int8.md) |
| [ND24 的 target 与 mmap](../source/magi2-studio/tools/prepare_nd24.py) | target 用前向钩子只留目标特征，但仍运行后两层。mmap 改变权重读取与内存占用 | 作用于专用兼容副本，不是所有 ND 版本的通用开关 |
| [低主存 SSD 读取方案](https://github.com/Colnb83/MAGI-2-preview-lowmem/blob/main/docs/SINGLE_GPU.md#text-encoder-memory-options) | 兼容分支在 CPU 逐层读取原版 BF16，达到目标层即停止，可缓存已编码的提示词 | 独立上游实现。其选项不能直接加到当前 NVFP4 版就生效 |
| [G16 INT4](../research/Preview-INT4/) | 将 Preview 的部分专家权重另行压缩，运行时 CPU 逐头还原到 INT8 | 这是主干专家存储实验，和 27B 编码器无关。不是原生 INT4 推理实测 |

**减少运算、移除模块和量化是不同改动。** 只取第 62 层输出的思路不会把 27B 变成 8B。也不能据此把 71.83 GB 主模型删去三分之二。采样时的专家选择会随输入变化，单次只激活一部分参数不代表其他专家永远用不到。

## 8B / 72B 怎样接入

[3090 上实测的分镜接口](../evidence/director/3090/)使用本机 18835 端口。下面用 8080 示范，两个窗口必须填写同一服务端口。

不需要额外的聊天模型也能开始，直接在 2 号节点输入中文即可。要用文案助手，先在自己控制的推理服务上加载模型。下例中的 Qwen3-8B 是模型 ID 示例，请填实际服务返回的名称。只传文字，不会替换 MAGI2TextEncode 的文件。

```bash
cd source/magi2-studio
STUDIO_DIRECTOR_ENDPOINT=http://127.0.0.1:8080/v1 \
STUDIO_DIRECTOR_MODEL=Qwen3-8B ./studio start
```

在快捷台主动选择改写，确认动作方向、镜头和声音，再把文字用于 3090 的独立工作区。只有一张 24 GB 卡时，可先在别处生成文字，或让同机助手卸载后再启动视频推理。72B 如果已有合适服务，同样只取文本。没有对应硬件、服务和实测时不要标为支持。也可手动粘贴来自本地对话工具的文本，不需要把服务暴露在网络上。

[分镜助手实测](../evidence/director/README.md)包含小模型改写失败的对照。早先在 16 GiB 主机上的 8B 预载曾因内存压力停止。随后在 RTX 3090 上跑通 Qwen3-8B Q4_K_M，五次文字改写全部由模型返回，中位数 1.039 秒，整卡采样最高 5860 MiB，未含加载时间。一条茶壶测试漏了“无配乐”。[测试记录和示例](../evidence/director/3090/)。未验证用 8B 或 72B 直接替换视频条件编码器。
