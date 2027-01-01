# 依赖、模型与授权

本项目是独立社区集成，所有上游名称用于标明兼容性。启动程序、服务端、创作界面、工作流和文档随包提供。模型权重从各自来源另行获取。请在使用前阅读对应来源和条款。此处不代表上游对本镜像作出认证或担保。

## 已选版本

| 组件 | 锁定来源 | 用途 |
|---|---|---|
| ComfyUI 0.46.0 | [a277b5bf](https://github.com/Comfy-Org/ComfyUI/tree/a277b5bf213e8a44fa34817b7770b54f86ef4cea) | 原生界面、采样、工作队列和视频封装，保留 GPL 源码与许可证 |
| Pro 节点 | [Colnb83 / dc3b7458](https://github.com/Colnb83/comfyui-magi2-native/tree/dc3b74587ba03c28463e80ae0ef18a70d7445ba6) | 原生 MAGI-2 Preview 适配及内置兼容实现 |
| Lite 节点 | [neural-dreamer / 6e1c64ef](https://github.com/neural-dreamer/comfyui-nd-magi2-offload/tree/6e1c64eff17e1cd631332336bbb72b6e6ab1a491) | 分层加载、量化文本编码器及可调目标时长 |
| 官方 Preview 源码 | [SandAI-org / f68a0f9b](https://github.com/SandAI-org/MAGI-2-preview/tree/f68a0f9bbccbea56e0177a9bd912abc3b18ffe61) | 114B Preview 参考实现，Apache 2.0 |
| Pro 主模型与可选精修 | [colinb83 / adf7f8be](https://huggingface.co/colinb83/MAGI-2-preview-NVFP4/tree/adf7f8bee06777687fe63f33b40f98179e11b5d1/comfyui) | ComfyUI 单文件版。NVFP4 指专家权重的存储精度 |
| Pro 编码器与 VAE | [sand-ai / 2dea51b6](https://huggingface.co/sand-ai/MAGI-2-preview/tree/2dea51b64db47ee5b4402d36fd90829a0c58913b) | Qwen3.5-27B 文本编码器、Wan2.2 VAE 和 Stable Audio Open |
| Lite 模型 | [NeuralDreamer / 11b90a95](https://huggingface.co/NeuralDreamer/MAGI-2-Preview-NVFP4-Comfy/tree/11b90a95d15aeb05242c60d7513a9c83e95f986e/comfyui) | 量化 Qwen、两种 VAE、同源主模型和可选精修，具体来源见模型卡 |

每个文件的来源、修订、长度、SHA-256 均在 [Pro 清单](../resources/models.json) 或 [Lite 清单](../resources/models-lite.json)。国内路线对部分文件使用 [ModelScope 原仓](https://www.modelscope.cn/models/sand-ai/MAGI-2-preview) 的相同字节，另有 [HF Mirror](https://hf-mirror.com/) 路线。官方站直连用 `--source hf`。镜像站可能看见请求 IP 和文件名。任何下载端点的结果必须满足固定校验值。

## 音频组件

**Powered by Stability AI**

[Stable Audio Open 1.0](https://huggingface.co/stabilityai/stable-audio-open-1.0) 使用独立的 [Stability AI Community License](https://stability.ai/community-license-agreement)。随附 [协议副本](../licenses/Stability-AI-Community-License.txt) 与 [NOTICE](../NOTICE)。商业使用和产品发布请对照 [Stability AI 许可说明](https://stability.ai/license) 确认登记、营收条件、归属标识和适用范围。本工具不会代你申请商业许可、注册、开通计费或添加激励项目。

## 其他说明

- 上游原生节点和上游示例沿用 Apache 2.0，参阅 [许可证](../licenses/Apache-2.0.txt) 和 [ND 署名](../licenses/ND-NOTICE.txt)。改编示例更新了节点布局、中文标题、文件名、首帧、分辨率、种子、参数和内存释放顺序。
- ComfyUI 上游代码与 [GPL 许可证](../licenses/ComfyUI-GPL.txt) 保留在对应目录中。Studio 通过本地 HTTP 和 WebSocket 与独立进程交互。
- 前端依赖包含 React、React Flow、Lucide、Zustand 等，详见 [前端许可汇总](../licenses/frontend-notices.txt)。静帧素材使用 OpenAI 图像生成，视频仅在明确标注时作为推理示例。不公开其他用户上传的素材。
- 482B 正式版适用 [MAGI Model Community License Agreement](https://github.com/SandAI-org/MAGI-2/blob/main/LICENSE)。其中的商业、托管及再分发限制与 Preview 不同。本发布包只附独立操作说明，不分发正式版权重或源代码。

## 可选 Stream 蒸馏

[feifeibear 的实验版适配器](https://huggingface.co/feifeibear/MAGI-2-Preview-Distill-LoRA/tree/e77d6a3b3cc3426ddce2b820b276314430cb5533) 适用 Apache 2.0。原始版权与变更记录见 [说明](../licenses/Distill-NOTICE.txt)。本项目编写独立的 ComfyUI 8-NFE 采样和 LoRA 适配节点，使用相同时间点，按照原始分组广播规则展开 8 个投影。在单独副本中调整音频参数载入设备。基础模型、适配器、引擎和用户内容继续适用各自许可。Stream 与 INT8 ConvRot 以及 GPTQ INT4 采用不同路径。

## INT8 与离线源码

- [HiddenSwitch 0.50.0.4](https://github.com/hiddenswitch/forks-pip-and-uv-installable-ComfyUI/tree/bbd354d4a59212c8a725d03437cf9ea38a0f390e) 通过本机 HTTP 与 WebSocket 接入独立进程。原生图、编译器和图适配的来源及改动见 [INT8 声明](../licenses/INT8-NOTICE.txt) 和 [GPL 许可](../licenses/ComfyUI-GPL.txt)。
- [appmana 主模型、VAE 与精修](https://huggingface.co/appmana/MAGI-2-preview-int8/tree/14bd09837669a3921cb4c7d530ab5c20085d4097) 和 [appmana 文字编码器](https://huggingface.co/appmana/Qwen3.5-27B-int8/tree/a266f9737edfef5faf6bcac207b5ae3a27406ec9) 分别附 [主模型许可](../licenses/MAGI2-Preview-INT8-LICENSE.txt) 与 [编码器许可](../licenses/Qwen35-INT8-LICENSE.txt)。用于离线结构验证的模型索引只含张量命名与分片信息。音频检查点仍按上述 Stability AI Community License 使用。
- [固定提交包](../vendor/README.md) 只收录对应提交、源码树及原有公开资源。每个组件检出后可在仓库内找到原始许可。工作流格式与下载逻辑见 [INT8 指南](int8.md)。不同格式的 4 位浮点、整数和混合量化需要使用各自的加载器。

## Compact 解码器

[Preview FITQ](https://huggingface.co/IHaBiS/MAGI-2-preview-FITQ/tree/501f73582229c7af2afb81d36cc30b791303a3a2) 的模型与 [通用 FITQ 节点项目](https://github.com/IHaBiS02/ComfyUI-FITQ/tree/95edf93c6fabf33ed35f10fdfb5ef141dcad0359) 分别提供。Studio 仅将通用解码计算、CUDA 加载器及内核置于专用命名空间，保留 [许可](../extensions/preview_fitq/fitq_comfy/LICENSE) 和 [作者声明](../extensions/preview_fitq/fitq_comfy/NOTICE)。另行编写 Preview 专用型号、布局检查、分层加载与可选反变换逻辑。已移除同名公共导出和编码器。没有复用其他版本的模型架构。各配套文件许可与 Lite 一致，详见 [Compact 指南](fitq.md)。

量化文字编码器的本地词表与配置来源见 [Qwen NVFP4 署名](../licenses/Qwen35-tokenizer-NOTICE.txt)。相关文件保留在 ND 固定提交的源码中。
