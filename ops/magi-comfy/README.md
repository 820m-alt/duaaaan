# 直接打开原生 ComfyUI 画布

给单张 NVIDIA 显卡使用。保留已有环境和权重，在一个全新的目录注册 ND、StudioPreviewEight、检查节点及示例。此入口只启动本机 ComfyUI。需要快捷台、访问码与任务历史时使用[首页的 Studio 入口](../../README.md#rtx-3090-单卡启动)。两个入口各有自己的 input、output、user 和队列，不要同时占用一张卡。

## 一次性准备

先按[安装段](../../README.md#从零安装)完成 `./studio setup stream` 和五件权重的校验。下面是使用默认目录的 Linux Bash 示例。已有安装按实际路径调整，例如将 `WEIGHTS_DIR` 设为之前已校验的 `ampere-private/home/models`。固定版本为 Python 3.12、ComfyUI a277b5bf、ND 6e1c64ef、配套 Studio 工具与 [NVFP4 模型清单](../../docs/COMFY.md#模型放哪里)。不要在旧的自用 ComfyUI 上强行降级。

```bash
# 在完整仓库根目录执行
export PROJECT="$PWD"
export WEIGHTS_DIR="${WEIGHTS_DIR:-$HOME/magi-preview/models}"
S="$PROJECT/source/magi2-studio"
PY="$S/.venv/bin/python"
WORK="$HOME/magi-comfy-3090"
CMD=("$PY" -B "$PROJECT/ops/magi-comfy/launch.py"
     --comfy "$PROJECT/source/ComfyUI" --studio "$S"
     --models "$WEIGHTS_DIR" --workspace "$WORK")
# 如果 LoRA 仅随旧版 Studio 安装，改为该安装的根目录
if test -f "$S/resources/adapter/lora_v2_8nfe.pt"; then CMD+=(--adapter-root "$S"); fi

"${CMD[@]}" --init --verify --ampere \
  --nd "$PROJECT/source/comfyui-nd-magi2-offload" \
  --views "$PROJECT/evidence/rtx3090-angles/snow-views"
```

- `--verify` 逐文件读盘核验 SHA-256。省略时校验 LoRA 的 SHA-256，其余四件仅检查长度，不能视作完整校验。已核验的同一文件可复用。需要空间存放依赖与缓存，程序不下载模型或更改权重。
- `--ampere` 用于 3090 等 Ampere 卡，适配 NVFP4 比例尺、文字权重读取和音频加载。4090、5090 等在新工作区初始化时去掉它。此入口的实卡测试范围见[记录](../../evidence/rtx3090-angles/)。
- `--views` 可省略。用随包目录初始化时额外安装三张首帧和三个工作流。先核对包的 SHA-256，勿混入陌生画布。
- 默认使用完整 64 层文字路径。`--tap62` 是[单独实验](../qwen-62/)，仅在新工作区初始化时选择。保留原工作区即可回退。
- LoRA 已在模型目录的 `loras/` 时无需给 `--adapter-root`。该选项只指向包含 `resources/adapter/lora_v2_8nfe.pt` 的目录。程序拒绝不相容的核心与已有额外搜索配置，避免加载其他同名节点。

## 旧安装与更新包

若 RC4 脚本来自更新包，虚拟环境和适配器可能留在原安装。将上述 S 指向更新包，PY 指向旧安装的 `.venv/bin/python`，CMD 中的 `--comfy` 与初始化的 `--nd` 分别指向已核对的两个真实源码目录。LoRA 随旧版时显式加 `--adapter-root "$OLD"`，其中 OLD 是原 Studio 根目录。不要为此复制整套模型。当前入口拒绝工作区内的输出、用户、缓存和临时子目录软链接，每次服务启动使用新的临时子目录。模型库允许已有的文件链接。

## 每次使用

保留上面定义的 CMD 数组。新开终端时重新执行变量定义和条件行，跳过 `--init`。

```bash
"${CMD[@]}" --run --no-cache
```

1. 等待终端提示服务可用。本机打开 [127.0.0.1:8189](http://127.0.0.1:8189/)。远程机用自己账户的 SSH 命令增加 `-L 8189:127.0.0.1:8189`，保持转发窗口打开。只监听本机，切勿将无登录保护的原生接口暴露到公网。
2. 按 W 展开 **MAGI-2 Views**，选 `angle-02.ui.json` 看赤狐转向镜头。也可直接拖入仓库的文件。`MAGI-2 Stream` 里有 00 环境检查、01 文生、02 图片草稿、03 竖屏、05 标准与 06 雪林。00 不调用主模型。
3. 在 21 号节点检查图片，在 2 号节点确认文字，第一次先保留 4 号节点的 896×512、5 秒和 8 号节点的种子。单次运行，留意队列与终端的加载信息。成片保存在 `$WORK/output/`，可以在 SaveVideo 预览并下载。工作流和输入保存在工作区内，运行队列与原生历史不保证跨重启保存。
4. `--no-cache` 用于独立复测，关闭 ComfyUI 节点缓存，系统文件页与编译缓存仍可能复用。遇到显存不足，先确认没有其他推理进程，再尝试重启加 `--safe` 或改用 02 草稿。队列空闲后 Ctrl+C 停止服务。

[三种机位与四种运镜](../multi-angle/) · [返回模型清单](../../docs/COMFY.md) · [许可](../../NOTICE.md)
