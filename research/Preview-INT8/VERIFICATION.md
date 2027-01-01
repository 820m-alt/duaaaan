# INT8 ConvRot 验证边界与复核

## 实测范围

| 证据 | 结果 |
|---|---|
| 公开源码 | [HiddenSwitch 0.50.0.4](https://github.com/hiddenswitch/forks-pip-and-uv-installable-ComfyUI/tree/bbd354d4a59212c8a725d03437cf9ea38a0f390e)；参考 [Sand AI Preview](https://github.com/SandAI-org/MAGI-2-preview/tree/f68a0f9bbccbea56e0177a9bd912abc3b18ffe61) |
| Linux CUDA 依赖解析 | uv 0.14.0，Python 3.12，目标 x86_64-manylinux_2_35。Torch 2.14.1+cu130 配 TorchVision 0.29.1+cu130、Triton 3.8.0。另配 Torch 2.12.1+cu130、TorchVision 0.27.1+cu130、Triton 3.7.1。两份清单各 253 个依赖，加入 fork 的 dry-run 各解析 254 项。两个组合均有发布的 x86 CUDA wheel，Linux GPU 执行尚未验证 |
| 独立 CPU 运行 | Ubuntu 24.04 ARM64、Python 3.12.3、Torch 2.14.1+cpu、TorchVision 0.29.1+cpu、PyAV 18.1.1、Transformers 5.27.1、comfy-kitchen 0.2.45、comfy-aimdo 0.6.2，uv pip check 通过。另外验证了 Torch 2.12.1+cpu 与 TorchVision 0.27.1+cpu 环境。仅监听本机，禁用自定义节点，未使用任何 ND 或 NVFP4 节点 |
| 配套图 | 两个 CPU 环境均调用指定 fork 的 convert_ui_to_api，五张原生画布的节点 ID、类名、连接与参数全部逐项匹配对应的 API 图。两种格式均经 validate_prompt 校验。检验使用真实索引和临时文件名，不加载模型 |
| 服务与自检 | 实测启动 serve-cpu。根页面、系统状态与三个 MAGI-2 节点 object_info 均为 HTTP 200。实际从 /api/prompt 提交 probe，/api/history 返回完成。影像潜变量为 [1,48,4,10,16]，音频为 [1,64,25]。没有执行任何大权重推理 |
| 上游测试 | 使用 Sand AI 参考源、小型 tokenizer 文件及测试专用 Triton、unfoldNd，运行 tests/unit/test_magi2*.py。Torch 2.14.1+cpu 与 2.12.1+cpu 各有 67 项通过、21 项因缺少 CUDA、GPU 路由或加速器而跳过。用例包含合成小模型、调度、参考对齐、转换、节点和工作流，无真实完整权重 |
| 模型清单 | 主模型索引 SHA-256 与上游 SHA256SUMS 相同，2,695 个名称指向 3 个分片。其余大文件仅核对仓库 LFS 元数据与可用的校验列表。没有下载大权重，未对完整权重字节做复核。请在 GPU 主机执行 verify |
| 尚未实测 | 完整的 NVIDIA 生成、浏览器拖入画布、视频音轨、显存峰值、并行模式和不同分辨率成片质量。不能据此标注 8GB 出片或商用性能 |

## 工作流明细

| 文件前缀 | 节点数 | 原生模型引用数 | 实际文件数 | 验证 |
|---|---:|---:|---:|---|
| 00-latent-only | 4 | 0 | 0 | 实际运行并读回两个潜变量 |
| 00-load-check | 16 | 4 | 7 | 原生图结构验证 |
| 01-text | 16 | 4 | 7 | 原生图结构验证 |
| 02-image | 18 | 5 | 8 | 原生图结构验证 |
| 03-image-refiner | 24 | 6 | 9 | 原生图结构验证 |

## 上游性能记录如何解读

[原始计时 CSV](https://github.com/hiddenswitch/forks-pip-and-uv-installable-ComfyUI/blob/bbd354d4a59212c8a725d03437cf9ea38a0f390e/docs/convrot-benchmark-timings.csv) 在 896×512、125 帧、12.5fps 文生设置记录的第二步时间分别约为 RX 7600 1137.84 秒、RTX 3060 643.01 秒、RTX 3090 241.04 秒。表中 100 步总时长来自第二步外推。不能直接当成本包本机的完整渲染计时。官方 [量化模型卡](https://huggingface.co/appmana/MAGI-2-preview-int8) 的张量误差也不能直接等同于画面和音频表现。

自检通过后，可在满足授权和硬件条件的主机运行 `./int8 send check --submit`。先检查每条实际返回的 prompt_id 及历史，看到真正的 MP4 后再评估全长任务，记录 GPU、主存、磁盘读速、耗时与音画质量。
