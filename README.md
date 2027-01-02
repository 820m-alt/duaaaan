# MAGI-2 Preview · 一张 3090，三个机位

同一只雪林赤狐，试试侧面跟拍、转向镜头和高位俯拍。三段视频都由 **单张 RTX 3090 24 GB** 在原生 ComfyUI 逐镜生成。先拿现成的 PNG 试一镜，再换成自己的照片。你可以直接编辑节点，也可以用快捷创作台。

[下载样片与画布](https://github.com/820m-alt/duaaaan/releases/tag/magi2-3090-views-v1.0.0) · [从零安装](#从零安装) · [直接打开 ComfyUI](ops/magi-comfy/) · [多机位教程](ops/multi-angle/) · [27B 与剪枝](docs/TEXT_ENCODER.md) · [五张卡实测](#单卡实测)

<table>
<tr>
<td width="33%"><a href="evidence/rtx3090-angles/view-01.mp4"><img src="evidence/rtx3090-angles/view-01.webp" width="100%" alt="赤狐 · 侧面跟拍"></a></td>
<td width="33%"><a href="evidence/rtx3090-angles/view-02.mp4"><img src="evidence/rtx3090-angles/view-02.webp" width="100%" alt="赤狐 · 转向镜头"></a></td>
<td width="33%"><a href="evidence/rtx3090-angles/view-03.mp4"><img src="evidence/rtx3090-angles/view-03.webp" width="100%" alt="赤狐 · 高位俯拍"></a></td>
</tr>
<tr>
<td><b>01　侧面跟拍</b> · 297.939 秒<br><a href="evidence/rtx3090-angles/snow-views/angle-01.ui.json">画布</a> · <a href="evidence/rtx3090-angles/view-01.mp4">成片</a> · <a href="evidence/rtx3090-angles/view-01.json">记录</a></td>
<td><b>02　转向镜头</b> · 296.502 秒<br><a href="evidence/rtx3090-angles/snow-views/angle-02.ui.json">画布</a> · <a href="evidence/rtx3090-angles/view-02.mp4">成片</a> · <a href="evidence/rtx3090-angles/view-02.json">记录</a></td>
<td><b>03　高位俯拍</b> · 292.113 秒<br><a href="evidence/rtx3090-angles/snow-views/angle-03.ui.json">画布</a> · <a href="evidence/rtx3090-angles/view-03.mp4">成片</a> · <a href="evidence/rtx3090-angles/view-03.json">记录</a></td>
</tr>
</table>

[看三镜剪辑 · 14.64 秒](evidence/rtx3090-angles/snowline-3-shots.mp4)　[三张首图](evidence/rtx3090-angles/snow-views/input/)　[单卡参数与限制](evidence/rtx3090-angles/)　[五个模型文件](docs/COMFY.md#模型放哪里)

三镜均为 896×512、8 步，每镜请求 5 秒，实际 61 帧、4.88 秒。动图缩小并降帧，MP4 为无声直拷。每个镜头的动作和种子不同，不能用来证明速度差异。**图片与视频分开运行**。样片的换角度首图由另一张 RTX 5090 D 预制。用随包首帧或自己的照片，3090 视频阶段只需安装下方 MAGI-2 Preview 组件。

## 先选对模型

**本教程使用 114B Preview**，每个 token 激活约 6B 参数。主模型以 NVFP4 存储，ND 节点从主存逐层送往显卡。文字由专用 Qwen3.5-27B 编码，8-NFE 蒸馏 LoRA 与采样时间表配套使用。模型文件合计约 94.54 GB，需另留系统、缓存与输出空间。

| 需求 | 从哪里开始 |
|---|---|
| 已装兼容 ComfyUI，想直接看图 | [打开节点说明和五件文件清单](docs/COMFY.md)。先核对 ND、StudioPreviewEight 和实际模型路径 |
| 一张 24 GB 3090 | 参考下方 Ampere 入口。成功环境有 90 GiB 主存、130 GiB 数据盘 |
| 4090、5090 或更大显存 | 按下方安装 Stream，启动后选择 06 |
| 用 8B 写分镜 | [RTX 3090 上先写文字、再给 MAGI 生成](evidence/director/3090/) · [27B 与 62 层实验](docs/TEXT_ENCODER.md) |
| 想用正式版、多参考或研究另一套模型 | [482B 研究](research/MAGI-2-482B-技術核查.md)。正式版的 27B 指每个 token 激活量，无法直接套用本页的权重和计时 |

## 从零安装

Linux x86-64、Python 3.12、Git、Bash、NVIDIA 驱动。我们的实测环境采用 PyTorch 2.12.1+cu130 和 ComfyUI 0.46.0。使用独立目录，不把 ND 与另一套注册同名模型的 MAGI 节点装到一起。已有模型请先检查，避免重复下载。

```bash
git clone --depth 1 https://github.com/820m-alt/duaaaan.git
cd duaaaan
export PROJECT="$PWD"
export MAGI_HOME="$HOME/magi-preview"
export WEIGHTS_DIR="$MAGI_HOME/models"
mkdir -p "$WEIGHTS_DIR"
nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv
df -h "$WEIGHTS_DIR"

cd "$PROJECT/source/magi2-studio"
command -v python3.12
PYTHON="$(command -v python3.12)" ./studio setup stream
./studio doctor
./studio weights --plan
```

默认安装会在 `source/` 下准备固定版本的 `ComfyUI`、`comfyui-nd-magi2-offload` 和 `magi2-studio/.venv`。若之前设置过 `COMFY_DIR` 或 `INSTALL_PARENT`，先核对路径，避免选到自用的其他版本。

将 WEIGHTS_DIR 指向自己的模型库或空目录。第一次运行会提示缺件。核对[许可及来源](source/magi2-studio/docs/credits.md)后，**只对缺件执行** `./studio weights --source hf`。也支持 `--source cn`。若复用已有目录，按[缓存检查](docs/LOW_VRAM.md)操作。准备完成后执行 `./studio weights --verify`。重新打开终端时保留相同的环境变量。

### RTX 3090 单卡启动

**只开画布，直接选三机位**　按[原生入口](ops/magi-comfy/)执行一次带 `--views` 的初始化，再用 `--run` 打开 8189 端口。按 W 选 MAGI-2 Views → angle-02，核对 21 号节点的首帧。

**需要快捷台和历史记录**　用下方 6006 端口的 Studio 入口。两种入口选一种，保持单卡队列独占。

用 Ampere 兼容路径处理 FP8 比例尺、Qwen 权重读取和音频加载。首次在同一终端执行下方命令，创建独立运行目录，原模型不动。已建立过则从 `A=` 那一行开始。

```bash
cd "$PROJECT"
python3 -B ops/stream-ampere/launch.py --create \
  --studio "$PROJECT/source/magi2-studio" \
  --legacy "$PROJECT/source/magi2-studio" \
  --comfy "$PROJECT/source/ComfyUI" \
  --models "$WEIGHTS_DIR" --out "$HOME/magi-3090"
A="$HOME/magi-3090/ampere"
"$A" weights --verify
"$A" gpu-check
"$A" start
"$A" status
"$A" key
```

[已有安装的 3090 使用说明](ops/stream-ampere/LAUNCH.md) · [兼容修改及回退](ops/stream-ampere/README.md)

### RTX 4090、5090 和 RTX PRO 6000

```bash
cd "$PROJECT/source/magi2-studio"
./studio gpu-check
./studio start
./studio status
./studio key
```

### 在 ComfyUI 运行

1. 确认状态已就绪。打开本机 [Studio](http://127.0.0.1:6006/)，只在本机使用终端显示的访问码。要直接看节点，进入 [原生 ComfyUI](http://127.0.0.1:6006/comfy/)。
2. 按 W 选择 **MAGI-2 Studio → 06**。也可以下载上面的 `.ui.json`，把对应首图放到该工作区的 input 后拖入。下载 GitHub 文件要保存原始 JSON，不要保存网页。
3. 第一条用 896×512、5 秒、种子 42。保留 StudioPreviewEight 的三个输出，点击运行。通过队列检查进度，在 SaveVideo 预览、下载成片。
4. 换自己的图时，让文字节点和潜变量节点的宽高相同。先只改一个动作或机位。要做第二镜，试试[取上一镜尾帧](ops/stream-presets/README.md)和[无声直拷拼接](ops/shot-lanes/EDIT.md)。

[全部原生画布和 API](source/magi2-studio/examples/stream/) · [分镜预设包](https://github.com/820m-alt/duaaaan/releases/tag/stream-presets-v1.0.0) · [雪林双镜成片](evidence/rtxpro6000-stream/fox-pair-silent.mp4)

<a id="已完成的實體單卡測量"></a>

## 单卡实测

同一雪林首帧，896×512，种子 42，8 次单分支前向。表中为引擎事件秒数，显存列为两条任务中较高的全设备采样值。RAM 是容器主存上限。每个入口每卡只跑一次，未清系统页缓存。不能据此推断最低硬件要求或入口之间的加速比。

| 点击型号查日志与样片 | 显存 | 主存 | 快捷台 | 原生 API | 设备采样峰值 |
|---|---:|---:|---:|---:|---:|
| [RTX 3090](evidence/rtx3090-stream/) | 24 GB | 90 GiB | 355.755 s | 303.630 s | 15,706 MiB |
| [RTX 4090](evidence/rtx4090-stream/) | 24 GB | 90 GiB | 223.119 s | 200.156 s | 15,890 MiB |
| [RTX 4090 D](evidence/rtx4090d-stream/) | 24 GB | 62 GiB | 291.071 s | 271.801 s | 15,514 MiB |
| [RTX 5090](evidence/rtx5090-stream/) | 32 GB | 90 GiB | 222.263 s | 165.241 s | 16,072 MiB |
| [RTX PRO 6000](evidence/rtxpro6000-stream/) | 96 GB | 120 GiB | 207.486 s | 158.534 s | 17,919 MiB |

4090 D 快捷端是 RC3 的 05 改为 5 秒，原生端用 RC4 的 06。3090 另一次独立启动验证见原机报告。48、60 和 80 GB 未获得这套同条件完整计时。多张卡请参考[按镜头分工](ops/shot-lanes/)，现有实现没有让三张 32 GB 合算一个 96 GB 镜头。

## 其他题材与原片观察

<table>
<tr>
<td width="50%"><a href="evidence/rtxpro6000-stream/fox-silent.mp4"><img src="docs/media/fox.webp" width="100%" alt="雪松林里的赤狐向右走，阳光从背后穿过树林"></a></td>
<td width="50%"><a href="evidence/rtxpro6000-stream/rain-silent.mp4"><img src="docs/media/rain.webp" width="100%" alt="夜雨中的折纸小船随水波轻晃，远处霓虹映在街道上"></a></td>
</tr>
<tr>
<td><b>06　雪林赤狐</b> · 种子 42<br><a href="source/magi2-studio/frontend/public/snowline.png">首帧</a> · <a href="source/magi2-studio/examples/stream/06-snow-five.ui.json">画布</a> · <a href="evidence/rtx3090-stream/fox-silent.mp4">3090 成片</a> · <a href="evidence/rtx3090-stream/comfyui.json">3090 日志</a></td>
<td><b>07　夜雨纸舟</b> · 种子 603<br><a href="source/magi2-studio/frontend/public/boat.png">首帧</a> · <a href="source/magi2-studio/examples/stream/07-rain-five.ui.json">画布</a> · <a href="evidence/rtxpro6000-stream/rain-silent.mp4">96GB 成片</a> · <a href="evidence/rtxpro6000-stream/rain.json">运行记录</a></td>
</tr>
</table>

两张动图从 RTX PRO 6000 96GB 的原片缩小并降帧，点图看 896×512 无声 MP4。原片各 61 帧、12.5 fps、4.88 秒。雪林原声出现额外人声，纸船原声有节拍，出租车方向也与描述不符。[逐项观察](evidence/rtxpro6000-stream/README.md)

## 其他工作流

想单独使用 MiniMax H3，可打开 [H3 快捷创作与 24 GB 本地部署](ops/h3-inspect/QUICK.md) 和 [四种显卡实测](ops/h3-inspect/evidence/)。两套模型使用独立的节点与权重。

## 参与和复现

复现时请附卡型、驱动、主存、模型修订、采样参数和实际故障阶段。不要上传密码、令牌、私人数据和签名链接。可使用[只读检查技能](skills/magi2-low-vram/SKILL.md)或[运行记录工具](source/magi2-studio/tools/benchmark.py)。

本项目独立集成 [Sand AI Preview](https://github.com/SandAI-org/MAGI-2-preview)、[ND 逐层卸载](https://github.com/neural-dreamer/comfyui-nd-magi2-offload)、[feifeibear 蒸馏](https://github.com/feifeibear/MAGI-2-Preview-Distill) 和 [ComfyUI](https://github.com/Comfy-Org/ComfyUI)。[组件许可](NOTICE.md) · [实验与工具目录](docs/PROJECTS.md)

Powered by Stability AI　音频解码组件另受 [Stability AI Community License](source/magi2-studio/licenses/Stability-AI-Community-License.txt) 约束。
