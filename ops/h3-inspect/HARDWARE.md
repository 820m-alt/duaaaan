# MiniMax H3 单卡本地部署

**先在一张卡上跑通首帧短片。** 使用本包的 [I2V 画布](templates/video_minimax_h3_i2v.json)，保留剪枝 INT8 主模型和默认注意力，先关闭上下文窗口及潜空间升频，复现实测使用对应 Turbo。对照时单独关 Turbo。确认主体、动作和声音后，再逐项测试加速。下表为部署起点。实测数据请查相应型号的报告，不能推断最低显存。

[四张卡的原生工作流实测](evidence/README.md)包括 3090 和 4090 的 24 GB 首帧生成，以及 5090 和 5090 D 的 32 GB 首帧、双参考对照。按量单卡测量均为单次，不建议据此估计其他分辨率、设备或版本。

## 三张卡怎么选

| 单卡 | 建议起点 | 出现瓶颈时 |
|---|---|---|
| RTX 3090 · 24 GB · SM 8.6 | FL2VA 剪枝 INT8 ConvRot，实测 0.4 MP、5 秒、8 步、单任务，配 32B NVFP4 AWQ 和 PyTorch 注意力 | 若采样时显存紧张，试同系列 `pruned_w6a8`，保留原图副本。该卡没有原生 FP8 或 NVFP4 矩阵加速。 |
| RTX 4090 · 24 GB · SM 8.9 | 同上，先保留 32B 编码器 | 有 FP8 硬件，可另测同系列 `pruned_fp8_scaled`。与 INT8 文件体积相近，显存不足时优先缩短镜头。 |
| RTX 5090 · 32 GB · SM 12.0 | 仍从同一短片开始，再试原图的 5 秒 | 可用 Blackwell 的 NVFP4 计算路径。先核对驱动、PyTorch 和内核，再切 Turbo。 |

