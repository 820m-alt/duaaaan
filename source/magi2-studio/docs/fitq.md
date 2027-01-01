# Compact · Preview FITQ 实验版

想缩短首次下载时间时，可以评估这条路线。使用 [IHaBiS 的 Preview 114B 单文件](https://huggingface.co/IHaBiS/MAGI-2-preview-FITQ/tree/501f73582229c7af2afb81d36cc30b791303a3a2) 和专为 Preview 编写的分层节点，配套编码器与两个解码器沿用 Lite。清单中的基础文件合计约 57.92 GB，低于 Lite 的 94.34 GB。这些数字都表示十进制磁盘数据量。

## 结构与范围

| 文件 | 容量 | 用法 |
|---|---:|---|
| magi2_preview_fitq2_ultra.safetensors | 35.41 GB | 只选这一份统一文件，使用 PreviewFITQLoader |
| qwen3.5-27b-magi2-preview-nvfp4.safetensors | 16.25 GB | ND 文字编码器 |
| wan2.2_vae.safetensors | 1.41 GB | 视频和首帧 |
| stable-audio-open-1_magi2-preview_audio_vae.safetensors | 4.85 GB | 音频解码，单独许可 |
| magi2_refiner.safetensors | 13.48 GB，可选 | 继续使用 Lite 的原始精修模型 |

主模型是 FITQ 2.0 混合精度。专家按头从映射文件解码，其他量化矩阵在加载时展开。该路线不将全部未量化专家常驻显卡，也无需先写出另一份完整的重打包模型。每次完整前向都要传输多组专家数据，因此不能从文件体积推断速度。8–12GB 级显卡属于探索性配置。显卡、PyTorch、主存和运行速度均需实测。

仅包含 [通用 FITQ 解码器的对应部分](https://github.com/IHaBiS02/ComfyUI-FITQ/tree/95edf93c6fabf33ed35f10fdfb5ef141dcad0359) 及原始许可证、署名。使用 ND 的 114B Preview 架构。未集成 482B 实现，亦不加载其权重。相比 Lite，主要改变主模型加载器与分层方式。精修前保留 FITQ 的只读映射。与 Stream 的 8-NFE 工作流分开。

## 安装与校验

建议从 Linux x86-64、Python 3.12、PyTorch 2.12.1+cu130、NVIDIA SM80 或更新架构、可用的 CUDA NVRTC 开始。主存建议从 64–128GB 级开始，优先高速本地 SSD。基础数据盘建议 80 GB 以上，精修建议 100 GB 以上。正式任务前先验证条件。

```bash
cd /root/magi2-studio
./studio setup fitq
./studio weights --plan
./studio weights --source cn
./studio validate
```

已安装此版本的镜像不用执行 setup。预期基础 4 个文件共 57,918,127,108 字节。含精修加 `--refiner`，5 个文件共 71,402,770,996 字节。已有 Lite 模型可使用 `./studio weights --reuse /已有的Lite模型目录`，以 SHA-256 验证后复用。基础档只需新增 FITQ 主模型，不能删除原链接指向的文件。

```bash
./studio gpu-check
.venv/bin/python tools/fitq_companions.py --models /root/autodl-tmp/magi2/models --comfy /root/ComfyUI --nd /root/comfyui-nd-magi2-offload
./studio start
./studio probe --wait
./studio key
```

显卡检查需要可用的 NVRTC 和驱动。主模型存在时会核验 1,080 个描述符，抽取一组数据对比 CPU 与 GPU 解码，再检查一个头的显存开销。它不会运行完整视频。配套检查只读取文件头，构建无权重结构来核对张量尺寸。普通容器请用容器内的挂载路径代替上面示例。

## 第一条真实推理

```bash
./studio run --prompt '冬日雪松林中的赤狐停下来竖起耳朵，远处有松涛，无配乐。' --preset draft --seconds 2 --steps 8 --seed 42 --wait
```

选择 480×272 和短目标时长先核对流程。标准档 896×512 或 10 秒长片会显著增加计算量。原生画布按 W 打开 01–05，首项 00 为静音色条。需要独立检测一次前向时，`resources/fitq-1step.json` 是 1 秒、1 步、单分支的诊断请求体。它会真实加载模型，仅用于验证计算，不能当作样片。

## 可选参数

- 资源紧张时，正常停止服务后用 `FITQ_SAFE=1 ./studio start`。使用到显存限制实验时，`FITQ_LIMIT_GIB=8 ./studio start` 只约束 PyTorch 分配器。大卡上的受限运行不能证明物理 8GB 卡的峰值、兼容性或速度。
- 首次验证先保留默认解码路径。需要对比快速核时，先运行 `PREVIEW_FITQ_FAST=1 ./studio gpu-check`，确认没有误差、编译或解码报错后再使用 `PREVIEW_FITQ_FAST=1 ./studio start`。解除此设置即可恢复普通路径。
- 看到 `Unexpected checkpoint` 时核对 [清单](../resources/models-fitq.json) 中的完整文件名和 SHA-256。不要重命名其他模型冒充 Preview FITQ。看到缺少 NVRTC 时检查 SSH 登录的是有卡环境，复核驱动和 CUDA 包是否匹配。

[使用与许可](credits.md) · [实测范围](verification.md) · [故障排查](faq.md)

还可单独对照某个专家头的路由结果。在实际具有 CUDA 的机器上，用已核验的完整检查点执行以下命令。脚本会加载第 2 层第 0 个头，比较原生 Triton 和独立 PyTorch 参考结果。测试通过才继续看完整模型运行结果。

```bash
cd /root/magi2-studio
WEIGHTS=/root/autodl-tmp/magi2/models/diffusion_models/magi2_preview_fitq2_ultra.safetensors
PREVIEW_FITQ_FAST=1 FITQ_USE_CTYPES=1 FITQ_CACHE_DIR=/root/autodl-tmp/magi2/cache/fitq .venv/bin/python tools/fitq_experts.py "$WEIGHTS" --nd /root/comfyui-nd-magi2-offload --gpu
```
