---
name: magi2-low-vram
description: Deploy, audit, troubleshoot and benchmark MAGI-2 Preview Studio on Linux or AutoDL, especially 24–32 GB NVIDIA cards, with Stream 8-NFE, ComfyUI and an optional local Qwen storyboard assistant. Use for existing caches, interrupted downloads and migration. Covers neither the 482B release nor H3 installation.
---
# MAGI-2 Preview 小显存部署

## 独立使用

解压发行包中的 `magi2-low-vram.zip`，在 `magi2-low-vram` 目录里运行下列指令。将路径换成模型根目录，目录尚不存在也能估算缺件。只读盘点使用 Python 标准库，不需要安装 Studio、GPU、模型或额外依赖。

```bash
python3 scripts/preflight.py --edition stream --models /path/to/models
python3 scripts/preflight.py --edition stream --models /path/to/models --verify --json
```

退出码 0 表示所选文件通过检查，1 表示缺件或未通过，2 表示参数或清单错误。空目录返回 1 属预期。发行 ZIP 自带清单，不包含权重。源码中的脚本直接读取仓库清单。已安装 Studio 时请加 `--studio /path/to/magi2-studio`，以该安装的清单和内置适配器为准。升级版复用旧目录适配器时另设 `STUDIO_LEGACY_ROOT` 指向原版。单独盘点不会启动 GPU 或创建实例。

## 已装 Stream 的 RTX 3090

在完整当前仓库根目录可以用 `python3 -B ops/stream-ampere/launch.py` 做只读检查。先读 [私人入口说明](https://github.com/820m-alt/duaaaan/blob/main/ops/stream-ampere/LAUNCH.md)。只有在准备新目录时才加 `--create`，之后在新目录内使用 `./ampere weights --verify`、`./ampere gpu-check`、`./ampere start` 等同一工作区的命令。如果已经有可工作且已核验的兼容环境，不重复创建。基本预检技能本身不包含此安装器，使用仓库或配套工具包。3090、4090、4090 D、5090 和 RTX PRO 6000 的基准见各自实测目录。用户说 P6000 时要辨别 Quadro P6000 与 RTX PRO 6000 Blackwell。只有后者有本项目 96GB 实测记录。

## 首帧、多机位与编码器

用户要在 3090 上试多机位时，先读[三镜样例](https://github.com/820m-alt/duaaaan/tree/main/evidence/rtx3090-angles)和[原生入口](https://github.com/820m-alt/duaaaan/tree/main/ops/magi-comfy)。用现成或自备的三张首帧逐镜试跑。独立图片换视角的 5090 D 测量需与 3090 视频阶段分开报告。无额外图片模型时可用[同图四种运镜](https://github.com/820m-alt/duaaaan/tree/main/ops/multi-angle)。检查原声音轨是否出现额外对白、节拍或近乎静音。

普通 8B 或 72B 只接收文字，不能直接替换配套的 Qwen3.5-27B。固定 64 层仍是默认。[62 层实验](https://github.com/820m-alt/duaaaan/tree/main/ops/qwen-62)仅适配固定 Preview 版本，需查明特征和实际渲染结果，不能据此宣传将模型剪到 8B 或整片提速。

## 部署与验收

需要完整说明时读仓库的 [部署页](https://github.com/820m-alt/duaaaan/blob/main/docs/LOW_VRAM.md)。以下 Studio 指令均在安装目录中执行。

1. 读取已有安装的 `edition.txt`、`MAGI_HOME`、`WEIGHTS_DIR` 和每张卡的实际型号。全新 24/32GB 环境优先评估 Stream。已有 Lite/Pro/INT8/FITQ 环境保留原版本。只把 482B、Preview 114B、H3 当作独立产品。若用户要比较，在同分辨率、时长、热身和计时口径下分别采样。
2. 先执行离线核查，按真实安装替换路径和 edition。下面两行在技能目录里运行。缺件时先确认是否已有下载任务、同哈希缓存和可续传分片。进度总数、文件预分配长度、.ok 和全档 SHA 验证是四种不同证据。脚本不会写入 .ok。存在并发写入时，待文件稳定后再算 SHA。
   ```bash
   python3 scripts/preflight.py --studio /path/to/magi2-studio --edition stream --models /path/to/models
   python3 scripts/preflight.py --studio /path/to/magi2-studio --edition stream --models /path/to/models --verify --json
   ```
3. 仅对干净 Linux x86_64 安装目录执行 `./studio setup stream`。切换版型时隔离 ComfyUI、模型目录和状态目录。所有安装、租机、外部传输和权重下载按用户授权执行，沿用现有数据时先 `./studio weights --plan`。核对模型、音频插件和商业使用条件，见 [权利清单](https://github.com/820m-alt/duaaaan/blob/main/source/magi2-studio/docs/credits.md)。不要从会话找旧密码。访问码与带签名的 URL 不进报告。
4. 用 `./studio start`、`./studio status`、`./studio validate`、`./studio gpu-check` 和 `./studio probe --wait` 分别检查服务、节点、自检和色条。无卡只做管理及软件检查。2 秒文生只检验链路。新版 Stream 验收优先雪林首帧 5 秒，运行 `.venv/bin/python tools/benchmark.py examples/stream/06-snow-five.studio.json --tag cold`，原生端单独加 `--native`，请给各次测量独立标签。重复测速先在两端空闲时停止，改用 `STUDIO_COMFY_CACHE_NONE=1 ./studio start` 启动，并给新版测量脚本加 `--require-no-cache`。每次会消耗算力。保持 8-NFE 时间表。若显存不足，在两端空闲后停止，再以 `STREAM_SAFE=1 ./studio start` 重试。记录失败的具体阶段和峰值。
5. 按卡、版本与界面分别交付结果。检查视频完整解码、曝光、非静音音轨、下载、历史重启及人工抽看。旧 Pro 技术片因近黑未通过，用 `python tools/exposure.py 可信本机文件.mp4` 交叉核对。硬件建议、模拟上限、色条、真实生成和公开镜像复现分别标明。分镜 Qwen 是可选外部文本助手，不能更换主模型绑定的编码器。结束时核查实例与存储账单，保留用户原有数据。

从 H3 迁移时，先检查实际加载器、采样器和连线。参考[两种入口的实机对照](https://github.com/820m-alt/duaaaan/blob/main/docs/H3-to-MAGI2-Stream.md)。已具备 Stream 的机器可用[六套预设](https://github.com/820m-alt/duaaaan/tree/main/ops/stream-presets)，先预检再安装到当前工作区。延续镜头只传尾帧，三卡默认按不同镜头并行。

本目录原创技能与工具按 [MIT](LICENSE) 授权。清单来自[同版 Studio 资源](https://github.com/820m-alt/duaaaan/tree/main/source/magi2-studio/resources)。其余工程、权重及示例各自遵循上游条款。
