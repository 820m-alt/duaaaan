# 开 GPU 后怎样搭配 H3 和 MAGI-2

本页从单卡 GPU 已开机开始。先选一种模型和一种任务，执行一次确认结果。H3 和 MAGI-2 的工作区、编码器与 LoRA 都要分开。

1.3 新增 [首帧快捷生成页](QUICK.md)，从完整工具目录执行 `./h3 start24`。以下 `/root/h3` 为已有镜像的操作例子。旧镜像可能没有 start24，需要另取 1.3，使用新的 H3_HOME 并复用模型目录。

## 1　我该选哪张卡

表中 RAM 是租到的容器可用主存上限。磁盘是该次使用的盘或建议空间。**没有一项是最低配置保证。** 下表的 H3 结果是我们自己的原生工作流，并非第三方应用面板的速度。

| GPU | 选主存与磁盘 | H3 | 三呆 MAGI-2 Preview Stream |
|---|---|---|---|
| RTX 3090 · 24 GB | 先选 90 GiB RAM。H3 单种模板用空闲 50 GiB SSD，三呆实测 130 GiB 数据盘 | 剪枝 INT8、NVFP4 32B、0.4 MP 首帧 102.520 秒，22,890 MiB | 需单独的 Ampere 兼容入口。06 快捷 355.755 秒，原生 303.630 秒 |
| RTX 4090 · 24 GB | 先选 90 GiB RAM，H3 首图 50 GiB SSD，三呆实测 110 GiB | 同一首帧 57.314 秒，22,991 MiB。FP8 待测 | 06 快捷 223.119 秒，原生 200.156 秒 |
| RTX 4090 D · 24 GB | 三呆实测 62 GiB RAM，110 GiB 盘 | 不借用普通版成绩 | 快捷 291.071 秒，原生 271.801 秒。快捷用 05 改 5 秒，原生 06 |
| RTX 5090 · 32 GB | 实测 90 GiB RAM。裸 H3 双模板建议空闲 80 GiB 以上，三呆实测 110 GiB | 首图 79.161 秒，双参考 72.948 秒 | 06 快捷 222.263 秒，原生 165.241 秒 |
| RTX 5090 D · 32 GB | H3 实测 92 GiB RAM，复用已挂载的权重 | 首图 74.603 秒，双参考 77.147 秒 | 不能把普通 5090 的结果套用到 D 版 |
| 48 / 60 / 80 GB | 先查主存上限与 SSD，三呆建议从 120 GiB RAM、110 GiB 可用盘开始 | 容量更大不代表使用同一精度或插件 | H800 80 GB 上模拟 60 GiB 分配器只验证结构、算子与色条。没有 60 GB 实卡完整计时 |
| RTX PRO 6000 Blackwell · 96 GB | 三呆实测 120 GiB RAM、110 GiB 盘 | 确认过应用里的权重选择和流程，不报该卡 H3 速度 | 06 快捷 207.486 秒，原生 158.534 秒。不同于 Quadro P6000 |

