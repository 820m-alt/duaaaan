# 一张 RTX 3090，先让 8B 写分镜，再让 MAGI-2 生成视频

[文字改写脚本](../../../ops/multi-angle/draft.py) · [文字服务配置与采样](writer-stats.json) · [画布](new-brief/angle-01.ui.json) · [首帧](../../rtx3090-angles/snow-views/input/dc87304dcebdc687c7ae4d462db18f54.png) · [样片](writer-silent.mp4) · [渲染记录](video-8b-to-27b.json)

[![赤狐向右行走，末段侧头看向镜头](writer.webp)](writer-silent.mp4)

这条路线把 8B 放在**起草文字**这一步，随后释放语言服务。视频仍然需要 Preview 114B 和配套 27B 的 NVFP4 权重及两个 VAE、蒸馏 LoRA。只有一张卡，不需要把 8B 和视频同时放在显存中。只想直接出片时，手写提示词即可跳过整个助手步骤。

## 1　准备本机文字接口

实测使用已有 Qwen3-8B Q4_K_M 的单一 GGUF 文件，5,225,374,496 字节，SHA-256 `a3de86cd1c132c822487ededd47a324c50491393e6565cd14bafa40d0b8e686f`。原文件来自已有的 Ollama `qwen3:8b` 缓存。Ollama 标签摘要、文件 SHA 和包括模板等在内的总大小是不同的数。另见 [Qwen 官方 GGUF 使用说明](https://huggingface.co/Qwen/Qwen3-8B-GGUF)，不同打包来源不保证字节相同。不要重命名或改写 Ollama 管理的原文件。使用自己已获授权的文件即可。

实际环境为 Ubuntu 22.04、RTX 3090、驱动 595.71.05、CUDA Toolkit 13.0、GCC 11.4、Python 3.12。使用 [llama.cpp af9545a50](https://github.com/ggml-org/llama.cpp/tree/af9545a50850bd6ccde01ff25f4b419139dacd29) 在本机编译，预编译包要求本机没有的 GLIBC 2.38。已有兼容的 `llama-server` 可直接跳至启动步骤。下例在新终端单独运行，示例架构 86 只对应本次 3090。

```bash
git clone --depth 1 --branch b13895 https://github.com/ggml-org/llama.cpp.git
cd llama.cpp
test "$(git rev-parse HEAD)" = af9545a50850bd6ccde01ff25f4b419139dacd29 || exit 1
cmake -S . -B build -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=86 \
  -DGGML_NATIVE=ON -DGGML_CUDA_FA_ALL_QUANTS=OFF -DGGML_CUDA_FA=OFF \
  -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF \
  -DLLAMA_BUILD_UI=OFF -DLLAMA_USE_PREBUILT_UI=OFF -DLLAMA_OPENSSL=OFF \
  -DCMAKE_BUILD_TYPE=Release
cmake --build build -j 7 --target llama-server
export GGUF=/your/models/qwen3-8b.gguf
build/bin/llama-server --model "$GGUF" --alias Qwen3-8B --offline --no-ui \
  --host 127.0.0.1 --port 18835 --ctx-size 4096 --parallel 1 \
  --gpu-layers 99 --threads 6 --reasoning off --seed 3160
```

等待服务加载完毕，保持只监听本机，不对公网开放。不要让两个推理进程抢占这张 GPU。

## 2　从短句到三段动作

在另一个终端进入本仓库根目录。使用已安装的 Python 3.12，脚本调用 Studio 现有的分镜模块。仅显式指定 `--model` 才访问本机文字服务，`--image` 只是告诉它将要使用首帧，助手不会读取图片。

```bash
printf '%s\n' '雪松林里，赤狐从侧面向右走。它停下，抬头看向镜头。最后呼出白雾，保持中景。环境声：踩雪声和风。' > my-brief.txt
python3 -B ops/multi-angle/draft.py --brief my-brief.txt --image \
  --model Qwen3-8B --port 18835 --out my-draft.json
```

查看 `my-draft.json` 内的 `draft.prompt`、`story.beats` 和 `story.ambience`。当 `draft.source` 为 `llm` 才算真实模型返回。指定模型后如果只得到规则草稿，程序仍保留结果，但退出码为 1。快捷台用户也可在 Studio 入口启动前按[文字助手文档](../../../docs/TEXT_ENCODER.md)填入模型名称和端口。

| 内容 | 单次服务请求耗时 | 观察 |
|---|---:|---|
| [赤狐侧面](draft1.json) | 1.117 s | 保留走、停、抬头和白雾，背景声单独保存在 ambience |
| [纸船](draft2.json) | 0.841 s | 保留亮灯、前行与靠岸 |
| [高位赤狐](draft3.json) | 1.039 s | 保留俯拍、向右和拉远 |
| [倾倒茶水](draft4.json) | 0.849 s | 漏掉“无配乐”，需要人工补回 |
| [英文赤狐](draft5.json) | 1.082 s | 返回英文分镜 |

五条均获得模型三段结构，耗时中位数 1.039 秒。计时从调用 Studio 的 direct 到收到并解析返回，服务已加载，不包含模型启动。温度 0、上限 1200 token。20 次 nvidia-smi 采样中最高 5860 MiB。这是本次小样本，没有证明其他量化、8B 视觉编码替代或 72B 方案可用。

## 3　把改好的文字交给视频模型

检查动作、方向、原文对白和声音。结束首个终端的 llama-server 进程，确认显存释放。本次回落到 1 MiB。启动[原生 ComfyUI](../../../ops/magi-comfy/)，在 21 号选首图，在 2 号粘贴文字。也可用下方命令从仓库根目录生成与本次同样的画布，随后导入 `my-shot/angle-01.ui.json`。

```bash
python3 -B ops/multi-angle/angles.py --out my-shot --seed 3201 \
  --images evidence/rtx3090-angles/snow-views/input/dc87304dcebdc687c7ae4d462db18f54.png \
  --prompts '雪松林中，赤狐从左侧向右行走，停下后抬头看向镜头，最后呼出白雾，保持中景。环境声：踩雪声和风声。'
```

该提示来自第一条 8B 改写的 `prompt` 和 `ambience` 拼接。只传入中文字符串，不把 8B 向量送入扩散模型。原始图片在另一张 5090 D 上预制，实际用户也可直接使用自有照片。本次复测采用未截断的 64 层专用编码器。

## 4　实际观察

视频使用同一张 3090。确认独立工作区九份工作流中包含三份机位画布，生成图所需节点全部注册。提交一条 [API 图](new-brief/angle-01.api.json)，关闭节点缓存，无生成节点命中。引擎用时 301.799 秒，提交至状态轮询完成 302.153 秒，531 次全设备采样最高 15,360 MiB。输出 896×512、61 帧、12.5 fps。主存上限 90 GiB，驱动 595.71.05，ComfyUI 0.46.0。文字阶段与视频阶段先后运行，两个峰值无需相加。

实看片段中赤狐一直向右走，接近结尾时转头。停步和白雾不明显。原声听到脚步与风声，公开副本移除了声音并校验所有 RGB 帧相同。种子和提示词与基础镜头不同，这次验证的是工作流可以串起来，不能证明改写能提高质量。第五条英文测试只验证了文字返回。关闭文字服务后，另测一次请求会明确退回本地规则，旧文件也不会被覆盖。

[返回多机位教程](../../../ops/multi-angle/) · [许可](../../../NOTICE.md) · Powered by Stability AI
