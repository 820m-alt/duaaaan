# 24 GB 快捷创作 · H3 Desk 1.3

一张首帧、一段中文和一个种子就能使用自己的 ComfyUI 生成视频。页面支持选择 PNG、查看队列状态、播放和下载 MP4、保存 API 工作流。要改分辨率、其他模型或双参考，切到“更多参数”，再用原生画布。独立编辑器没有连接视频引擎时只提供文字和导出。

| 入口 | 功能 | 是否提交 |
|---|---|---|
| `./h3 start24` → [快捷页](http://127.0.0.1:18762/duaaaan-h3/quick.html) | 按本项目的 24 GB 首帧配方启动独立 ComfyUI | 打开页面不排队。点击“生成视频”才会提交单次任务 |
| [同一服务的原生 ComfyUI](http://127.0.0.1:18762/) | 右下角 H3 创作台 → 首帧 → 24 GB 实测参数 → 打开到 ComfyUI | 手动点击原生运行 |
| `python3 -B desk.py serve` → [编辑页](http://127.0.0.1:8778/) | 只编辑、检查、导出。可选接本机文字服务 | 不提交视频 |
| `python3 -B desk.py install --comfy "$H3_COMFY"` | 为已有安装增加画布助手。不会覆盖旧插件 | 装好后重启原有 ComfyUI，手动提交 |

[查看 3090 快捷页两次实测](evidence/README.md)。纸船采用 8B 文字，湖景来自网页选图。两次均解码 124 帧，浏览器下载的原片通过完整哈希校验。

## 第一次运行

使用已安装兼容 ComfyUI 和 GPU 版 PyTorch 的 Linux 主机。1.3 独立工具包解压到新目录，不要将整个 ZIP 直接塞进 custom_nodes。已有旧包请保留并改用新的工作区。没有附带第三方应用、权重或访问凭据。[模型许可与地区限制](templates/MiniMax-H3-COMMUNITY-LICENSE.txt)及[项目声明](NOTICE)独立适用。

```bash
# 在解压后的 h3-inspect 目录执行，替换为实际路径
sha256sum --quiet -c CHECKSUMS.txt
chmod +x ./h3
export H3_COMFY="$HOME/ComfyUI"
export H3_PYTHON="$H3_COMFY/.venv/bin/python"
export H3_MODELS="$H3_COMFY/models"
export H3_HOME="$HOME/h3-desk-13"
nvidia-smi
./h3 plan
```

确认是自己的显卡和模型目录，先看剩余空间。已有完整文件用 `./h3 check --verify`。缺件时阅读条款并在有使用权限的情况下执行 `./h3 fetch`，完整下载器会做 SHA-256 校验。不要重复下载。已核验的同一份权重可以直接复用。随后在同一终端执行。

```bash
./h3 validate --template i2v
./h3 start24
```

打开终端所示的 [快捷创作页](http://127.0.0.1:18762/duaaaan-h3/quick.html)。可用 `H3_PORT` 改端口。远端部署从本机用已授权的 SSH 转发，保持服务只监听本机。替换以下主机、用户和端口，不要公开 Jupyter、SSH 或原生服务的临时地址。

```bash
ssh -N -o ExitOnForwardFailure=yes -p PORT -L 127.0.0.1:18762:127.0.0.1:18762 USER@HOST
```

## 按第一条视频核对

1. 首次保留示例图和种子 3021。确认只有一张 CUDA 卡，六件模型尺寸相符。尺寸匹配不证明哈希正确。独立工作区留出输出、临时文件和系统缓存空间。
2. 单击“生成视频”，等本机队列显示结果。提交后可在原生 ComfyUI 查看进度。网页展示排队、处理、完成状态和耗时，不从时间估算百分比。刷新后可在相同浏览器标签页使用“继续查看任务”。它会检查已知任务，不能恢复服务重启后已经丢失的原生历史。原片保留在 `$H3_HOME/output/video`。
3. 换图建议使用内容居中的方形 PNG，不超过 16 MiB、2400 万像素，最长边不超过 8192。选择文件只做本机预览，提交时按内容命名上传，不覆盖其他文件。API 图不内嵌 PNG，换机器时按 114 号节点的文件名准备图片。
4. 遇到连接中断，先在原生队列、历史、输出目录确认状态，再决定是否重试。不要连续点击。结束后等队列空闲，再 Ctrl+C 停止程序。租用的服务器需另在平台关机。

固定组合为剪枝 FL2VA INT8 ConvRot、专用 Qwen3-VL-32B NVFP4 AWQ、Turbo 8 步、视频 VAE INT8 ConvRot、音频 VAE FP32 与升频器。六件约 42.72 GB。关闭上下文窗口和升频，0.4 MP、5 秒、1:1。输出约 640×640、124 帧、24 fps。入口使用 `--use-pytorch-cross-attention --cache-none --reserve-vram 2`，无需额外安装注意力扩展。快捷入口不接受非标准模型绑定。更换量化或使用同一程序的其他图，请用普通 `./h3 start` 和[画布助手](DESK.md)。

## 8B 文字服务是可选项

不准备助手时，直接写最终文字，或填“主体”和“动作”后用离线整理。已有可信任的本地 OpenAI 兼容服务时，先让它只监听回环地址。例子使用实际验证过的 llama.cpp b13895 和 Qwen3-8B Q4_K_M。使用自己有权使用的 GGUF 文件，见 [Qwen 参考](https://huggingface.co/Qwen/Qwen3-8B-GGUF)。

```bash
llama-server --model "$GGUF" --alias Qwen3-8B --offline --no-ui \
  --host 127.0.0.1 --port 18835 --ctx-size 4096 --parallel 1 \
  --gpu-layers 99 --threads 6 --reasoning off --seed 3160
```

同机另一终端执行 `python3 -B desk.py serve --port 18779 --llm-port 18835`，浏览器访问 http://127.0.0.1:18779/quick.html 。独立编辑器的 SSH 转发两端须使用同一端口。展开“分项写提示词”，填模型 ID `Qwen3-8B`，点击“本机润色”。保存最终文案，关闭占显存的文字服务，再用 `./h3 start24` 渲染。若语言服务在同机 CPU 上独立运行，也可用 `H3_DESK_LLM_PORT=18835 ./h3 start24`。只有点击润色才发送主体和动作，运镜和声音在本机拼回。

[五条文字返回](evidence/qwen3-8b-h3.json)来自 H3 创作台的实际接口。RTX 3090，服务已加载，四条通过，第五条修改了对白标签被拒绝。采样最高 5854 MiB，仅五个显存采样点，不是硬件下限。另做一次服务关闭检查，收到明确连接错误。Qwen2.5-1.5B 的试验见[较小模型对照](DESK.md)。8B 改写和 H3 视频自己的 32B 编码器分别工作，72B 未实测。

[3090、4090 和两种 5090 记录](evidence/README.md) · [完整模型清单](templates/README.md) · [更多部署方式](LAUNCH.md) · Powered by MiniMax H3