- [24 GB 首帧实测](evidence/README.md)使用 ComfyUI 0.46.0、PyTorch 2.12.1+cu130、驱动 595.71.05 和 580.82.07，启动时选 `--mode pytorch`，0.4 MP、8 步、种子 3021。表中 H3 用提交到轮询完成时间。每卡一次，不推算其他画幅和双参考。
- [32 GB 的 H3 实测](evidence/README.md)采用单卡、驱动 595.91.07、PyTorch 2.12.1+cu130、ComfyUI 0.50.0。首帧 640×640、双参考 864×480，0.4 MP、124 帧、24 fps、5.167 秒。时间从提交到轮询完成。两款 32 GB 卡设备峰值分别为首图 31,827、双图 31,853 MiB。服务驻留和 GPU 页缓存也计入全卡采样。
- [三呆原始报告](https://github.com/820m-alt/duaaaan#已完成的實體單卡測量)为引擎事件计时，06 雪林 896×512、61 帧、12.5 fps、4.88 秒。五卡设备采样峰值分别是 15,706、15,890、15,514、16,072、17,919 MiB。两张表的分辨率、帧数、算法和计时口径不同，不能直接相除得到加速比。
- 三张 32GB 卡建议[每张卡一个独立镜头](https://github.com/820m-alt/duaaaan/tree/main/ops/shot-lanes)。需要传递尾帧的镜头仍须串行。本仓库没有把三张卡的显存合并成一次 96 GB 推理的实现。

## 2　和预装 H3 快捷面板有什么不同

| 你要操作的内容 | 第三方 H3 v9.56 应用 | 本项目 H3 创作台 | 本项目三呆 Stream |
|---|---|---|---|
| 打开位置 | 6008 快捷面板、6006 原生 ComfyUI | SSH 转发原生 18762，右下角 H3 创作台。独立编辑器 8778 只制作画布 | 通常 6006，快捷分镜和 ComfyUI 共用入口 |
| 可选任务 | 看到 17 套 H3 前端模式，含长片、数字人、音频等专用分支 | 首帧 I2V 与双图 R2V，直接进入原生画布。纯文生、末帧条件另用原生模板 | 文字或单一静态首帧，分镜、三段动作及尾帧接镜 |
| 权重 | 部分已挂载。页面可覆盖 JSON 中的默认值 | 选择主模型与编码器两项，分别核对 6 个文件，镜像不内置 H3 生成权重 | Preview NVFP4、配套 27B、音视频 VAE 与专用 8-NFE |
| 加速 | KJ 前馈/注意力分块、LoRA、补步、稀疏注意力、SelfLift 等视图而异 | 原生 Turbo LoRA、上下文窗口、PyTorch 或默认注意力、显存卸载 | ND 分层加载、固定 8-NFE、可选精修、3090 单独兼容路径 |
| 如何知道生效了 | 看本次真正提交的图、分支与日志。首页白屏尚未确认原因 | 编辑器打开到画布，再从顶栏导出当前 H3 API，核对权重与步骤，运行后看历史 | 快捷端看任务详情，原生看执行图与历史 |

[完整界面对照](SETTINGS.md)。U6 页面默认 10 秒 20 步，文件内为 5 秒 8 步另补 2 步。U05 页面选剪枝 INT8，静态图是剪枝 FP8。UI 标签不证明该内核真的在运行。本项目不复制第三方的私有节点或凭据。

## 3　正式开机与第一条 H3 视频

**云端已装本项目 H3 镜像**时，先在 AutoDL 选择按量单卡 GPU，确认实际分配的卡型和主存。在 SSH 执行下列命令。主存限制数字为字节，max 表示未设该层上限。已配备模型库时，先把 H3_MODELS 指到真实 models 根目录，检查后再决定是否取文件。

```bash
nvidia-smi --query-gpu=name,driver_version,memory.total,memory.free --format=csv
cat /sys/fs/cgroup/memory.max
df -h /root/autodl-tmp
/root/h3 plan
/root/h3 check
```

**在本人已有的 Linux ComfyUI 上**，先按[安装要求](HARDWARE.md)装好兼容的 ComfyUI、CUDA 版 PyTorch 和 Python 环境。下载本工具包后在其目录中启用该 Python 环境。下例改成实际绝对路径，之后把文中的 /root/h3 换为 ./h3。脚本使用 Python 3.10+，依赖检查与视频验证使用 ComfyUI 自身的 requests、PyAV 和 NumPy。

```bash
export H3_COMFY=/opt/ComfyUI
export H3_PYTHON=/opt/ComfyUI/.venv/bin/python
export H3_MODELS=/opt/ComfyUI/models
export H3_HOME="$HOME/h3-private"
chmod +x ./h3
./h3 plan
```

**需要首次取权重时**，先看[模型许可及地区限制](templates/MiniMax-H3-COMMUNITY-LICENSE.txt)。默认首图 I2V。检查程序发现缺件会返回非零。若现有文件都已核实，跳过 fetch。避免并行写入同一文件。每次 fetch 都检查已下载文件的完整 SHA-256，无须马上再做一次全盘读取。指令不处理私人令牌。

```bash
# 默认从上游 Hugging Face 下载缺件
/root/h3 fetch
# 仅在改用 ModelScope 与镜像来源时选用下行，和上行二选一
/root/h3 fetch --source mirrors
# 通过原生安装清单检查后启动
/root/h3 validate --template i2v
/root/h3 start
```

- 想要双参考，用 `/root/h3 plan --template r2v` 和 `/root/h3 fetch --template r2v`。两种都要则选择 `--template both`。原版六件中四件可共用，两种合计 65.65 GB。只有 50 GB 空闲盘时先用单种，保留至少 2 GiB 及成片空间。目录冲突、隐藏挂载、同名异内容先看[路径适配](DESK.md)，不要把已有权重改名凑齐。
- /root/h3 start 在 1.2 镜像里默认使用 /root/autodl-tmp/h3-desk。1.3 的独立工作区改用 h3-desk-13，可用 H3_HOME 指定。预设模型目录为 /root/autodl-tmp/h3-models，服务只监听云机的 127.0.0.1:18762。只在受信的专用机器运行。以自己的 SSH 端口和主机替换下方的 PORT、HOST。在本机另开终端保持转发，核实身份后访问 http://127.0.0.1:18188/ 。

```bash
ssh -N -o ExitOnForwardFailure=yes -p PORT -L 127.0.0.1:18188:127.0.0.1:18762 root@HOST
```

1. 关闭原生模板弹窗，点右下角 **H3 创作台**。任选首帧或双参考，点填入示例。先选剪枝 INT8 和 32B NVFP4 AWQ，0.4 MP、5 秒。首图用纸船和种子 3021，双图再加湖景和种子 4032。
2. 打开 Turbo，首图用配套 8 步 LoRA，双参考用配套 4 步 LoRA。关闭上下文窗口与升频，点“打开到 ComfyUI”。改自己的图请在原生 Load Image 上传或指定 input 文件名，双参考按顺序写 `<Picture 1>` 与 `<Picture 2>`。
3. 检查图上模型与输入，再点原生运行。看队列进度，在 SaveVideo 和工作区 output/video 找成片。查看 JSON 或点下载画布都不会生成视频。结束后关停实例，关闭浏览器不会停止计费。

## 4　模型精度怎样搭配

**不要把模型文件体积当成显存需求。** 以下为任一 I2V 或 R2V 模板所选六件合计，单位为十进制 GB。主模型和 H3 专用 32B 文字编码器独立选择。首图用 FL2VA，多参考用 Ref2VA。

| 视频主模型 | 文字编码器 | 六件合计 | 验证边界 |
|---|---|---:|---|
| INT8 剪枝 ConvRot | NVFP4 AWQ | 42.72 GB | 5090 和 5090 D 实测 |
| INT8 剪枝 ConvRot | INT8 ConvRot | 54.17 GB | 文件清单与编图，未实跑 |
| 社区 INT4 剪枝 ConvRot | NVFP4 AWQ | 33.09 GB | 适合只改变主模型做实验，未实跑 |
| 社区 INT4 剪枝 ConvRot | 社区 INT4 ConvRot | 32.35 GB | 两项都改了，不能单独归因，未实跑 |
| W6A8 剪枝 | NVFP4 AWQ | 37.73 GB | 核对节点版本，未实跑 |
| FP8 scaled 剪枝 | NVFP4 AWQ | 42.71 GB | 体积接近 INT8，未实跑 |
| BF16 剪枝 | NVFP4 AWQ | 61.98 GB | 单种模板即超过普通 50GB 盘，未实跑 |

- [Comfy-Org 主模型](https://huggingface.co/Comfy-Org/MiniMax-H3/tree/main/diffusion_models)与[专用编码器](https://huggingface.co/Comfy-Org/MiniMax-H3/tree/main/text_encoders)。社区 [Merserk INT4](https://huggingface.co/Merserk/MiniMax-H3-INT4-ConvRot) 是另外的量化权重。固定版本、文件名、哈希见[量化清单](quantizations.json)。不能靠改扩展名或调 dtype 把 INT8 变成 INT4。
- 需要换组合时，先做下列计划。少量实验建议只改一项。plan 不下载，fetch 才读取或下载所选文件。启动进入 UI 后再次选择相同组合。原版 validate 默认只检查 INT8＋NVFP4。其他组合的清单和画布可运行 quant_profiles.py 导出到新目录，另行检查。切换不会自动转换或下载模型。

```bash
/root/h3 plan --template i2v --backbone int4 --encoder nvfp4
/root/h3 plan --template r2v --backbone int8 --encoder int8
# 确认需要 INT4 与授权后才运行，并检查下载后剩余空间
/root/h3 fetch --template i2v --backbone int4 --encoder nvfp4 --source mirrors
/root/h3 check --template i2v --backbone int4 --encoder nvfp4
```

## 5　加速、卸载和 Qwen

- **先看故障发生在哪一步。** INT8、INT4 和 FP8 是权重选择。Turbo 负责减步。注意力后端和 CPU 卸载分别影响计算和内存。不能用一个旋钮代替另一个。默认先用 5 秒。0.4 MP 仍溢出时在 UI 下调为 0.2 MP。
- **注意力。** 用 `/root/h3 start --mode pytorch` 建立原生 PyTorch 基准。SageAttention 和 FlashAttention 要与对应卡、驱动及 PyTorch 匹配，另做复测。本包不默认集成这些可选库。Comfy Kitchen 有多个功能，原生 INT8 ConvRot 不建议叠加 CK attention。没有实测证据时不承诺提速倍数。
- **内存。** 编码阶段溢出先在 CLIPLoader 选 cpu。解码峰值再单独试 CPU VAE。采样阶段可试 `/root/h3 start --mode lowvram`，与默认模式分开测，先把当前空闲进程停掉再切。124 帧正好覆盖默认 124 帧窗口，开窗口未必节省显存。长片单测 90/22 帧并观察接缝。参考 [ComfyUI 启动参数](https://github.com/Comfy-Org/ComfyUI/blob/v0.50.0/comfy/cli_args.py) 和 [H3 原生指南](https://docs.comfy.org/tutorials/video/minimax/minimax-h3-native)。
- **文案助手。** 默认使用本机规则，不额外占 GPU。只有自行准备好本机兼容服务时才用 `H3_DESK_LLM_PORT=8080 /root/h3 start`，在网页填写已安装模型 ID，如 qwen3:8b。端口要对应同一台云机里的真实推理服务。实测过 qwen2.5:1.5b 文案改写。三次中两次返回可检查的改写，一次因参考标签改变被拦截。另有 [H3 专用 8B 改写记录](evidence/qwen3-8b-h3.json)，五条通过四条，一条因对白标签被改动而保留原文。先让文案模型释放显存再渲染。
- **视频编码器。** 普通 Qwen 8B 不替代 H3 专用 Qwen3-VL-32B。社区 8B 投影方案依赖专用适配层，单独见 [HARDWARE.md](HARDWARE.md)。三呆则保留配套 Qwen3.5-27B。
- **复测。** 详见 [单任务测速](LAUNCH.md)。执行 `/root/h3 benchmark --template i2v --record /root/autodl-tmp/run-001 --run` 会提交一次真实测量，使用随包基准图，不会执行尚未导出的网页草稿。每次用新目录。仅部署环境或下载文件不等于生成成功。

## 6　三呆的 INT8／INT4 与 H3 不通用

| 版本 | 需要的主要文件和用途 | 当前边界 |
|---|---|---|
| MAGI-2 Preview 114B Stream 8-NFE | NVFP4 主模型、专用 27B NVFP4、两个 VAE 共 94.34 GB，另有约 197 MB LoRA。建议 110 GiB 以上可用数据盘 | 3090 / 4090 / 4090 D / 5090 / 96 GB 均有成片，使用独立的 ND 分层加载。3090 看[专用入口](https://github.com/820m-alt/duaaaan/blob/main/ops/stream-ampere/LAUNCH.md) |
| [Preview INT8](https://github.com/820m-alt/duaaaan/blob/main/source/magi2-studio/docs/int8.md) | 独立 HiddenSwitch 路径，完整清单含精修约 158.38 GB。建议从 80–96 GB 显卡、120 GiB RAM、180 GB SSD 评估 | 有算子和结构测试，未证明同等生成速度与质量 |
| [Preview G16 INT4](https://github.com/820m-alt/duaaaan/tree/main/research/Preview-INT4) | 三片 INT8 中的专家权重重新打包，估算主权重约 67.99 GB。保留原件和配套时建议 250 GB 以上磁盘 | CPU 按需解回 INT8，算子仍走 W8A16，不能宣传原生 INT4 加速或完整出片 |
| [正式 482B](https://github.com/820m-alt/duaaaan/tree/main/research) | 独立模型和运行环境 | 本文的小显存实测不能套用 |

**许可与计费。** 原创工具、模板、模型、输出和商用授权分开看。H3 社区条款对使用与展示区域、输出用途和商用有限制，使用前请读[完整协议](templates/MiniMax-H3-COMMUNITY-LICENSE.txt)及[组件说明](https://github.com/820m-alt/duaaaan/blob/main/NOTICE.md)。三呆音频组件 Powered by Stability AI，遵循独立许可。AutoDL 普通容器按量使用从开机到关机，按秒计费，整点及关机结算，另计存储。[官方计费说明](https://www.autodl.com/docs/price/)
