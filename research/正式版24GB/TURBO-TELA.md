# TurboVAED、QTIP 和 TELA 分支

以下步骤用于已取得所需许可的私人设备。使用前先看 [权利边界](RIGHTS.md)。主手册里 4090 的 3 分 45 秒和 7 分 43 秒来自完整 Wan 解码与 Mamad 动态专家权重，不适合用作这些分支的预期时间。

## 1. 为什么需要单独的 Turbo 工作流

[官方 TurboVAED 模型卡](https://huggingface.co/sand-ai/MAGI-2-TurboVAED/blob/e71461270f40d2d3f0105961213ba959e06d668b/README.md)将它定义为从 48 通道 Wan 2.2 潜变量生成 RGB 画面的解码器。它不承担首帧或参考画面的编码，也不负责声音。官方程序的 `--video-decoder turbo` 是推理器参数，不能直接填入其他节点的解码菜单。

- [Mamad 的 Decode 节点](https://github.com/mamad8c/ComfyUI-MAGI2-Mamad/blob/3d935c918392c71fdb098dbc1f1b3e1431da1ab6/nodes.py#L1091-L1138)接受的是 Wan 2.2 VAE。其 `fast` 是该节点的 Wan 加速路径。`Shortcuts` 中的 `turbo` 也与这个官方解码器无关。
- [Alisson 0.2.31 节点](https://github.com/alisson-anjos/MAGI-2-ComfyUI/tree/ff1651ba0ff699a66b2719bc91eee39fe4ee9bf3)发现 `vae/turbo_vae/config.json` 和 `vae/turbo_vae/model.safetensors` 后，可在 `MAGI2Decode` 中明确选择 `turbo_vae`。音频走单独的 `ear_vae`。见[目录识别](https://github.com/alisson-anjos/MAGI-2-ComfyUI/blob/ff1651ba0ff699a66b2719bc91eee39fe4ee9bf3/backend/paths.py#L210-L225)及[分块解码](https://github.com/alisson-anjos/MAGI-2-ComfyUI/blob/ff1651ba0ff699a66b2719bc91eee39fe4ee9bf3/backend/pipeline.py#L2083-L2136)。
- TELA 接收直接的 `--turbo-vae` 文件路径，音频必须另给 `--audio-vae` 和 `--audio-latent-stats`。它的 EAR 文件格式与前两套不同，本页第 4 节说明。

## 2. Alisson 的 QTIP + TurboVAED

### 建立独立实例目录

使用 [主手册](README.md)中的 Linux、Python 3.12、ComfyUI v0.50.0 和 CUDA PyTorch 安装步骤，换一个空白工作目录，跳过 Mamad 节点与下载器。激活独立虚拟环境后执行下列命令。这里 `KIT` 是本工具所在目录。`COMFY` 和 `ROOT` 分别指本次 ComfyUI 与工作区。

```bash
export PROFILE=turbo-mix
export MODELS="$COMFY/models"
export NODE="$COMFY/custom_nodes/MAGI-2-ComfyUI"
git init "$NODE"
git -C "$NODE" fetch --depth=1 https://github.com/alisson-anjos/MAGI-2-ComfyUI.git ff1651ba0ff699a66b2719bc91eee39fe4ee9bf3
git -C "$NODE" checkout --detach FETCH_HEAD
python -m pip install -r "$NODE/requirements.txt" 'transformers==5.17.0'
python -m pip check
python "$KIT/plan.py" files "$PROFILE" > "$ROOT/files.tsv"
```

[节点依赖](https://github.com/alisson-anjos/MAGI-2-ComfyUI/blob/ff1651ba0ff699a66b2719bc91eee39fe4ee9bf3/requirements.txt)包括 comfy-kitchen、transformers、diffusers、einops 等。此处为复核设置固定了文本处理库版本。所选 `turbo-mix` 使用 113,111,058,024 bytes 的 `magi2_qtip_15_mix.safetensors`。若选 `turbo-q2`，则换成 137,270,249,600 bytes 的 `magi2_qtip_2bit.safetensors`。两者均来自 [Alissonerdx 的量化仓库](https://huggingface.co/Alissonerdx/MAGI-2-ComfyUI/tree/779c34e843616c5d485be68ba2c516f01a937bb0)。

### 两种准备方式，任选一种

1. 使用已获授权的下载工具按 `files.tsv` 逐项准备。清单列出单文件 DiT、音频统计、量化 Qwen3.5-27B、分词器及处理器配置、TurboVAED 和 EAR 44.1 kHz。共 18 文件，按纯文生视频使用。
2. 使用作者的[下载器](https://github.com/alisson-anjos/MAGI-2-ComfyUI/blob/ff1651ba0ff699a66b2719bc91eee39fe4ee9bf3/download_models.py#L175-L239)。在节点目录执行 `python download_models.py --quant qtip15 --format single`，QTIP 2-bit 则选 `--quant qtip2`。作者的完整方案可能另取首帧用的 `Wan2.2_VAE.pth`、进度预览器及附属文件，实际下载量会略大。上游如更新了文件，请以固定清单的摘要为准。

必须使用独立的文件夹对应各模型，不能将整份仓库放在错误的子目录。若自行按清单下载，可参考本页第 5 节。完成后执行以下检查和配置生成。

```bash
python "$KIT/plan.py" check "$PROFILE" --models "$MODELS" --gpu 0
python "$KIT/plan.py" build "$PROFILE" --node-dir "$NODE" --size 540p \
    --seconds 5 --fps 12.5 --seed 42 --out "$ROOT/first-turbo"
cd "$COMFY"
python main.py --listen 127.0.0.1 --port 8188 --offline --disable-dynamic-vram
```

将输出目录中的 `*.ui.json` 拖到自己的画布，或用主手册中的原生 API 流程。本工具额外给 Alisson 的画布写入了快捷表单字段，映射提示词、宽高、秒数、帧率、种子和步数。此项只做过字段检查，实际显示取决于前端版本。若 App 表单没有显示，仍可在 Graph 中编辑。需要测试 720p 时，改为 `--size 720p`，并选一个新的输出目录。启动后也可导出 `/object_info`，增加 `--object-info` 做本地节点选项检查。

### 工作流配置

| 项目 | 本工具的选择 |
|---|---|
| 输入模板 | [t2v_clean_api.json](https://github.com/alisson-anjos/MAGI-2-ComfyUI/blob/ff1651ba0ff699a66b2719bc91eee39fe4ee9bf3/examples/t2v_clean_api.json) 和同名 UI 模板 |
| 模型 | 明确选择单文件 QTIP，显存策略自动，单条视频 |
| 提示词 | `qwen3.5_27b_w4a8_int.safetensors`，外加 `text_encoders/Qwen3.5-27B` 的配置和分词器 |
| 采样 | 16 步，Euler，`magi2_shifted`，`Exact`，`Default` 注意力，top-k 8，视频 shift 7，音频 shift 3 |
| 解码 | 画面用 `turbo_vae`，音频用 `ear_vae`，空间分块 512，显式连接声音、画面与帧率 |
| 其他 | Grow 关闭，未加 LoRA 或精修器。纯文生流程无首帧。对应[图生流程](https://github.com/alisson-anjos/MAGI-2-ComfyUI/blob/ff1651ba0ff699a66b2719bc91eee39fe4ee9bf3/SETUP_GUIDE.md#L95-L110)仍需取得正确的 Wan 编码器。 |

作者的原始示例为 640×352、8 步。这里进行了参数调整。[作者基准](https://github.com/alisson-anjos/MAGI-2-ComfyUI/blob/ff1651ba0ff699a66b2719bc91eee39fe4ee9bf3/docs/BENCHMARKS.md)里的 24 GB 显存预设以部分较低分辨率测试为依据。对于此处的 24 GB、正式 16 步、有声组合，需要明确记录实卡、磁盘和输出后才可作为新的实测。

## 3. TELA 的两种权重

| 配置 | 41 片 DiT 及索引、配置、音频统计 | 适用性 |
|---|---:|---|
| [UD-EXL3-2.5](https://huggingface.co/sfumato-ai/MAGI-2-UD-EXL3-2.5/blob/2aa6c132a1dfb74dad1031ad4d6ba48eac3b5b81/README.md) | 169,557,431,495 bytes | 模型卡列出 SM86、SM89、SM90、SM120、SM121。RTX 3090、4090 优先看这一行。 |
| [Dynamic-NVFP4](https://huggingface.co/sfumato-ai/MAGI-2-Dynamic-NVFP4/blob/58ed563375faf10e0d5724ba457027ebf7ea0d22/README.md) | 280,187,580,261 bytes | 只在模型卡指定的 Blackwell 架构范围内评估。此工具按 SM120/121 核对。RTX 4090 不适用这一包。 |

两张卡片的 `--vram-budget 24gb` 数字分别为 22.89 和 22.80 GiB。实验硬件为 96 GiB 的 RTX PRO 6000，属于显存预算测试。完整时长表还包含 25 fps、有参考图或首帧的不同条件，不能移用于真实 24 GB 文生视频。

### 获取并构建 TELA

先确认 [BSL 1.1](https://github.com/sfumato-ai/tela/blob/98308fc8e1dab686b26a53da081a8b7abd69039a/LICENSE)和模型使用权。仅需个人本机使用时，可在隔离目录按[构建文档](https://github.com/sfumato-ai/tela/blob/98308fc8e1dab686b26a53da081a8b7abd69039a/README.md#L712-L727)从固定源码构建。要求 CUDA Toolkit 12.8 以上、CMake 3.28 以上、Ninja 及兼容的 C++ 编译器。CUDA PyTorch 的运行库不等同于完整的 Toolkit。

```bash
export ROOT=/mnt/nvme/magi2-tela
export MODELS="$ROOT/models"
export PROFILE=tela-exl3
mkdir -p "$MODELS"
git init "$ROOT/tela"
git -C "$ROOT/tela" fetch --depth=1 https://github.com/sfumato-ai/tela.git 98308fc8e1dab686b26a53da081a8b7abd69039a
git -C "$ROOT/tela" checkout --detach FETCH_HEAD
cmake -S "$ROOT/tela/native" -B "$ROOT/build" -G Ninja \
  -DCMAKE_BUILD_TYPE=Release -DCMAKE_CUDA_ARCHITECTURES=native
cmake --build "$ROOT/build" --parallel
cmake --install "$ROOT/build" --prefix "$ROOT/bin-local"
export PATH="$ROOT/bin-local/bin:$PATH"
python "$KIT/plan.py" files "$PROFILE" > "$ROOT/files.tsv"
```

要求具备已授权的推理环境及本地模型目录，`KIT` 仍指向本工具。权重文件包括 41 片、索引、DiT 配置、音频统计、文本编码器、分词器、TurboVAED 文件及 EAR 转换来源，共 49 个源文件。这里只生成文生视频命令。若以后加入首帧或参考图片，应补充 Wan 2.2 VAE 并按对应接口设置 `--video-vae`。

## 4. 音频容器、预检与命令

[原始 EAR 44.1 kHz 权重](https://huggingface.co/earlab/EAR_VAE/tree/5950873f1bca6d105fb873af8b68f43b05380093/pretrained_weight)的前四个字节是 `50 4b 03 04`，是 ZIP 容器，内有 PyTorch 数据。当前 [TELA 的 EAR 加载器](https://github.com/sfumato-ai/tela/blob/98308fc8e1dab686b26a53da081a8b7abd69039a/native/src/models/magi2/audio_vae.cpp#L716-L731)会拒绝这种容器。不能直接改扩展名。另需[配套音频统计](https://github.com/sfumato-ai/tela/blob/98308fc8e1dab686b26a53da081a8b7abd69039a/native/src/models/magi2/options.cpp#L621-L627)。

本工具仅接受固定版本、全文件 SHA-256 匹配的 EAR 源文件。它在 CPU 上使用 PyTorch 的受限权重读取方式，核对若干关键张量、原样写出 safetensors 并逐张量回读比较。已用合成张量测试转换逻辑，未对完整真实的 EAR 文件执行转换或验证 TELA 最终能否解码。源文件和转换记录都会保留，另预留约 1 GB 磁盘空间。需安装近期 CPU 或 CUDA 版 PyTorch 和 [safetensors](https://huggingface.co/docs/safetensors/en/api/torch)。

```bash
python "$KIT/ear_convert.py" --models "$MODELS"
python "$KIT/ear_convert.py" --models "$MODELS" --write
python "$KIT/plan.py" check "$PROFILE" --models "$MODELS" --gpu 0
python "$KIT/plan.py" tela "$PROFILE" --models "$MODELS" \
  --size 540p --seconds 5 --fps 12.5 --vram-gb 20 --ram-gb 40 \
  --output "$ROOT/first.mp4"
```

上面最后一条仅打印 `tela render --offline --dry-run ...`，不会运行。建议先阅读命令，再在本人设备手动执行预检。预检只检查请求和本地资源，无法证明最终生成一定成功。确认后加 `--show-render` 会打印去掉 `--dry-run` 的真实渲染命令，仍需自行决定是否执行。

20 GB 显存预算和 40 GB 主存预算是面向一张 24 GB 卡和约 64 GB 主存的保守起点。它们不代表测得的显存或 RAM 峰值。此处的 12.5 fps、横屏及预算也与上游的参考样片有区别。TELA 原生选项由[模型注册及参数定义](https://github.com/sfumato-ai/tela/blob/98308fc8e1dab686b26a53da081a8b7abd69039a/native/src/models/magi2/pipeline.cpp#L79-L108)、[参数解析器](https://github.com/sfumato-ai/tela/blob/98308fc8e1dab686b26a53da081a8b7abd69039a/native/src/models/magi2/options.cpp#L474-L627)及[离线预检](https://github.com/sfumato-ai/tela/blob/98308fc8e1dab686b26a53da081a8b7abd69039a/native/apps/tela/render.cpp#L360-L397)核对。

## 5. 用清单手工准备已获授权的文件

仅在拥有对应许可并已看过文件清单、磁盘和带宽预算后使用。此段 Bash 会实际下载当前方案的全部缺失源文件。若已有同名文件会保留。遇到 401 或 403 请按原始仓库的要求取得访问权限。不要把访问令牌写入配置或镜像。

```bash
set -euo pipefail
python "$KIT/plan.py" files "$PROFILE" > "$ROOT/files.tsv"
while IFS=$'\t' read -r rel bytes sha url
do
    dest="$MODELS/$rel"
    if [[ -f "$dest" ]]
    then
        continue
    fi
    mkdir -p "$(dirname "$dest")"
    tmp="$dest.partial"
    if [[ ! -f "$tmp" || "$(stat -c %s "$tmp")" -lt "$bytes" ]]
    then
        curl --proto '=https' --proto-redir '=https' --fail --location --retry 3 \
            --continue-at - --output "$tmp" "$url"
    fi
    test "$(stat -c %s "$tmp")" = "$bytes"
    printf '%s  %s\n' "$sha" "$tmp" | sha256sum --check -
    mv --no-clobber -- "$tmp" "$dest"
done < "$ROOT/files.tsv"
```

完成后按所选路线执行完整 `plan.py check`。若某份部分下载的文件已经达到标称大小却摘要不符，先将它移到单独位置排查，重新获取该份文件。已损坏的完整文件也不会被脚本自动覆盖。

