# MiniMax H3 · 单卡快捷创作与 ComfyUI

[下载 H3 Desk 1.3](https://github.com/820m-alt/duaaaan/releases/tag/h3-desk-v1.3.0) · [首帧快捷页与本地部署](QUICK.md) · [8B 文字接口实测](evidence/qwen3-8b-h3.json)

已有兼容的 Linux ComfyUI 和六件首帧权重时，按快捷页说明指定路径，执行 `./h3 start24`。可直接选图、编辑提示词、提交单条生成、播放并下载。也可进入原生画布。旧版环境请另建工作区，保留原有模型与输出。

[从 GPU 开机到第一条成片](GPU.md) · [主模型和 32B 编码器清单](quantizations.json) · [SSH 实测](evidence/README.md)

首选组合是剪枝 INT8 + 32B NVFP4 AWQ。先用首帧、0.4 MP、5 秒与专用 8 步 Turbo。参考素材需要两张时另选 Ref2VA 和对应 4 步 LoRA。24 GB 的 3090 / 4090 有首帧实测，32 GB 的 5090 / 5090 D 有首帧和双参考实测。INT4、FP8、W6A8 等选择支持生成配置，暂不保证速度、画质或最低显存。

[两份原生画布及用法](templates/README.md) · [模型文件、体积、完整哈希](templates/models-and-source.json) · [作者发布的原版 H3](https://github.com/MiniMax-AI/MiniMax-H3) · [返回 MAGI-2](https://github.com/820m-alt/duaaaan)

**先看工作流里的加载器。** 云平台左侧的应用决定环境和预装工作流，右侧配置决定分配的硬件及价格。应用可以按硬件选择另一份权重。要比较两种配置，先记下应用版本、模板、主模型、编码器、VAE、LoRA 和采样配置。仅看「H3」或显存容量无法判断效果。

## 快捷创作与 SSH 实测

[隔离启动与测速](LAUNCH.md) · [安装与使用](DESK.md) · [独立技能](SKILL.md) · [3090、4090、5090 选型](HARDWARE.md) · [3090、4090、5090 与 5090 D 实测](evidence/README.md) · [17 套界面与静态图的区别](SETTINGS.md) · [示例输入与 API](examples/)

只有需要独立制作画布时才在本目录执行 `python3 -B desk.py serve`，打开 http://127.0.0.1:8778/ 。已有独立 ComfyUI 的用户可以安装扩展。通过 SSH 分别在 RTX 5090 与 RTX 5090 D 上生成了首帧与双图参考视频。各项均有独立记录。单张 3090 和 4090 上也分别跑通了首帧图生视频。24 GB 首帧使用 0.4 MP、5 秒、8 步、PyTorch 注意力，双参考目前只在 32 GB 实测。仓库内的 MAGI-2 工具使用独立模型与参数。

## 用公开模板开始

1. 在兼容的 ComfyUI 中打开 [首尾帧 I2V](templates/video_minimax_h3_i2v.json) 或 [多参考 R2V](templates/video_minimax_h3_r2v.json)。用有权使用的图片替换模板输入和示例文字。需要 API 时从界面导出 API 格式。原生图无需下表中某个特定作者的私有加载器。
2. 在本目录用 Python 3.10 或更新版本运行以下命令。第二条会读取模型全档，云盘、挂载盘可能产生实际流量和租机费用。确保文件已停止写入。
3. 先试首帧和短时长，再单独切 Turbo。首尾帧和多参考使用不同的变换器及 LoRA，不能随意交换。根据 [Comfy 官方说明](https://docs.comfy.org/tutorials/video/minimax/minimax-h3) 选择完整、剪枝和量化系列。模型文件大小只代表存储占用。

```bash
python3 -B check.py --models /root/ComfyUI/models --template i2v
python3 -B check.py --models /root/ComfyUI/models --template both --verify --json
```

本工具只核对这两张固定版本的模板。无网络、无自动下载、没有写标记或启动服务。缺件退出 1，参数或清单错误退出 2。未加 --verify 时退出 0 仅表示预期位置和大小相符。全档成功要看 all_hashes_verified。使用可信目录，本工具会读取文件软链接。

- 同名同长度文件出现在下层目录会列为 nested_candidate。先在相应加载器选择实际路径并手工比对完整 SHA-256。只要默认位置仍缺失，原始模板的检查仍会报告缺件。按实际路径修正自己的副本，不要盲目重复下载。
- 没有自动扫描 extra_model_paths.yaml、外部公共模型挂载与自定义插件的动态替换。清单缺件字节数也不等于你需要下载的字节数。首尾帧和多参考各自声明 6 项，两套去重为 8 项。
- `python3 -B -m unittest test_check` 是离线测试。模板做了静态核对，以下在第三方应用内打开的画布另有其图和版本。

## 早期付费环境核对（当时仅查配置）

2027-01-01 UTC 在 AutoDL.Art [zealman 应用 252](https://www.autodl.art/app/market/252) v9.56 的新实例上，通过远程终端检查工作流 JSON、从输出回溯连线，并查询 ComfyUI 的 system_stats 和 object_info。实机 RTX 5090 D，32,607 MiB，驱动 595.71.05，主存上限 62 GiB。ComfyUI 实报 0.50.0，PyTorch 2.12.1+cu130，Triton 3.7.1。6006 可见原生画布，按 W 能打开 U03 加速版。6008 首页与入口脚本返回 200，本次未确认面板交互。共有 122 份工作流 JSON，其中 36 份在 U 视频 H3 专区。未运行生成，不提供任何提速比或画质结论。

| 工作流 | 普通版主模型和编码器 | 加速版主模型和编码器 |
|---|---|---|
| U01 多参考 | Ref2VA 剪枝 INT8 ConvRot，Qwen3-VL 32B NVFP4 AWQ | Ref2VA 未标 pruned 的 INT8 ConvRot，Qwen3-VL 32B INT8 ConvRot |
| U02 图生与首尾帧 | FL2VA 剪枝 INT8 ConvRot，Qwen3-VL 32B NVFP4 AWQ | 同左 |
| U03 文生 | FL2VA 剪枝 INT8 ConvRot，Qwen3-VL 32B NVFP4 AWQ | 同左 |

- U01 普通与加速主模型分别为 20,970,379,616 和 34,038,894,550 字节。两个编码器分别为 15,687,142,551 和 27,141,342,152 字节。以上只核对挂载文件名及字节数，没有重读整个权重。U02 与 U03 复用同名主模型。六份模板均用 FP16 视频 VAE 和 FP32 音频 VAE。附带的两张 Comfy-Org 公开图选择 INT8 视频 VAE。
- 三个普通版都选 res_multistep、simple、25 步。加速版都选 Euler、beta、10 步，再接 H3SigmaRefiner，额外步数为 2，区间 0.65 至 0，cosine。加载器内的 FL2V Turbo 8step LoRA 强度为 1.0。文件名的 8step 不能当作这三份工作流的实际调用次数。尤其 U01 是跨任务 LoRA 配置，尚未做画质验证。原生图优先用各自配套的 FL2V 和 Ref2V LoRA。
- 六个图均可见 KJNodes 的 MiniMaxLowVRAMAttention 与 MiniMaxChunkFeedForward。注意力分 4 块，前馈阈值为 4096，U03 普通版 2 块，其余 4 块。加载器显示 comfy kitchen attention。该应用使用自定义加载器，[原生文档](https://docs.comfy.org/tutorials/video/minimax/minimax-h3) 对 INT8 ConvRot 与这个后端有不兼容提示，不要照抄到原生模板。没有确认实际执行内核。安装了 SageAttention 2.2.0 和 FlashAttention 2.8.3 也不能说明正在用。
- U00 的提示辅助选择了 Qwen3.8-27B-Q4_K_M.gguf。它和视频加载器中的专用 Qwen3-VL-32B 各有用途。普通对话 8B 模型不能直接替换视频编码器。U21 使用 Raylight 双卡节点，U22 有混合主模型，U30 有 Singularity 权重与稀疏注意力。其他应用或版本应重新核对。

## 可以独立评估的开源项目

| 目标 | 公开项目 | 适用边界 |
|---|---|---|
| 基础与蒸馏 | [原生 H3](https://docs.comfy.org/tutorials/video/minimax/minimax-h3)、[FastH3](https://docs.comfy.org/tutorials/video/minimax/minimax-h3-fastvideo)、[LightX2V Turbo](https://huggingface.co/lightx2v/Minimax-h3-Turbo) | 蒸馏检查点和外加 LoRA 分开测试。同一蒸馏补丁不要给已合并版本重复加载 |
| 分块和排程 | [KJNodes](https://github.com/kijai/ComfyUI-KJNodes)、[YCNodes](https://github.com/yichengup/ComfyUI-YCNodes-MiniMax-H3) | 逐一测峰值、失败阶段、帧数、耗时和画面，额外加步也会增加算量 |
| 换更小的文字编码器 | [ClipProj 节点](https://github.com/nicolab28/ComfyUI-ClipProj) 与 [H3 投影](https://huggingface.co/NicoLab28/ClipProj-MiniMax-H3) | 指定 Qwen3-VL 4B 或 8B 与对应投影。未在本次应用实测，不能移用到 MAGI-2 |
| 多卡同任务 | [Raylight](https://github.com/komikndr/raylight)、[Comfy-H3-MultiStream](https://github.com/martonsagi/Comfy-H3-MultiStream) | 前者已见于 U21。后者[上游有三卡记录](https://github.com/martonsagi/Comfy-H3-MultiStream/blob/master/docs/performance.md)，未在本地复现 3×32 GB。MAGI-2 Stream 另用分镜头并行 |

测试加速时先用同一提示词、输入、随机种子、画幅、帧数及相同硬件做基准，分别报告首次运行和预热运行，检查输出有效且没有命中生成节点缓存。U01 同时换了多项参数，不适合直接做单因素比较。

## 版权

原创检查脚本与本说明采用 [MIT](LICENSE)。原始画布按 [Comfy Org MIT](templates/LICENSE) 保留，未包含第三方应用源码、私有流程、权重、账户或历史。[MiniMax H3 社区协议](templates/MiniMax-H3-COMMUNITY-LICENSE.txt) 另有限定地区、输出用途及商业授权条件。获取模板不会自动取得模型或商用许可。请先看[版本和许可说明](templates/README.md)。

## 一次查看整套已安装的工作流

在有权使用的本地或个人实例中，从本目录运行以下命令。换成实际工作流根目录和本机引擎端口。输出是参数索引，不能作为工作流执行。

```bash
python3 -B scan.py /root/ComfyUI/user/default/workflows --port 6006 --out ~/workflow-index.json
```

- 可以传入多个互不重叠的工作流根目录。仅处理 JSON，不运行图、不读取模型、不写回配置。未传 --port 时完全离线。给出端口时仅访问本机 ComfyUI 的 system_stats、object_info，读取显卡、版本与输入字段定义。无鉴权配置时不要公开端口。
- 每个 JSON 都有条目。非工作流文件、断链、超大文件、读取或解析失败会单独标记。全为有效图时返回 0，存在未完成项时返回 1，参数错误返回 2。报告须写在工作流目录外，不覆盖现有文件。
- mode 0 表示常规，2 表示静音，4 表示旁路。reach 只记录静态输出依赖，不推断实际分支是否执行。名为 links 的列表给出被上游连线控制的输入名。即使默认控件有值，连线可能覆盖它。子图作为独立范围列出。
- mapping 为 runtime 时，来自运行时输入顺序与控件数量匹配。known 来自常见节点的固定顺序。graph 来自图内的控件标识。indexed 表示只按位置保存。自定义前端可以改动控件顺序，关键配置应回看实际画布。主机安装了某插件不证明已使用该后端。
- 仅保留技术字段、模型文件名和短选项。程序会过滤凭据类字段、完整路径、长段文字和素材名。不要将原始索引直接公开，尤其要检查第三方工作流名、自定义选项和个人内容。检查程序依本目录 MIT 发布，模型与第三方图另循相应许可。

## RTX PRO 6000 的原生与快捷入口

2027-01-02 UTC，在同一 v9.56 应用选择 1 张 RTX PRO 6000 Blackwell Server Edition，设备报告 97,887 MiB，驱动 620.70.06，容器内存上限 110 GiB，ComfyUI 0.50.0，PyTorch 2.12.1+cu130。通过应用内终端核查两个工作流目录与运行时节点表。仅检查已安装配置，没有提交 H3 推理。

- ComfyUI 文件列表和目录的 122 条路径逐项匹配。其中图像 40、H3 专区 36、其他视频 17、功能 11、声音 10、超分 8。独立快捷目录还有 53 份 API 图，其中 U 类 23。175 份均解析成功，文件摘要无重复。这是两个目录的数量，不能推断插件内部所有模板也已列出。
- 共 5,250 个节点，常规 4,980、旁路 255、静音 15。5,508 是全机注册表条目数，不能当成已运行的节点数。13,259 条合并参数记录中，170 条是直连数值，723 条需根据上游求值。另有 1,451 个字段只能按位置辨认。为保护隐私，文字与素材字段有遮盖。
- 本次 U01–03 的原生基础和加速选择与 5090 D 上六份观察一致。两张卡不能保证换成相同权重，更不能说明自动换卡提速。同一台 96 GB 上，U03 画布加速版是 Euler / beta 10 步，加 2 个补步，LoRA 强度 1。快捷版是 Euler / simple 12 步，加 2 个补步，强度 0.75。U01 画布基础版用剪枝 INT8 加 NVFP4 编码器，快捷基础版用未标剪枝的 INT8 加 INT8 编码器。详见[参数对照与迁移](https://github.com/820m-alt/duaaaan/blob/main/docs/H3-to-MAGI2-Stream.md)。

用自己的索引打开离线浏览器，筛选类型、对比两个流程或导出 CSV。所有索引内容都会嵌入 HTML，输出仅供本人查看。不要公开上传。W 编号由目录参数顺序与文件排序决定，在另一台机器上应按任务与节点类型查找。

```bash
python3 -B build_dashboard.py ~/workflow-index.json --out ~/workflows.html
```

`graph-extra` 表示按图内标识补认种子控制项或排除末尾媒体上传控件。`linked_constants` 单独记载单跳数值，方便对照原控件。它不执行表达式、开关、远端服务或子图。现场记录用当时的扫描器与补充核查合并而成。新版本把这些规则纳入脚本，对敏感字段、LoRA 名称和常数来源进一步过滤，重新扫描的计数可能变化。
