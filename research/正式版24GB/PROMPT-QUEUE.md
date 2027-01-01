# 4B / 8B 如何与 MAGI-2 配合

**4B 或 8B 可以做提示词助手。正式版的文本条件仍然要由匹配的 Qwen3.5-27B 编码器生成。** 需要节省显存时，应优先选择 27B 的量化权重和逐层读取，而非换一个参数更少的编码器。

## 1. 三处容易混淆的数字

- 482B 是生成模型的总参数规模，约 27B 是每个 token 激活的生成模型参数规模。另一个 Qwen3.5-27B 是独立的文本与参考输入编码器。两者角色不同。[官方结构说明](https://github.com/SandAI-org/MAGI-2/blob/7d76568cc97cae2c9788b4173a9a31cbf7e2f91c/README.md#how-it-runs)
- 4B、8B 通常是约 40 亿、80 亿参数的语言模型。4-bit、8-bit 指每个权重等数据的表示精度。例如本方案的 W4A8 文本权重仍保留 27B 的网络形状。
- 1.58 bit 指 Mamad 生成模型的专家平均精度。改写提示词用的语言模型大小不会改变这个数，也不会自动缩减 482B 的权重文件。

| 用途或示例 | 层数 | 隐藏宽度 | 适用范围 |
|---|---:|---:|---|
| [Qwen3.5-27B](https://huggingface.co/Qwen/Qwen3.5-27B/blob/81a287ca484a5e71148f5beb7f367bb5286d70f9/config.json) | 64 | 5120 | 官方指定的文本编码器，也可用于提示词写作 |
| [Qwen3.5-4B](https://huggingface.co/Qwen/Qwen3.5-4B/blob/851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a/config.json) | 32 | 2560 | 前置改写、分镜整理和格式检查 |
| [Qwen3-8B](https://huggingface.co/Qwen/Qwen3-8B/blob/b968826d9c46dd6066d109eabc6255188de91218/config.json) | 36 | 4096 | 本页的 8B 文本助手示例，处理纯文字 |

[官方文本编码器](https://github.com/SandAI-org/MAGI-2/blob/7d76568cc97cae2c9788b4173a9a31cbf7e2f91c/inference/model/text_encoder.py#L96-L117)会检查 64 个解码层和 5120 宽度，并在编码时取从 0 起的第 61 层特征。官方推理代码还核对 Transformers 5.17.0。Mamad 的[逐层读取实现](https://github.com/mamad8c/ComfyUI-MAGI2-Mamad/blob/3d935c918392c71fdb098dbc1f1b3e1431da1ab6/engine/text.py)在所需层停止，生成相同宽度的提示词特征。不能通过改文件名、补零或缩放隐藏状态来获得受支持的替代编码器。

实用选择是 `qwen3.5_27b_w4a8_int.safetensors`，18,253,926,187 bytes。Mamad 还支持多种 27B 的 GGUF、FP8、GPTQ 和 AWQ 文件。用 GGUF 处理参考画面时要留意匹配的视觉投影文件。详情见[作者的编码器说明](https://github.com/mamad8c/ComfyUI-MAGI2-Mamad/blob/3d935c918392c71fdb098dbc1f1b3e1431da1ab6/docs/weights.md#a-text-encoder-you-already-have)。

### TELA 里 4B 和 8B 的实际适用范围

[TELA 的 Plato Keys 例子](https://github.com/sfumato-ai/tela/blob/98308fc8e1dab686b26a53da081a8b7abd69039a/docs/cli.md#L663-L680)讨论的是将 Qwen3-VL-2B、4B 或 8B 的特征投影到 H3 所用的 Qwen3-VL-32B 空间。[Qwen3-VL-4B](https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct/blob/ebb281ec70b05090aa6165b016eac8ec08e71b17/config.json)的文本宽度为 2560，[Qwen3-VL-8B](https://huggingface.co/Qwen/Qwen3-VL-8B-Instruct/blob/0c351dd01ed87e9c1b53cbc748cba10e6187ff3b/config.json)的文本宽度为 4096。

在固定版本的 [MAGI-2 参数表](https://github.com/sfumato-ai/tela/blob/98308fc8e1dab686b26a53da081a8b7abd69039a/native/src/models/magi2/pipeline.cpp#L79-L137)中未找到相应的 Plato Key 接入。该模型路径使用 Qwen3.5 编码，并[检查取出的隐藏宽度](https://github.com/sfumato-ai/tela/blob/98308fc8e1dab686b26a53da081a8b7abd69039a/native/src/models/magi2/pipeline.cpp#L2457-L2467)是否等于[配置所需的 5120](https://github.com/sfumato-ai/tela/blob/98308fc8e1dab686b26a53da081a8b7abd69039a/native/src/models/magi2/config.h#L48)。因此，H3 示例中的替换方式没有可直接沿用到这一版 MAGI-2 的支持证据。

## 2. 在 24 GB 卡上安排上下文

1. 先让文字助手将想法扩写成一段完整的提示词，保留角色、时间顺序、镜头、环境音和需要逐字说出的台词。没有写作模型也可以手动完成。
2. 保存最终纯文本，释放写作模型的 GPU 占用和推理缓存。若使用外部服务，请核对该服务的卸载状态。只需保留输出文字。
3. 将最终文本送到 `MAGI2HomeTextEncode` 或对应的 27B 节点。该阶段为生成模型提取条件。随后由生成模型进行 16 步音画联合采样。
4. 下一条任务需自行包含要延续的背景、主体、位置和声音信息。队列不会把上一个聊天上下文、人物特征或视频帧自动传给下一个任务。要求严格连续时，改用对应的首帧、参考或 Continue 工作流，保持素材权利和人物授权记录。

**提示词上限与写作模型上下文分别计算。** 官方文本编码对提示词设有 16,384 token 上限，超过会报错。Mamad 对超长提示词可能先警告再尝试。不能将某语言模型宣称支持的 26 万 token 直接作为 MAGI-2 的输入额度。参考图片、视频等还会增加自身编码成本。[官方限制](https://github.com/SandAI-org/MAGI-2/blob/7d76568cc97cae2c9788b4173a9a31cbf7e2f91c/inference/model/text_encoder.py#L173-L190)及[Mamad 的处理](https://github.com/mamad8c/ComfyUI-MAGI2-Mamad/blob/3d935c918392c71fdb098dbc1f1b3e1431da1ab6/engine/text.py#L84-L104)

如果已有匹配的本地 Qwen3.5-27B 分词器，可在 `plan.py build` 增加 `--tokenizer /本地路径/tokenizer.json`。工具仅计算最终纯文本，不会启动模型。实际编码还涉及模板和参考输入，建议保留余量。用户没有提供分词器时，工具不猜测中文字符与 token 的比例。

## 3. 两种提示词助手接法

### Mamad 的 Idea 节点

在画布加入 **Idea**，把它的提示词输出连到 **Text Encode** 的 `prompt`，Idea 与 Empty Latent 的秒数保持一致。作者提供[示例说明](https://github.com/mamad8c/ComfyUI-MAGI2-Mamad/blob/3d935c918392c71fdb098dbc1f1b3e1431da1ab6/docs/workflows/idea.md)。

- `writer=auto` 在至少 24 GB 的卡上优先尝试已有的 27B；作者为小卡另提供 9B 写作模型。此功能是可选项。
- 如已有支持 OpenAI 风格接口的本地 4B 或 8B，选 `Ollama or LM Studio`。其中 `address` 可填 `http://127.0.0.1:11434` 或 `http://127.0.0.1:1234`。填写实际返回的 `model_name`，避免程序自动选错模型。使用远程 GPU 主机时，127.0.0.1 指运行该节点的主机。
- 先点 **Write the prompt** 检查输出，再生成视频。节点的写作输出上限控件默认 2048，但该版本调用外部服务时，实际请求的 `max_tokens` 至少 8192。若后端报告上下文不足，给系统提示词、用户资料和输出预留足够空间。也可在独立写作窗口生成简短文字后手工粘贴。
- 接口使用 `GET /v1/models` 和 `POST /v1/chat/completions`。节点结束时会尝试通知外部后端卸载，但仍应确认显存已释放。图像输入要求写作端有相应视觉能力。逻辑见 [Idea 参数](https://github.com/mamad8c/ComfyUI-MAGI2-Mamad/blob/3d935c918392c71fdb098dbc1f1b3e1431da1ab6/idea_node.py#L81-L86)和[本机连接实现](https://github.com/mamad8c/ComfyUI-MAGI2-Mamad/blob/3d935c918392c71fdb098dbc1f1b3e1431da1ab6/engine/idea.py#L204-L235)。

可在运行 ComfyUI 的主机选择其中一条读出当前服务已列出的模型。没有安装写作服务时跳过。

```bash
curl -fsS http://127.0.0.1:11434/v1/models
curl -fsS http://127.0.0.1:1234/v1/models
```

### 官方程序的增强器

[官方可选提示词增强器](https://github.com/SandAI-org/MAGI-2/blob/7d76568cc97cae2c9788b4173a9a31cbf7e2f91c/README.md#prompt-enhancement)支持 OpenAI 兼容地址。用到 `MAGI2_PE_BASE_URL`、`MAGI2_PE_MODEL` 和 `MAGI2_PE_API_KEY`。未设置密钥时默认跳过，`--no-enhance` 可明确关闭。含参考组的输入直接使用原提示词。不要把密钥写进用户工作流或容器层。

该增强器默认发出带严格 JSON Schema 的请求，输出额度为 16,384 tokens。[调用契约](https://github.com/SandAI-org/MAGI-2/blob/7d76568cc97cae2c9788b4173a9a31cbf7e2f91c/inference/prompt_enhancement/enhancer.py#L136-L169)比普通聊天接口要求更高。若本地小模型无法满足结构化输出，直接使用经过人工检查的最终提示词即可。官方环境变量不会替代 Mamad 或 Alisson 节点自己的参数。

## 4. 串行队列和批量采样

TELA 的[正式版编码缓存](https://github.com/sfumato-ai/tela/blob/98308fc8e1dab686b26a53da081a8b7abd69039a/native/src/models/magi2/pipeline.cpp#L950-L986)按编码器、分词器、提示词、特征层、通道和参考素材等决定能否复用编码。它不会自动把每一条新任务串成聊天记忆。多镜头连续叙事仍须逐条携带需要保留的角色与场景信息。

本包的 [jobs.jsonl](jobs.jsonl) 提供两条独立任务。每行一个 JSON 对象，支持 `prompt`、`seed`、`size`、`portrait`、`fps` 和 `seconds`。每条都使用 16 步和单条批次，标题与输出路径独立。若省略种子，第一条从命令行种子开始，后续逐条递增。

```bash
python "$KIT/plan.py" build "$PROFILE" --node-dir "$NODE" \
  --queue-file "$KIT/jobs.jsonl" --out "$ROOT/queue-01"
cat "$ROOT/queue-01/queue.json"
```

以上命令只在本机准备文件，不会触发推理。实际提交时选择 `N=0` 或 `N=1`。先确认许可和运行费用，不要重复发送已经进入引擎的请求。

```bash
N=0
REQUEST=$(python -c 'import json,sys; print(json.load(open(sys.argv[1]))[int(sys.argv[2])])' "$ROOT/queue-01/queue.json" "$N")
curl -fsS -H 'Content-Type: application/json' --data-binary "@$ROOT/queue-01/$REQUEST" \
  http://127.0.0.1:8188/prompt
```

在显存紧张或者各任务分辨率不同的情况下，建议先按单条排队。多条相同设置的任务也可以使用 Mamad 的[多提示词工作流](https://github.com/mamad8c/ComfyUI-MAGI2-Mamad/blob/3d935c918392c71fdb098dbc1f1b3e1431da1ab6/docs/workflows/several-clips.md)，共享从 SSD 读取的专家数据。作者估算在 896×512 下，每增加一个同时计算的片段会多用约 2.84 GB 显存。该值不能外推到所有时长和分辨率。[批量参数](https://github.com/mamad8c/ComfyUI-MAGI2-Mamad/blob/3d935c918392c71fdb098dbc1f1b3e1431da1ab6/docs/reference/settings.md#L275-L285)

使用付费实例时请留意 [Night List](https://github.com/mamad8c/ComfyUI-MAGI2-Mamad/blob/3d935c918392c71fdb098dbc1f1b3e1431da1ab6/docs/workflows/night-list.md)具有重启后继续运行的行为。本包不启用该功能，也不会创建定时任务。

