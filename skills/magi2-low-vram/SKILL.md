---
name: magi2-low-vram
description: Deploy, audit, troubleshoot and benchmark MAGI-2 Preview Studio on Linux or AutoDL, especially 24–32 GB NVIDIA cards, with Stream 8-NFE, ComfyUI and an optional local Qwen storyboard assistant. Use for existing caches, interrupted downloads and migration. Covers neither the 482B release nor H3 installation.
---
# MAGI-2 Preview 小显存部署

先确认工作目录、运行版和证据等级。需要完整说明时读仓库的 [部署页](../../docs/LOW_VRAM.md)。如本技能被单独安装，另找 [Studio 仓库](https://github.com/820m-alt/duaaaan) 下的 `source/magi2-studio`，用 `--studio` 指定它。脚本路径以本技能目录为准。

1. 读取已有安装的 `edition.txt`、`MAGI_HOME`、`WEIGHTS_DIR` 和每张卡的实际型号。全新 24/32GB 环境优先评估 Stream。已有 Lite/Pro/INT8/FITQ 环境保留原版本。只把 482B、Preview 114B、H3 当作独立产品。若用户要比较，在同分辨率、时长、热身和计时口径下分别采样。
2. 先执行离线核查，替换下面路径和 edition。缺件时先确认是否已有下载任务、同哈希缓存和可续传分片。进度总数、文件预分配长度、.ok 和全档 SHA 验证是四种不同证据。脚本不会写入 .ok。存在并发写入时，待文件稳定后再算 SHA。
   ```bash
   python3 scripts/preflight.py --studio /path/to/magi2-studio --edition stream --models /path/to/models
   python3 scripts/preflight.py --studio /path/to/magi2-studio --edition stream --models /path/to/models --verify --json
   ```
3. 仅对干净 Linux x86_64 安装目录执行 `./studio setup stream`。切换版型时隔离 ComfyUI、模型目录和状态目录。所有安装、租机、外部传输和权重下载按用户授权执行，沿用现有数据时先 `./studio weights --plan`。核对模型、音频插件和商业使用条件，见 [权利清单](../../source/magi2-studio/docs/credits.md)。不要从会话找旧密码。访问码与带签名的 URL 不进报告。
4. 用 `./studio start`、`./studio status`、`./studio validate`、`./studio gpu-check` 和 `./studio probe --wait` 分别检查服务、节点、自检和色条。无卡只做管理及软件检查。2 秒文生只检验链路。新版 Stream 验收优先雪林首帧 5 秒，运行 `.venv/bin/python tools/benchmark.py examples/stream/06-snow-five.studio.json --tag cold`，原生端单独加 `--native`，请给各次测量独立标签。重复测速先在两端空闲时停止，改用 `STUDIO_COMFY_CACHE_NONE=1 ./studio start` 启动，并给新版测量脚本加 `--require-no-cache`。每次会消耗算力。保持 8-NFE 时间表。若显存不足，在两端空闲后停止，再以 `STREAM_SAFE=1 ./studio start` 重试。记录失败的具体阶段和峰值。
5. 按卡、版本与界面分别交付结果。检查视频完整解码、曝光、非静音音轨、下载、历史重启及人工抽看。旧 Pro 技术片因近黑未通过，用 `python tools/exposure.py 可信本机文件.mp4` 交叉核对。硬件建议、模拟上限、色条、真实生成和公开镜像复现分别标明。分镜 Qwen 是可选外部文本助手，不能更换主模型绑定的编码器。结束时核查实例与存储账单，保留用户原有数据。

本目录原创技能与工具按 [MIT](LICENSE) 授权。其余工程、权重及示例各自遵循上游条款。