卡型对应 [NVIDIA 计算能力表](https://developer.nvidia.com/cuda/gpus)。选模依据 [Comfy H3 指南](https://docs.comfy.org/tutorials/video/minimax/minimax-h3) 和 [Comfy Kitchen 硬件支持](https://github.com/Comfy-Org/comfy-kitchen)。换文件后，随包的固定清单仍检查原图，不能据此验收改版。

## 安装和第一次运行

已有 ComfyUI 时，可直接走[独立工作区](LAUNCH.md)。只把模型库指向现有目录，无须改原有实例的节点目录。

1. **核对许可。** [H3 社区协议](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE) 第 I、IV、V 节涉及地区、商用与输出。社区许可排除欧盟、英国、韩国和美国，输出的使用、展示也受限制。使用 H3 的商业产品或服务界面须显著标示 MiniMax H3，商业产品和服务年营收超过 2,000 万美元须事先取得书面授权。商用前再核对 [Comfy 的许可说明](https://docs.comfy.org/tutorials/video/minimax/minimax-h3#commercial-licensing) 和 [本包声明](templates/README.md)。模板的 MIT 许可仅涵盖模板。
2. **准备环境。** 已安装 ComfyUI 的用户先用原环境检查版本，缺节点再更新。基础 H3 需 0.30.0+，本包画布还包含 0.44.0+ 的上下文窗口节点。建议使用当前兼容稳定版。以下是 Linux / NVIDIA 全新目录示例，驱动需支持所选 PyTorch 构建。Windows 可按 [Comfy 官方安装指南](https://docs.comfy.org/installation/manual_install) 选择安装方式。

```bash
git clone https://github.com/Comfy-Org/ComfyUI.git
cd ComfyUI
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu130
python -m pip install -r requirements.txt
nvidia-smi --query-gpu=name,memory.total,memory.free,driver_version --format=csv
python -c "import torch; print(torch.__version__, torch.version.cuda, torch.cuda.is_available()); print(torch.cuda.get_device_capability(0) if torch.cuda.is_available() else 'CUDA unavailable')"
```

3. **只取当前画布需要的文件。** 对照 [六件清单、节点和目录](templates/README.md) 从 [Comfy-Org 模型库](https://huggingface.co/Comfy-Org/MiniMax-H3) 与 [LightX2V Turbo](https://huggingface.co/lightx2v/Minimax-h3-Turbo) 获取。文生和 I2V 用 FL2VA，纯文生请另选 [官方 T2V 模板](https://docs.comfy.org/tutorials/video/minimax/minimax-h3-native)。多参考 [R2V](templates/video_minimax_h3_r2v.json) 用 Ref2VA。两张图各 6 件，单图约 39.79 GiB，两图去重约 61.14 GiB。还需系统内存、磁盘缓存及输出空间。缓存优先放本地 NVMe。原图即使关掉升频和 Turbo 也要核对加载器列出的文件。

在含 `check.py` 和 `templates/` 的目录运行，按实际位置替换模型路径。脚本不下载或改写权重。查看 `all_hashes_verified` 是否为 `true`。仅有同名文件或 `nested_candidate` 时，先检查实际加载路径，避免重复下载。

```bash
python3 -B check.py --models /实际路径/ComfyUI/models --template i2v --verify --json
```

4. **返回 ComfyUI 目录。** 首跑用 `python main.py --listen 127.0.0.1 --port 8188 --cache-none`，浏览器打开 `http://127.0.0.1:8188`。若出现未知节点，请在当前引擎的节点搜索中核对名称与版本。把 I2V 的 UI JSON 拖入，节点 114 换自有首帧，115 选相符画幅。用 105 子图外层设置时长，固定随机种子，20 步起跑。要指定结尾，再接 `last_frame`。R2V 则按接入顺序用 `<Picture 1>`、`<Picture 2>` 引用素材。[原生操作说明](https://docs.comfy.org/tutorials/video/minimax/minimax-h3-native)

## NVFP4 和 Qwen 怎么切

本包的 `UNETLoader` 读 INT8 视频主模型。名字含 `nvfp4_awq` 的是 **CLIPLoader 中 H3 专用的 Qwen3-VL-32B 编码器**，类型选 `minimax`。它处理提示与参考信号。原版 H3 取第 50 层特征。[MiniMax 架构说明](https://github.com/MiniMax-AI/MiniMax-H3)

- ComfyUI 按权重格式和设备自动选择矩阵计算路径。3090、4090 已用这份压缩编码器生成首帧视频，运行时可能反量化。5090 需兼容的 CUDA、PyTorch 和 Comfy Kitchen 才可能使用原生 FP4。要退出该编码器路径，可在副本里改选 [同系列 INT8 ConvRot 编码器](https://huggingface.co/Comfy-Org/MiniMax-H3/tree/main/text_encoders)，其文件更大。请勿用 `--use-ck-attention` 当作 NVFP4 开关。[设备判断](https://github.com/Comfy-Org/ComfyUI/blob/a277b5bf213e8a44fa34817b7770b54f86ef4cea/comfy/model_management.py#L2082-L2093) · [量化计算选择](https://github.com/Comfy-Org/ComfyUI/blob/a277b5bf213e8a44fa34817b7770b54f86ef4cea/comfy/ops.py#L1957-L1986)
- 普通 Qwen 8B 只能独立协助写分镜，不能直接替换 H3 编码器。若编码阶段确实是瓶颈，可在副本中测试社区 [ClipProj 节点](https://github.com/nicolab28/ComfyUI-ClipProj) 配 **Qwen3-VL-8B** 和对应的 [8B 投影文件](https://huggingface.co/NicoLab28/ClipProj-MiniMax-H3)。投影放 `models/clip_projections/`，按该节点说明接入。要重测参考一致性、发音与口型，不能假定与 32B 等效。

## 一次只改一个加速项

| 目的 | 操作与判断 |
|---|---|
| 快速试镜 | 开画布的 `turbo_mode`。本包 I2V 配 FL2V 8 步，R2V 配 Ref2V 4 步。检查动作和声音，若参考人物漂移先退回 20 步。不要仅把基础采样器步数改小。[原生教程](https://docs.comfy.org/tutorials/video/minimax/minimax-h3-native) |
| 采样提速 | 保留默认注意力作对照。在同一 Python 环境安装兼容的 [SageAttention](https://github.com/thu-ml/SageAttention)，另起一轮加 `--use-sage-attention`，或单独测试 [FlashAttention](https://github.com/Dao-AILab/flash-attention) 对应的 `--use-flash-attention`。不要同时开。检查回退日志、片尾变形和文字。原生 INT8 ConvRot 主模型避免搭配 Comfy Kitchen 注意力。[官方开关](https://github.com/Comfy-Org/ComfyUI/blob/v0.46.0/comfy/cli_args.py) |
| 长镜头降峰值 | 先缩短时长、减少参考素材、关闭升频。5 秒默认对齐 124 帧，正好装进默认 124 帧窗口，仅打开开关未必省显存。长片再调 `context_length`，帧数按 `17k+5` 对齐。若最后解码才溢出，另试 `--cpu-vae` 并观察系统内存。[上下文窗口](https://docs.comfy.org/tutorials/video/minimax/minimax-h3-native) |
| 另试蒸馏模型 | 用 [FastH3 专用图](https://docs.comfy.org/tutorials/video/minimax/minimax-h3-fastvideo)。V2 对应文生与首尾帧，OmniRef 对应多参考。不要再叠加本包 Turbo LoRA。 |

**验收时看实际执行。** 固定输入、种子、画幅、帧数和权重，分别记录首次和第二次完整运行。保留 `--cache-none` 排除节点缓存，另开终端用 `nvidia-smi -l 1` 看采样占用，检查成片首、中、尾帧与音轨。日志列出已安装后端只能证明环境具备相关能力。若需确认具体矩阵内核，须查看性能分析记录。日常使用可去掉 `--cache-none`。

本项目[盘点记录](README.md)中的第三方应用记录仅说明当时的工作流与加载器。参数索引只收录已扫描图中出现过的节点类型，不能据此判断其他节点未安装。画布中的控件可被上游连线覆盖，比较时应导出 API 图核对实际分支、模型和步数。安装了插件也无法证明那次运行调用过它。
