# MAGI-2 Preview 小显存部署与验收

[回到首页](../README.md) · [可安装技能](../skills/magi2-low-vram/SKILL.md) · [Stream 工作流](../source/magi2-studio/examples/stream/) · [已有实测记录](../source/magi2-studio/docs/verification.md)

[下载四种显卡的配套包](https://github.com/820m-alt/duaaaan/releases/tag/preview-stream-kit-v1.1.0)，解压后先读 START.md。新环境仍需安装完整 Studio 和配套模型。

**先做离线检查，再开 GPU。** 这套快捷创作台和 ComfyUI 工作流针对 **MAGI-2 Preview 114B**。[Pro 旧试片](../evidence/pro-pilot/)能解码，但画面几乎全黑，未通过内容验收。单卡实测已覆盖 [RTX 3090](../evidence/rtx3090-stream/)、[RTX 4090](../evidence/rtx4090-stream/)、[RTX 4090 D](../evidence/rtx4090d-stream/)、[RTX 5090](../evidence/rtx5090-stream/) 和 [RTX PRO 6000 Blackwell 96 GB](../evidence/rtxpro6000-stream/)。其余型号要单独复验。H3 的 LoRA、编码器、加速节点及基准不能直接套用。482B 正式版与它的量化权重使用另一条技术和授权路线。

**先试 06 首帧模板。** [实测对照](../evidence/stream-96-cap24/)里，文生版出现额外字幕和变形，2 秒文生仅供流程测试。新版本的初始设置保留首帧、896×512、5 秒和种子 42。首帧更换或取消后，检查描述也已同步调整。若只要画面，用快捷台的「下载无声 MP4」，保留原有声母版。

## 1 · 按实际设备挑选实验

| 单卡 | 建议先试 | 现有证据与限制 |
|---|---|---|
| RTX 4090 D，24 GB | 06 雪林首帧，标准横屏、目标 5 秒、种子 42 | [实机报告](../evidence/rtx4090d-stream/)，62 GiB 主存、110 GiB 数据盘。视频 4.88 秒，有额外人声。仅限这个设置 |
| RTX 3090，24 GB | [启用 Ampere 兼容层](../ops/stream-ampere/)，Stream 06 首帧，标准横屏、目标 5 秒、种子 42 | [实机报告](../evidence/rtx3090-stream/)，90 GiB 主存，两个 API 实测。只装普通旧镜像仍缺兼容修改 |
| RTX 4090，24 GB | 先做算子与色条检查，再按相同 06 配方验证 | [普通 4090 单独实测](../evidence/rtx4090-stream/)，90 GiB 主存。两种接口都使用 RC4，没有混用 4090 D 结果 |
| 5090 / 5090 D，32 GB | 优先 Stream 06，标准横屏、5 秒。Lite 另装对比 | [RTX 5090 32 GB](../evidence/rtx5090-stream/) 在 90 GiB 主存、110 GiB 数据盘下已获两条 06 真片。5090 D 的 Lite 仅做环境恢复、节点和色条，不能从 5090 外推 |
| 48 / 60 / 80 GB | Stream 或 Lite，先文生再首帧，最后单测精修 | H800 80 GB 的 60 GiB 分配器限额仅为模拟，已通过图与色条。未测真实 60 GB 卡 |
| RTX PRO 6000 Blackwell，96 GB | Stream 06 雪林或 07 夜雨纸舟，896×512、5 秒 | [三次独立运行](../evidence/rtxpro6000-stream/)，驱动 595.71.05、主存 120 GiB，未设分配器上限。旧 Pro 8 步近黑试片仅供诊断 |
| 3 张 32 GB | [按镜头分别启动工作区](../ops/shot-lanes/)，每张卡有自己的进程、目录与端口 | 本实现没有单任务三卡分片。单任务按一张卡规划。不要把三卡容量相加，也不要让三个进程同时写同一份模型 |

**RTX 3090 简便安装**　如果你已经安装 Stream，先按[私人入口说明](../ops/stream-ampere/LAUNCH.md)核对旧环境和缓存目录。在仓库根目录执行以下命令。预检和建置都不触发权重下载。第二条只在第一次创建时执行。目录正确后，今后登录可以直接运行最后一行。

```bash
python3 -B ops/stream-ampere/launch.py
python3 -B ops/stream-ampere/launch.py --create
/root/autodl-tmp/ampere-private/ampere weights --verify
```

上述默认位置适用于 AutoDL。已有离线模型时可加 `--models /path/to/models`，已有 v1 升级包时可加 `--studio /path/to/magi2-studio-update`。完成建置后，启停、显卡检查、预检和生成按该入口说明操作。常规 `./studio start` 不自动选择此环境。

**RTX 3090 的额外检查**　原版 Stream 和普通 RC4 更新未必启用旧合成测试中的 Ampere 修正。参照[隔离安装方法](../ops/stream-ampere/)同时准备 ND 和 Qwen 兼容代码，保留原工作区，再做算子与整片测试。

同卡档位的主存、CPU 和 SSD 差别很大。本次 RTX 4090 D 通过 62 GiB 主存的特定配置。为了多留缓存余量，可选本地 SSD 与约 96–128 GiB 主存的机器，先读 cgroup 上限。此值是规划建议。低显存将一些计算和读盘移到主机，不能据此预测速度。三卡各跑一条会叠加主存和带宽压力，先用一条作基准。

## 2 · 从已有镜像或干净 Linux 开始

**只做离线盘点**可下载 [独立技能包](https://github.com/820m-alt/duaaaan/releases/download/preview-stream-kit-v1.1.0/magi2-low-vram-1.1.0.zip)，在解压后的 magi2-low-vram 目录里运行 `python3 scripts/preflight.py --edition stream --models /path/to/models`。包含五份清单。若用 RC4 当时的旧技能包，加 `--studio /path/to/magi2-studio` 指向已有 Studio 源码或完整升级包解压目录。

**已装社区镜像**时跳过克隆及 setup，在 `/root/magi2-studio` 检查 `cat edition.txt`、`./studio doctor`、`./studio weights --plan`。旧版镜像与 GitHub 最新功能可能不同。不要在原安装目录叠加另一套同名节点。

**新主机**使用 Linux x86_64、Python 3.12、Git、Bash。优先选择已带 PyTorch 2.12.1+cu130、TorchVision 0.27.1+cu130 的镜像。核对主机驱动和运行时。安装会在 Studio 同级目录创建 ComfyUI 和所需仓库，在空白父目录操作。只有权重清单检查可以在无卡、无 Torch 的机器上单独运行。

```bash
git clone --branch main --single-branch https://github.com/820m-alt/duaaaan.git
cd duaaaan
sha256sum --check --quiet SHA256SUMS.txt
# 已有目录请按真实位置指定。新主机示例使用独立的持久化目录。
export MAGI_HOME=/root/autodl-tmp/magi2-stream
export WEIGHTS_DIR="$MAGI_HOME/models"
python3 skills/magi2-low-vram/scripts/preflight.py --edition stream --models "$WEIGHTS_DIR"
```

普通 Linux 将 MAGI_HOME 改为有读写权限且空间充足的目录，重新登录后保持相同设置。预检仅用标准库。退出码 1 表示选定模型仍有缺件或未通过校验，空目录首次执行属预期。加 `--verify` 做实际 SHA-256 比对，`--json` 输出机器可读清单。此工具不会下载、启动服务或改写校验标记。

```bash
cd source/magi2-studio
./studio setup stream
./studio doctor
./studio weights --plan
```

Stream 包含约 94.34 GB 的 Lite 基础文件。没有内置适配器时还需约 197 MB，共 94,535,630,301 字节。另留缓存、分片、系统依赖和输出空间。确认无其他进程写同一目录，先检查 [组件与授权](../source/magi2-studio/docs/credits.md)，再选择一种途径。

- 已有缓存可用 `STUDIO_MODEL_CACHE=/path/to/cache ./studio weights --link-cache --plan` 查看候选，去掉 `--plan` 才会实际链接。保留原文件。
- 已有 Lite 文件可用 `./studio weights --reuse /path/to/lite/models --verify`。遇到缺少 LoRA 时查看 `--plan`，仅缺适配器可运行 `./studio weights --only adapter`。
- 需要补齐剩余权重时运行 `./studio weights --source cn`，官方站用 `--source hf`。中断后保持目标目录、版本和分段元数据不变。续传只计入匹配 SHA 和块大小的完整区间，禁止把 .part 更名当成品。之后再执行 `./studio weights --verify` 及 `./studio weights --plan`。

### 跨机器接续

如果磁盘上只有断点，先用技能脚本检查分段数与剩余空间。当前源码可用 `./studio weights --only core --resume-min-blocks N --source cn` 限制至少已有 N 个已记录区段，N 必须是核对后的正整数，不能把示例值照搬。若有可信完整同版文件，可用[分块核对和按需传输工具](../ops/preview-transfer/)核验已有数据并只补缺失区段。只有异机存在残缺文件时才用到它。旧镜像请先核对版本，详见 [部署清单](../source/magi2-studio/docs/commands-checklist.md)。

## 3 · 快捷界面与 ComfyUI

```bash
./studio start
./studio status
./studio validate
./studio gpu-check
./studio probe --wait
```

服务就绪需要等待。无 GPU 时可单用 `./studio start --portal` 管理模型或试分镜。服务默认仅监听本机。云端用控制台本次提供的 SSH 信息，在本地终端执行 `ssh -N -p PORT -L 127.0.0.1:6006:127.0.0.1:6006 root@HOST`。在私有终端用 `./studio key` 查看个人访问码。不要把访问码写入文档、截图或分享链接。

1. 打开 [快捷创作台](http://127.0.0.1:6006/)，确认首帧和描述一致。若要做另一条纯文字测试，先切换到文生，选择试跑、横屏、种子 42，再输入「微风吹起一张白纸，纸角翘起，再轻轻落回桌面。环境声只有纸张摩擦声。」在“三段分镜”预览、编辑、应用，提交后看进度、历史和下载。先检查首、中、尾帧及声音，再调整单一参数。
2. 在 [ComfyUI](http://127.0.0.1:6006/comfy/) 按 W。00 是两秒静音色条，01 文生试片，02 首帧图生，03 竖屏，04 精修，05 标准图生，06 为 5 秒雪林首帧。最新源码还增加 07 夜雨纸舟。旧版 RC4 从[独立包](https://github.com/820m-alt/duaaaan/releases/tag/preview-stream-96gb-v1.0.0)手动导入 07，使用 boat.png。手动导入用 `.ui.json`，程序提交用 `.api.json`。两入口的历史独立，共用设备。不要将 8188 暴露到公网。
3. 只有确认机器和权重就绪后才跑下方真片。标签不要重复。测同一份提示词和种子时，ComfyUI 可能复用采样或解码结果。下方命令先等两个队列都空闲，再专用无缓存模式启动。服务就绪后才可提交。检查 `$MAGI_HOME/benchmarks` 的 report.json、设备采样、工作流和成片。保存结果，在两端队列都空闲时执行 `./studio stop` 再 `./studio start`，检查 `./studio history` 和快捷成片下载。ComfyUI 0.46.0 的原生历史会在重启后清空。新版 Studio 可在「任务记录」→「找回原生影片」下载仍保存在内置原生模板目录的 MP4（包括 `PreviewStudio/check_00001_.mp4`）。该页仅查找文件，无法恢复工作流 JSON，重启前请单独导出。详见[找回说明](../source/magi2-studio/docs/api-usage.md#找回原生影片)。

```bash
./studio stop && STUDIO_COMFY_CACHE_NONE=1 ./studio start
# 等待 ./studio status 报告可用后再执行。请逐条看报告，失败时停止。
.venv/bin/python tools/benchmark.py examples/stream/06-snow-five.studio.json --require-no-cache --tag cold
.venv/bin/python tools/benchmark.py examples/stream/06-snow-five.studio.json --require-no-cache --tag warm
.venv/bin/python tools/benchmark.py examples/stream/06-snow-five.studio.json --require-no-cache --native --tag native
```

只把 `cache_audit.accepted=true` 且 `cached_nodes=[]` 的严格测试计入本组，跨入口比较 `engine_duration_s`。冷、暖指同一服务进程的首条和后续任务，未清空系统文件缓存。完成后在空闲时执行 `./studio stop && ./studio start` 恢复默认缓存。

色条、可加载的节点或成功的 HTTP 状态只证明对应环节。真片报告需列出设备、驱动、采样间隔、显存与主存峰值、冷暖起点、时长、声音强度及音画时差。查看完整画面与音频，核对内容和提示是否一致。用同条件多次测量后才评价速度。退出 Studio 不会关闭云实例，单独去控制台关机并复核存储计费。

## 4 · 加速、分镜与替代路线

- **Stream** 使用 ND 分层加载、NVFP4 存储、专用蒸馏 LoRA 和固定 8-NFE 时间表。24 / 32 / 48+ GiB 的注意力分块阈值分别为 32768 / 65536 / 131072。这是 [代码配置](../source/magi2-studio/tools/nd_profiles.py)，不代表实测收益。显存不足时清空任务后 `./studio stop`，再 `STREAM_SAFE=1 ./studio start`。不要一开始叠加 SageAttention、TeaCache、其他模型的 LoRA 或 LayerDiffusion。先用默认后端记录基线，再按硬件与算子支持逐项对照。
- **Qwen** 分两层。视频编码器固定使用该版清单里的 Qwen3.5-27B，Stream/Lite 用配套量化版。文字助手默认为离线规则，无须额外 GPU。已有本机兼容服务时可选 Qwen3-8B、较小的指令模型或其他按约定返回 JSON 的模型。使用真实服务的模型 ID。仅在主动改写时发文字。先卸载同卡的助手再生成，详见 [分镜接口与配置](../source/magi2-studio/docs/api-usage.md#可选的本机模型改写)。已实测本机 Qwen2.5 1.5B 文字改写。小模型可能改变主体，必须检查后才应用。
- **其他方案** 可比较 [FITQ 混合量化](../source/magi2-studio/docs/fitq.md)、[INT8 ConvRot](../source/magi2-studio/docs/int8.md) 和 [INT4 分页原型](../source/magi2-studio/docs/int4.md)。磁盘体积与最低显存是不同指标。INT4 会在 CPU 还原部分 INT8。FP8、快取和其他蒸馏版必须单独对齐基座、加载器、时间表和许可证。现有证据不足以把它们列为默认加速器。

## 5 · 独立复核画面

使用与推理相同的 Python 环境运行 `python tools/exposure.py /path/to/video.mp4`。新版的 benchmark 和样片打包也会检查曝光。全片平均灰阶不超过 8 且至少 95% 像素低于 16，标记 near_black。全片平均至少 247 且至少 95% 像素高于 239，标记 near_white。这是针对极端异常的筛查阈值。夜景、淡出或白底商品可能需要人工解释。标记会阻止本次结果自动作为合格样片，保留 MP4 和报告用于排查。普通创作可以自由输出黑场或白场。未被标记也要看主体、镜头、动作及声音。

如果出现近黑画面，先保存输出，随后可选用 [同次采样的 VAE 解码对照](../ops/stream-ab/README.md)。工具离线生成图，运行图会另耗一次 GPU 任务。该图不提供画质保证。

**Powered by Stability AI** · [音频解码器条款](../source/magi2-studio/licenses/Stability-AI-Community-License.txt) · [版权及范围](../NOTICE.md)。独立社区集成。Preview 的 Apache-2.0 标识不覆盖独立音频组件。商业使用前核对登记、营收与企业许可要求。正式版另见 [MAGI Model Community License](https://huggingface.co/sand-ai/MAGI-2/blob/main/LICENSE)。
