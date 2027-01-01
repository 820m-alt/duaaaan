# MAGI-2 正式版 482B 单卡手册

**首选有实卡记录的配置是 RTX 4090 24 GB、本机约 64 GB 或更多可用主存、持续顺序读取接近 7 GB/s 的 NVMe SSD、Mamad 的动态专家权重。** 先用 5 秒、12.5 fps、16 步、有声的 896×512，再试 1280×720。磁盘有限时可在同一套节点改选 QTIP Mix。

本包只含独立编写的离线配置工具、公开文件元数据、示例提示词和说明。没有模型权重、第三方推理程序、原始工作流或第三方样片。默认只显示方案。工具不访问网络，不开机、不发起下载、不代为同意许可，也不提交推理。

**使用范围**　以下部署步骤仅面向有权使用的自有环境。正式版实行附条件的开放权重许可。营利机构的内部测试、宣传、商业部署及提供给第三方的远程生成，即使免费也须先检查并取得 Sand AI 明确的书面商业授权。个人工作区、客户自行下载或镜像内不含权重，都无法自动授权商业运营。[许可和对外服务核对表](RIGHTS.md)列明依据和申请范围。

## 1. 实卡证据

以下时间来自节点作者公开记录，采用 5 秒目标、12.5 fps、16 步、种子 42、完整 Wan 2.2 画面解码及有声输出。计时从运行请求到第一次生成的 MP4 完成。原作者记录的是 65 个计算帧，封装后的实际时长要看取整和尾帧处理。[逐项测试记录](https://github.com/mamad8c/ComfyUI-MAGI2-Mamad/blob/3d935c918392c71fdb098dbc1f1b3e1431da1ab6/docs/results.md#clips)及[720p 工作流](https://github.com/mamad8c/ComfyUI-MAGI2-Mamad/blob/3d935c918392c71fdb098dbc1f1b3e1431da1ab6/docs/workflows/720p.md#best-quality-16-steps)可供复核。

| 物理显卡 | 可用主存 | SSD 读速 | 896×512 | 1280×720 |
|---|---:|---:|---:|---:|
| RTX 4090 24 GB | 61 GB | 7.3–7.4 GB/s | 3 分 45 秒 | 7 分 43 秒 |
| RTX PRO 4000 24 GB | 24 GB | 7.4 GB/s | 5 分 54 秒 | 16 分 06 秒 |
| RTX 4000 Ada 20 GB | 71 GB | 6.4–6.5 GB/s | 9 分 26 秒 | 23 分 03 秒 |

- [官方分辨率表](https://github.com/SandAI-org/MAGI-2/blob/7d76568cc97cae2c9788b4173a9a31cbf7e2f91c/README.md#resolution-and-frame-rate)把 16∶9 的 540p 定为 896×512，720p 定为 1280×720。竖屏交换宽高。官方也支持 25 fps，表中耗时不能直接套用。
- [Mamad 的模型卡](https://huggingface.co/Mamad8/MAGI-2-experts-1-2-4-bit/blob/0a5f83eb31ea4a8ac06aff92d7aec9d7d384ea66/README.md)和[样片参数](https://github.com/mamad8c/ComfyUI-MAGI2-Mamad/blob/3d935c918392c71fdb098dbc1f1b3e1431da1ab6/samples/README.md#L41)把这组 4090 结果与 1/2/4-bit 动态专家方案对应起来。1.58 bit 指专家推理时的平均精度。整份模型仍占约 318 GB，按需要选择 1、2、4 位数据，保留全部专家。
- [权重对照表](https://github.com/mamad8c/ComfyUI-MAGI2-Mamad/blob/3d935c918392c71fdb098dbc1f1b3e1431da1ab6/docs/weights.md#what-is-different)另列 4090 的 QTIP 类别 896×512 用时 4 分 32 秒，未区分单一的 QTIP 2-bit 与 Mix 文件，不能将其作为某个具体文件或 720p 的承诺。
- 其他较低显存记录应区分原生硬件和软件限额。[RTX 3070 8 GB 的对照](https://github.com/JonathanColetti/Video-Model-Compressor/tree/07976ff57d3b234fd9da9d5ffbd3501de9c06d7f)用了 6 步。Mamad 表里标注上标的 8/12/16 GB 结果使用更大显存的显卡限额运行。当前可复核的完整 16 步、720p、有声实卡结果下探到表中的 20 GB。没有在本机复跑这些 GPU 基准。

## 2. 选择文件组合

下表为本工具按具体文件核对的十进制大小。最后一列是工程预留建议，包含缓存余量，需另外留出 Python 环境和成片空间。完整的版本、相对路径与 SHA-256 在 [sources.json](sources.json)。同一项目只选一行。

| 配置名 | 推理路径 | 文生视频所需源文件 | 建议模型与缓存空间 |
|---|---|---:|---:|
| `mamad158` | Mamad 动态 1/2/4-bit，全 Wan 解码 | 338.27 GB | 370 GB |
| `mamad-mix` | Mamad 加 QTIP 1.5 Mix，全 Wan 解码 | 133.37 GB | 175 GB |
| `mamad-q2` | Mamad 加 QTIP 2-bit，全 Wan 解码 | 157.53 GB | 200 GB |
| `turbo-mix` | Alisson 加 QTIP 1.5 Mix、TurboVAED | 132.41 GB | 170 GB |
| `turbo-q2` | Alisson 加 QTIP 2-bit、TurboVAED | 156.57 GB | 195 GB |
| `tela-exl3` | TELA 的 UD-EXL3-2.5，支持的架构包括 SM89 | 188.84 GB | 225 GB |
| `tela-nvfp4` | TELA 的 Dynamic-NVFP4，仅在模型卡指明的 Blackwell 设备上考虑 | 299.47 GB | 340 GB |

推荐 24 GB 先用第 1 行复现实测条件。如果硬盘只有约 180 GB 可用，改用第 2 行。两套 QTIP 方案都使用完整专家文件。Mamad 的 `quality` 和 `min_bits` 无法更改固定 QTIP 的精度。若低主存下把主干转到 SSD，Mamad 可能在 ComfyUI 的 `user` 目录一次写入约 19 GB，作者要求此目录至少有 29 GB 可用空间。基础 30 GB 系统盘容易不足，请把模型、运行目录和该目录安排到合适的数据盘。[主机说明](https://github.com/mamad8c/ComfyUI-MAGI2-Mamad/blob/3d935c918392c71fdb098dbc1f1b3e1431da1ab6/docs/your-pc.md#less-than-32-gb-of-ram)

第 4 至 7 行采用不同的运行时或解码器。没有取得这几行在物理 24 GB 上完全相同的 16 步、720p、有声实测。具体使用范围见 [TurboVAED 与 TELA](TURBO-TELA.md)。

## 3. 安装可复核的 Mamad 本机环境

以下示例使用 Linux 的 Bash、Python 3.12、NVIDIA 驱动 580 或更新版本、本地 NVMe、Git、curl、FFmpeg 与 ffprobe。进入本包根目录后执行。请把 `ROOT` 改成自己的空白工作目录路径。先确认机器和文件系统已经取得使用授权。

```bash
set -euo pipefail
export KIT="$PWD"
export ROOT=/mnt/nvme/magi2-local
export COMFY="$ROOT/ComfyUI"
export MODELS="$COMFY/models"
export NODE="$COMFY/custom_nodes/ComfyUI-MAGI2-Mamad"
export PROFILE=mamad158
mkdir -p "$ROOT"
nvidia-smi --query-gpu=name,memory.total,memory.free,compute_cap,driver_version --format=csv
df -h "$ROOT"
python3.12 "$KIT/plan.py" catalog
```

应能看到 RTX 4090 等可用设备、可用空间以及七份源文件组合。若改用 QTIP Mix，先设置 `export PROFILE=mamad-mix`。在确认许可后，获取固定版本的原始项目至个人目录。

```bash
git init "$COMFY"
git -C "$COMFY" fetch --depth=1 https://github.com/Comfy-Org/ComfyUI.git 908b255d84823bcd8449ce149bdd1ef3706a6490
git -C "$COMFY" checkout --detach FETCH_HEAD
git init "$NODE"
git -C "$NODE" fetch --depth=1 https://github.com/mamad8c/ComfyUI-MAGI2-Mamad.git 3d935c918392c71fdb098dbc1f1b3e1431da1ab6
git -C "$NODE" checkout --detach FETCH_HEAD
python3.12 -m venv "$ROOT/venv"
source "$ROOT/venv/bin/activate"
python -m pip install torch==2.12.1 torchvision==0.27.1 --index-url https://download.pytorch.org/whl/cu130
python -m pip install -r "$COMFY/requirements.txt" 'torch==2.12.1' 'torchvision==0.27.1'
python -m pip check
python -c 'import torch; print(torch.__version__,torch.version.cuda,torch.cuda.is_available())'
```

预期为 [ComfyUI v0.50.0](https://github.com/Comfy-Org/ComfyUI/releases/tag/v0.50.0) 与 [Mamad 2.9.7](https://github.com/mamad8c/ComfyUI-MAGI2-Mamad/blob/3d935c918392c71fdb098dbc1f1b3e1431da1ab6/pyproject.toml)。作者要求 ComfyUI 0.50 或更新，PyTorch 使用 CUDA 12.8 或更新。上面是按 [PyTorch 2.12.1 官方安装表](https://pytorch.org/get-started/previous-versions/)选择的 CUDA 13.0 组合，最后一个结果应为 True。它是待实卡验证的环境基线。独立安装能避免旧版 Preview 节点和依赖冲突。

### 准备权重

Mamad 提供交互式下载器。三种配置分别对应 `ours`、`mix` 和 `qtip`。运行后请核对所提示的路径、许可与容量。只选一种，避免同时下载大文件和分片副本。[下载器源码](https://github.com/mamad8c/ComfyUI-MAGI2-Mamad/blob/3d935c918392c71fdb098dbc1f1b3e1431da1ab6/download.py)和[文件位置](https://github.com/mamad8c/ComfyUI-MAGI2-Mamad/blob/3d935c918392c71fdb098dbc1f1b3e1431da1ab6/docs/weights.md#by-hand)。

```bash
python "$KIT/plan.py" files "$PROFILE" > "$ROOT/files.tsv"
case "$PROFILE" in
  mamad158) WEIGHT_SET=ours ;;
  mamad-mix) WEIGHT_SET=mix ;;
  mamad-q2) WEIGHT_SET=qtip ;;
  *) echo '此段仅用于 Mamad 节点' >&2; exit 2 ;;
esac
cd "$COMFY"
python "$NODE/download.py" --weights "$WEIGHT_SET"
python "$KIT/plan.py" check "$PROFILE" --models "$MODELS" --gpu 0
```

`files.tsv` 的列依次是目标路径、字节数、SHA-256 和固定来源。清单只含必须的源文件，下载器可能另提供低分辨率进度预览器或其他可选项。也可以让已获授权的下载工具按 TSV 自行准备文件，再用最后一条命令核对。对数百 GB 的文件做完整 SHA-256 校验需要时间。`--size-only` 只适合初查，无法确认内容一致。

Mamad 四份必需文件中，第一个是选择的单一扩散模型。其余三个固定为 `text_encoders/qwen3.5_27b_w4a8_int.safetensors`、`vae/wan2.2_vae.safetensors` 和 `magi2/ear_vae.pyt`。节点目录附带音频归一化统计，ComfyUI 自身提供该版本所用的分词器。不要把 Preview 的 NVFP4 文本权重或 Stable Audio Open 音频 VAE 填入这里。

### 启动与界面

```bash
cd "$COMFY"
python main.py --listen 127.0.0.1 --port 8188 --offline --disable-dynamic-vram
```

服务只监听本机。通过 SSH 使用时，可将本地 8188 转发到远端 127.0.0.1 的 8188。不要把未鉴权的推理入口公开。打开 `http://127.0.0.1:8188/`，在模板中选 **MAGI-2 Text to video, 16 steps**。左上角切换 **Graph / App** 就能使用画布或简化表单。默认主模板走另一个 8 步流程，请留意名称。[原生操作说明](https://github.com/mamad8c/ComfyUI-MAGI2-Mamad/blob/3d935c918392c71fdb098dbc1f1b3e1431da1ab6/docs/workflows/text-to-video.md)

## 4. 从本地模板生成配对工作流

在另一个终端设置相同的 `KIT`、`ROOT`、`NODE` 和 `PROFILE`，激活前面的虚拟环境。先读实际节点列表，再生成快捷页和 API 可用的文件。

```bash
curl -fsS http://127.0.0.1:8188/object_info -o "$ROOT/object_info.json"
python "$KIT/plan.py" build "$PROFILE" --node-dir "$NODE" \
  --object-info "$ROOT/object_info.json" --size 540p --seconds 5 --fps 12.5 --seed 42 \
  --out "$ROOT/jobs-01"
```

工具只读取本地已取得的 [API 模板](https://github.com/mamad8c/ComfyUI-MAGI2-Mamad/blob/3d935c918392c71fdb098dbc1f1b3e1431da1ab6/workflows/api/magi2_home_t2v_api.json)和[画布模板](https://github.com/mamad8c/ComfyUI-MAGI2-Mamad/blob/3d935c918392c71fdb098dbc1f1b3e1431da1ab6/workflows/magi2_home_t2v.json)，会先核对版本和文件摘要。若尚未启动引擎，可省略 `--object-info` 仅准备文件。指定 `--prompt-file 你的提示词.txt` 可替换示例文字。生成的文件留在个人工作区，不应随公共镜像分发。

| 生成文件 | 用途 |
|---|---|
| `*.ui.json` | 拖入 ComfyUI 原生画布，可以切换到 App |
| `*.api.json` | 完整的 ComfyUI 请求体，已含 prompt 和工作流元数据 |
| `queue.json` | 按准备顺序列出请求文件名。仅记录次序，不会自动提交 |

Mamad 配置固定 16 步、Euler、simple、denoise 1、CFG 1、无加速 LoRA、单条生成。使用 `quality=balanced` 和自动精度下限，动态专家方案由调度器按需分配 1/2/4 位。读盘、主存、显存与主干分配采用自动规划，保留自检。为匹配完整 Wan 解码，将 Decode 设为 `same as before`。可在 [Mamad 参数表](https://github.com/mamad8c/ComfyUI-MAGI2-Mamad/blob/3d935c918392c71fdb098dbc1f1b3e1431da1ab6/docs/reference/settings.md)和[取样器源码](https://github.com/mamad8c/ComfyUI-MAGI2-Mamad/blob/3d935c918392c71fdb098dbc1f1b3e1431da1ab6/engine/official.py#L810-L811)核对。检测到错误时先核对实际加载的专家文件，避免节点自动选用了其他已安装模型。

### 提交一次并核对结果

以下 POST 会实际使用计算资源。请只对已经授权的本机引擎操作。若已从画布点击运行，无需重复提交。

```bash
REQUEST=$(python -c 'import json,sys; print(json.load(open(sys.argv[1]))[0])' "$ROOT/jobs-01/queue.json")
curl -fsS -H 'Content-Type: application/json' --data-binary "@$ROOT/jobs-01/$REQUEST" \
  http://127.0.0.1:8188/prompt -o "$ROOT/receipt.json"
PID=$(python -c 'import json,sys; print(json.load(open(sys.argv[1]))["prompt_id"])' "$ROOT/receipt.json")
curl -fsS http://127.0.0.1:8188/queue
curl -fsS "http://127.0.0.1:8188/history/$PID"
```

收到 `prompt_id` 只表示引擎已接收。任务未完成时历史接口可能为空。完成后到 `$COMFY/output/video/MAGI-2/` 找本次生成的 MP4。用实际文件路径运行验收。

```bash
python "$KIT/check_result.py" "$COMFY/output/video/MAGI-2/实际文件名.mp4" \
  --size 540p --fps 12.5 --seconds 5
```

检查器会实际解码视频与音频，检查帧率、分辨率、时长差、双声道、44.1 kHz 和全静音。返回码 0 表示这些技术项通过，1 表示有异常，2 表示缺流、文件或解码错误。口型、环境音和动作对应关系仍需人工回放。下一次使用 `--size 720p --out "$ROOT/jobs-02"`，竖屏加 `--portrait`。切到 25 fps 时，生成和验收两端都要修改。

## 5. 上下文、队列和常见故障

- [4B / 8B 写作模型与任务队列](PROMPT-QUEUE.md)解释保留 Qwen3.5-27B 的原因、Ollama / LM Studio 接法、16,384 token 限制、多提示词和批处理。
- `plan.py build` 提示模板不同，先检查节点仓库实际提交号。升级后需重新核对模板字段和 SHA，不要拿另一版本图直接替换。原始文件不会被修改。
- 找不到 `MAGI2HomeKSampler` 时，检查 ComfyUI 版本及启动日志中的节点导入错误。确认下载路径真实位于运行实例的模型目录，重启或刷新模型清单。
- 显存不足时，先关闭其他占用 GPU 的语言模型，按单条、12.5 fps、896×512、短片验证。Mamad 可以调高 `keep_free_gb` 留余量，保持 `trunk_layers=-1`。减少步数并不能直接解决每一步的显存峰值。
- GPU 利用率低时，先看 `user/magi2_home/runs.jsonl` 的等待时间、容器内存上限及 SSD 读速。下载速度和本地连续读带宽是不同指标。作者在 32 GB 主存下估算每步需读约 80–90 GB 动态专家数据，QTIP Mix 约 102 GB。网络挂载或慢盘可能显著延长时间。[模型对照](https://github.com/mamad8c/ComfyUI-MAGI2-Mamad/blob/3d935c918392c71fdb098dbc1f1b3e1431da1ab6/docs/weights.md#what-is-different)

## 本包验证边界

2027 年 1 月 1 日 UTC 核对。五套 ComfyUI 配置共 80 组参数和连线检查，四个固定模板摘要、八种 TELA 命令组合、六种模拟显卡与驱动组合、两条任务清单以及媒体检查器已在 CPU 环境验证。另用 ComfyUI 0.50.0 的原生视频节点及核心验证器检查 40 组图，MAGI 节点只用接口占位，未导入其推理实现。16 步、720p 的结果必须与真实 24 GB 设备、帧率、时长、SSD 条件和解码器一并报告。未下载完整模型、执行真实 GPU 生成或发布应用。所有实卡时间均来自上游作者。

