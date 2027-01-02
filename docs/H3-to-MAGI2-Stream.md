# 从 MiniMax H3 迁到 MAGI-2 Preview 114B Stream

**先用 06 雪林首帧复现已有结果，再换一张自己的图。** 保留主体、起始构图、动作方向、机位和环境声要求。重新建图，重新选模型、时长和采样方式。本文对应仓库的 `edition=stream`。Sand AI 的[官方 Preview 实现](https://github.com/SandAI-org/MAGI-2-preview/tree/f68a0f9bbccbea56e0177a9bd912abc3b18ffe61)和正式版 482B 各有独立配置。

## 界面里的“多角度”来自哪一组节点

在一次经授权的多功能应用检查中，目录里共 217 份画布和执行图。这包含同一功能的多个表示或版本，不能当成 217 个已验证模型。下表只整理选择项，未公开原应用代码、画布或个人记录。文件名与面板值不能证明已运行。

| 入口 | 看见的配置 | 本仓库怎样实现 |
|---|---|---|
| B05 多角度展示 | Qwen Image Edit 2509 FP8 scaled、Qwen2.5-VL-7B、Multiple-angles、8 步 Lightning | 把多角度拆成独立图片步骤。此 8 步变体未实测 |
| B13 一键多角度 | Qwen Image Edit 2509 FP8、7B FP8 scaled、图片 VAE、视角 LoRA 与 4 步 BF16 Lightning | [三份图片工作流](../evidence/rtx3090-angles/still-graphs/)，先做 PNG，再在 3090 上逐镜生成 |
| D14 多场景分镜 | FLUX.2 Klein 9B FP8 和 Qwen3 8B FP8 mixed，还包含另一套 9B 辅助模型 | 这些名称出现在图片和分镜环节，本项目未运行该图 |
| H3 视频生成 | 专用 Qwen3-VL-32B、剪枝 INT8 等多种组合 | [H3 专用工作区](../ops/h3-inspect/)，保持自己的模型、采样和许可 |
| MAGI-2 Preview 视频生成 | 使用自己的 114B NVFP4、配套 27B 和 8-NFE | [自建工作流与 3090 样片](../evidence/rtx3090-angles/) |

过滤后的文件参数中未找到能证明 72B 作为视频主干或编码器运行的文件名。无法由此排除外部模型服务、动态选择或其他版本的能力。希望保留使用习惯时，先用照片或图片工作流锁定构图，再让助手改写文字，最后交给对应的视频主干。三呆的视频节点不会直接读取图片专用 LoRA 或 H3 投影。

## H3 的操作在 Stream 里怎么做

| H3 常见操作 | Stream 对应操作 | 关键限制 |
|---|---|---|
| U03 文生，U02 图生或首尾帧 | 文生省略 `image`。图生用 `LoadImage → MAGI2TextEncode`，同时接 Wan2.2 VAE。可从 06 或 07 开始 | 只接一张静态首帧。没有强制尾帧，需连续动作时抽上一镜尾帧再生成下一镜 |
| U01 多参考，图、视频、音频或角色引用 | 先挑一张能表现构图和角色关系的图片，把运动和声音写入正向描述 | 当前快捷 API 未提供多参考、参考视频、参考音频、口型驱动或角色锁定。H3 的 `<Picture 1>` 标签没有绑定对象 |
| H3 的画幅、像素与帧数 | `draft` 为 480×272，`standard` 为 896×512。`aspect=tall` 交换宽高。用 `seconds` 设 1–10 秒，间隔 0.5 秒 | `width`、`height`、`fps`、`last_frame` 不是快捷请求字段。保留原生图里的 fps 连线 |
| H3 Turbo、Euler、beta、H3SigmaRefiner | Stream 用 `StudioPreviewEight` 同时提供引导器、Euler 采样器及 9 个噪声时间点，接入 `SamplerCustomAdvanced` | 基础阶段固定 8 次模型前向，无负向分支。省略步数会设为 8，显式传 10、20 或 25 会被拒绝 |
| 画面与音频引导、反向词 | 重点写进正向提示。基础阶段 `guidance_video` 与 `guidance_audio` 归一到 1 | 试跑和标准档会清空 `negative`。精修保留负向条件，只用于精修模型 |
| 潜空间升频，后段补步 | `refine` 先生成 896×512，释放基础模型，再用独立精修权重处理视频潜变量，目标 1920×1088、25 fps | 精修为 5 步 UniPC、shift 5、CFG 2、noise_level 220。音频沿用基础阶段。不能直接把已封装的 MP4 当作精修输入 |
| 固定种子，批量试镜 | `seed` 便于同一套模型和配置复查。`copies` 放在 `request` 外，1–4 个，种子依次加 1 | 每份图的 batch_size 仍是 1。相同种子不能跨模型复现同一角色或动作 |

[H3 原生模板与云端 U01–U03 图的区别](https://github.com/820m-alt/duaaaan/tree/main/ops/h3-inspect) · [Studio 请求和编图](https://github.com/820m-alt/duaaaan/blob/main/source/magi2-studio/backend/graph.py) · [Stream 组图](https://github.com/820m-alt/duaaaan/blob/main/source/magi2-studio/backend/stream.py) · [精修与分层节点](https://github.com/820m-alt/duaaaan/blob/main/source/magi2-studio/backend/lite.py)

**为什么两边填 5 秒会错位？** [H3 原生模板](https://docs.comfy.org/tutorials/video/minimax/minimax-h3)按 24 fps 向上对齐到 `17k+5` 帧，5 秒得到 124 帧，约 5.17 秒。Stream 基础视频在[固定版 ND 节点](https://github.com/neural-dreamer/comfyui-nd-magi2-offload/blob/6e1c64eff17e1cd631332336bbb72b6e6ab1a491/nodes_model.py#L112-L138)按 `4 × floor((round(25 × 秒数) − 1) / 8) + 1` 解出画面，5 秒得到 61 帧，按 12.5 fps 播放为 4.88 秒。剪辑按成片的真实时间码对齐。直接把 12.5 改成 25 会令同一批画面快放一倍。

## 画布上的 36 份 H3 专区流程怎么选

[原生与快捷索引的采集说明](../ops/h3-inspect/) · [对应的六份 Stream 预设](../ops/stream-presets/)

| 范围 | 画布的用途与观察 | 转到 Stream 时的做法 |
|---|---|---|
| W076–078 | 两套提示助手与一套 SelfLift 采样 | 用本地分镜助手拆动作，先关外部改写 |
| W079–084 | 多参考、首尾帧、文字各两套。基础为 res_multistep / simple 25，加速为 Euler / beta 10 再补 2 | 参考图取一张做首帧。文字直接用内置 01。保留 Stream 的 8-NFE |
| W085–091 | 换装、商品、参考、加速、续接和音频同步 | 商品可试 tall。多参考、精确换装和唇形同步需单独模型 |
| W092–098 | 潜空间放大、双卡、SelfLift、多阶段和长镜 | 基础出样后再决定精修。双卡画布不构成三卡支持证明 |
| W099–104 | Avatar、双阶段、动作迁移、高清和上下文 | story 写入三段动作。单图生成不能绑定原视频中的运动轨迹 |
| W105–111 | 长片、重制、替换、数字人、图像编辑与高清参考 | next 只接静态尾帧。剪辑时单查色差、跳帧和声音，不承诺无缝或 60 秒原生长片 |

其他 86 张画布和 30 份 API 图还包含图片、声音、功能与超分工具。可以在外部独立制作输入或做后处理。专用权重、私有封装和开关不能直接改名接入 Stream。

## 96 GB 环境中的 H3 快捷流程

**先按用途选。** 只用文字可从 W156 试起，已有首尾图用 W154，三图参考用 W153。比较画质时先统一片长、尺寸、输入和种子。若要迁到 Stream，只取第一张图和镜头描述。

2027-01-02 UTC 的 RTX PRO 6000 记录含 122 张 ComfyUI 画布和 53 份快捷 API，ComfyUI 0.50.0。快捷区 W151–W173 共 23 份 U 类流程，其中 15 份可识别主模型，7 份含封装节点，1 份为文字助手。574 个标为通往输出的节点均已注册。以下 `#` 是流程内的节点号。记录只保留输入端口名及部分参数，不能据此还原每条连线或判定全部动态分支。文件体积取自清单，不代表显存峰值。未实跑这些流程。

| 快捷 ID | 可复查的配置 | 使用时留意 |
|---|---|---|
| W156 / W155 · U03 文生 | 剪枝 FL2VA INT8、32B NVFP4。W156 #130/131 为 res_multistep、simple、25 步，#142/143 为前馈 2 块、注意力 4 块。W155 #132/133 为 Euler、simple、12 步，#144 为 FL2V Turbo 8-step，强度 0.75 | 都是 864×480、24 fps，#151 / #150 另配 2 个补步。时长相关浮点 #139 / #141 分别为 2 / 5，不能直接比较 |
| W154 · U02 首尾帧 | #139 已接首帧和尾帧。#142 剪枝 FL2VA INT8，#136 为 32B NVFP4。#132/133 为 res_multistep、simple、25 步，#149 另加 2 | #146 前馈分 2 块、阈值 4096，#147 注意力分 4 块。若只迁首帧，Stream 不再约束尾帧 |
| W153 · U01 多参考 | #136 接 3 个图片端口。#127 Ref2VA INT8 未标剪枝，#128 为 32B INT8，盘点大小分别 34.04 与 27.14 GB。#124 为 simple 25 步，#160 另加 2 | 画布 W079 #166 选剪枝版和 NVFP4，分别 20.97 与 15.69 GB。同一 U01 名称不能确定显存需求 |
| W157 / W158 / W159 · U06 | #620 均为剪枝 Ref2VA INT8。W157、W158 的 #728 均为 beta 8 步、#1315 另加 2。W157 #725 选 er_sde，#710 选 Ref2V 4-step，强度 0.75。W159 #728 为 beta 28 步 | W157、W159 各接 9 个图和 3 个音频端口。W158 仅接 9 个图，#710 列出跨任务 FL2V 8-step，#718 模型开关选 2，无法确认该 LoRA 生效 |
| W160 / W170 · U06 / U30 | #3939 / #301 为 Singularity Ref2VA v1.3 的未标剪枝版 / 剪枝版。前者 er_sde、simple 8 步加 1，后者 Euler、simple 6 步，另有 #94 加 2、#99/100 切分。#3968 / #121 均选 sol-attn，tau 1.3 | #3951 / #214 的 Semantic Bridge 权重在盘点里无同名记录，需复查实际加载。W160 #3956 空间分块 256、重叠 64，输出至 CPU |
| W161 · U08 融合模型 | #24 选 fused RefDelta Turbo8，Sage 设 auto。#30 手动给 5 个噪声值，形成 4 个区间。#83 给升频阶段 simple 1 步、denoise 0.2 | 文件名中的 8 和升频器的 1 都不能代表全程调用次数 |
| W165 / W167 · U17 / U24 | #236 / #258 均选 FL2VA 与 Ref2VA 的 b25–49 混合 INT8。W165 #124 的步数来自连线，#184/185 可见 8 和 4。W167 #123/124 为 Euler、simple 8 步，#188 在第 5 步切分，#271 另延长 1 | 两图都有 #125、#175 两个采样节点。仅凭两个输入数不能断定总步数或拆分顺序 |
| W166 / W173 · U22 / U32 | 同为 b25–49 混合。#397 / #79 均为 SelfLift、CFG 1、第 6 步切换，低分辨率比例 0.6 / 0.5。前者 #261 为 beta 10 步，#332 选 sol-attn。后者 #76 为 simple 8 步，#77 另加 1，#82 TST、#85 SolAttn | W166 #411 的 DMAD 混合 LoRA 与风格 LoRA 分别启用 0.8、0.45。W173 #90 启用严格标签，未见音频输入端口连线。不可把两者当作同条件测速 |

- **文字助手。** W151 #14 为 Qwen3.8-27B Q4_K_M 与 BF16 视觉投影，上下文 8192，关闭思考。#15 最多 2048 token、温度 0.7、top_p 0.9、top_k 20，配置为完成后卸载。W164 #225/226 也有该助手，#128 另载 H3 专用 32B。#181 的 Gemma 在盘点中无同名记录。W124 #29 是 H3 图像模型，另有 #5 的 9B 和 #7 文字生成节点，不能据此推断视频编码器可替换。
- **封装与长片。** W152 #319–321 及 W162/163、W168/169、W171/172 各自的一对封装节点未披露内部模型。W162、W168、W171 的 #59 接四个 15 秒片段，分别 0.1、0.4、0.6 MP。对应的 W163、W169、W172 接前段视频和一个新片段。不要把拼接描述成单次原生 60 秒生成。
- **插件与权重分开核实。** KJNodes 负责注意力和前馈分块，YCNodes 的 H3SigmaRefiner 修改采样时间表，追加的 2 步常设为 0.65 到 0 的余弦分布。它们不能替代 Stream 的独立精修模型。W153 #159、W155 #149、W156 #145 等选了 Comfy Kitchen attention，原生文档提示与 INT8 ConvRot 有兼容风险，应先核对实际后端。仅画布 W093 #3884 可见 Ray 初始化设 2 卡、Ulysses 2、FSDP 关，未验证双卡运行。

## 模型和加速器

- **文字助手和生成编码器分开。** 普通 Qwen 8B 可改写文字。H3 使用专用 Qwen3-VL-32B，社区的 8B 方案需另有投影或适配器。Stream 固定使用配套 Qwen3.5-27B NVFP4、Preview NVFP4 主模型、Wan2.2 视频 VAE、Stable Audio Open 音频解码器和专用 8-NFE LoRA。快捷请求中的 `encoder=cpu` 不会切换 Stream 的自动加载策略。[模型清单](https://github.com/820m-alt/duaaaan/blob/main/source/magi2-studio/resources/models-lite.json) · [适配器说明](https://huggingface.co/feifeibear/MAGI-2-Preview-Distill-LoRA)
- **减步与省显存分开。** 专用 LoRA 和固定时间表共同减少前向次数。加载器校验 224 组增量，拒绝已挂其他权重补丁的模型。H3 Turbo、QAD、H3 上采样器和 H3 专用分块节点不能沿用。ND 按层读取权重，把部分压力转给主存与 SSD。24、32、48 GiB 及以上三档的注意力分块阈值依次为 32768、65536、131072 个 token。显存不足可试 `STREAM_SAFE=1`，3090 优先使用[已测的 Ampere 入口](https://github.com/820m-alt/duaaaan/blob/main/ops/stream-ampere/LAUNCH.md)。[采样实现](https://github.com/820m-alt/duaaaan/blob/main/source/magi2-studio/tools/stream_nodes.py) · [分档](https://github.com/820m-alt/duaaaan/blob/main/source/magi2-studio/tools/nd_profiles.py)
- **先用默认注意力。** [锁定版 ND](https://github.com/neural-dreamer/comfyui-nd-magi2-offload/tree/6e1c64eff17e1cd631332336bbb72b6e6ab1a491)支持可选 KJ Patch Sage Attention 或 Model Attention Backend。要比较时复制原生画布，在基础模型加载器之后单独试一种，查看 `[MAGI-2] attention backend` 日志确认是否回退。精修模型要单独接。快捷 API 没有后端选择字段。三张卡建议[按独立镜头分工](https://github.com/820m-alt/duaaaan/tree/main/ops/shot-lanes)，当前 Stream 没有三卡合算一镜的实现。

## 从配方到剪辑

在已登录的 Studio 工作区使用下面的 06 首帧请求。内置图片可用时可直接预检。换图先 `POST /api/upload/image`，以表单字段 `image` 上传静态 PNG、JPEG 或 WebP，将返回的 `name` 填入配方。

```json
{
  "request": {
    "prompt": "清晨的雪松林中，一只赤狐向右缓步前行。低机位镜头平稳跟随，阳光照亮它背上的绒毛。它停下脚步，抖动耳朵，慢慢回头。近处是轻柔的踩雪声，远处有松涛，无配乐，无旁白。",
    "image": "snowline.png",
    "preset": "standard",
    "aspect": "wide",
    "seconds": 5,
    "steps": 8,
    "seed": 42
  }
}
```

1. `GET /api/status` 确认 `edition=stream`、节点、显卡与权重。精修另查 `models.full.missing`。可先用 `POST /api/director` 预览三段草稿。这个接口**不套 request**，`image` 是布尔值。默认离线拆分，只有显式指定 `action=rewrite` 才调用已配置的同机助手。检查 `source` 与 `warning`，人工确认后把 `prompt`、`story`、`seconds` 放入生成配方。三段按总时长的 30%、40%、30% 写入同一镜头的提示词，不保证按秒执行。
2. 同一配方先发 `POST /api/recipe` 查看规范化结果，再发 `POST /api/workflow` 获取可执行图，或发 `POST /api/editor` 获取可编辑画布。三者均不入队。`.studio.json` 用于快捷台，`.ui.json` 用于画布，`.api.json` 用于原生接口。
3. `POST /api/tasks` 收到 202 表示入队。超时重试沿用相同请求和 `Idempotency-Key`。轮询 `GET /api/tasks/{id}` 至 `done`，从 `GET /api/tasks/{id}/output` 下载。新版可用 `GET /api/tasks/{id}/output/silent` 直接拷贝画面并移除全部音轨，限符合条件的已完成 H.264 生成任务，最大 256 MiB。原生画布影片另查 `GET /api/native-files`，找回 MP4 不会恢复画布。 [接口实现](https://github.com/820m-alt/duaaaan/blob/main/source/magi2-studio/backend/app.py) · [无声封装](https://github.com/820m-alt/duaaaan/blob/main/source/magi2-studio/backend/silent_video.py) · [抽尾帧与快剪](https://github.com/820m-alt/duaaaan/blob/main/ops/shot-lanes/EDIT.md)

## 已试过的接镜方案

从 06 雪林的最后一帧接拍，[下载包](https://github.com/820m-alt/duaaaan/releases/tag/stream-presets-v1.0.0)中 follow/next 取种子 46。96 GB 上 Studio API 单次引擎 183.942 秒，设备峰值 17,235 MiB。实测抬爪和右行可见，跨枝不明显，原声朗读了提示词。建议先检查无声双镜，再自行决定是否使用第二镜音轨。[原片测量、接缝与限制](https://github.com/820m-alt/duaaaan/tree/main/evidence/rtxpro6000-stream)

## 如何判断迁移成功

本次离线重建仓库 Stream 01–07 共七份执行图，除 14 号保存文件前缀外，均与随包原生图一致。实际运行请逐项验收画面、动作、声音和计时。色条自检只检查媒体链路。单卡测速时固定输入与种子，以 `STUDIO_COMFY_CACHE_NONE=1` 启动 Stream，再用 [benchmark.py](https://github.com/820m-alt/duaaaan/blob/main/source/magi2-studio/tools/benchmark.py) 加 `--require-no-cache` 验证。磁盘页缓存仍可能影响耗时，分开记录首次和后续任务。

[已有 96 GB 实卡记录](https://github.com/820m-alt/duaaaan/tree/main/evidence/rtxpro6000-stream)中，06 雪林两次都出现了额外人声，狐狸回头不明显。07 纸舟的出租车方向与要求相反，原音出现节拍。对动作或声音要求严格时，先缩减到一个明确动作，检查首、中、尾帧，再决定是否重跑或用无声副本配音。

Powered by Stability AI · [各组件授权](https://github.com/820m-alt/duaaaan/blob/main/source/magi2-studio/docs/credits.md)
