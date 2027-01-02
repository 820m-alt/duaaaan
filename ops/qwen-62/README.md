# 让 Qwen3.5-27B 在第 62 个块返回条件

仅用于 MAGI-2 Preview、ND 6e1c64ef、Qwen3.5-27B NVFP4 与指定 Transformers 5.13.1 实现。保留 64 层默认入口。这个实验保留 27B 文件的全部字节，跳过本次推理不消费的末两个解码块。没有删除视频专家、改变模型宽度、训练小模型或改写原权重。

## 原理

[ND 的模型节点](https://github.com/neural-dreamer/comfyui-nd-magi2-offload/blob/6e1c64eff17e1cd631332336bbb72b6e6ab1a491/nodes_model.py)传入 `skip_layer=2`。[配套文本实现](https://github.com/neural-dreamer/comfyui-nd-magi2-offload/blob/6e1c64eff17e1cd631332336bbb72b6e6ab1a491/vendor/magi2/inference/model/qwen35.py)返回 `hidden_states[-3]`。在这一固定实现上，它对应第 62 个解码块之后、最终归一化之前的 5120 维输出。

[stage.py](stage.py) 将 ND 源码复制到新目录，校验关键文件后修改副本的语言塔加载器。只在 `MAGI_PREVIEW_TAP62=1` 时，才在 meta 设备构造后保留前 62 个块、跳过最后归一化、关闭全部中间状态和生成用 KV 缓存。保留配置里的混合注意力次序。此路径要求原来的 `skip_layer=2`。如果上游代码、层数或指定 Transformers 源文件变化，停止并重新验证。

## RTX 3090 的文字对照

同一台 24 GB 卡，90 GiB 主存上限。PyTorch 2.12.1+cu130，Transformers 5.13.1。原版和实验版分别开新进程，均使用 ND24 的 mmap 读取。每种形状先预热一次，再进行三次同步计时。只报告编码中位数和该组最高 `torch.cuda.max_memory_allocated()`。不包含模型加载，不能与整卡显存采样混用。

| 中文输入 | 输出形状 | 64 层时间 | 62 层时间 | 64 → 62 层峰值 MiB | 特征逐字节相同 |
|---|---|---:|---:|---:|---|
| 短 | 1 × 6 × 5120 | 3.7301 s | 3.3401 s | 2831.7 → 2827.9 | 是 |
| 普通 | 1 × 53 × 5120 | 3.7368 s | 3.3544 s | 2863.0 → 2830.7 | 是 |
| 长 | 1 × 515 × 5120 | 4.2350 s | 3.8653 s | 3181.9 → 2866.9 | 是 |

[原始测量和哈希](../../evidence/rtx3090-angles/text-62.json) · [视频端验证](../../evidence/rtx3090-angles/)

**整片验证单独看。** 以相同首帧和种子在另一独立工作区运行，第一镜耗时 303.117 秒。与原版 297.939 秒的样片相比，61 帧解码结果和音轨均有差异。两个工作区的启动路径和后台负载不同，不能归因为末两层。[三镜、同种子与 64 层复验](../../evidence/rtx3090-angles/decode-control/)提供 62 层与 64 层 MP4、逐帧差异与真实提示词哈希。当前不建议为了提速替换默认配置。

只在这三组输入和给定设备上验证。一次模型加载用时分别 4.330 与 4.525 秒，不能推断加载更快。实验同时改变了解码块数量、隐层保留与 KV 缓存，收益不能全部归给末两层。文字编码减少约 0.37–0.39 秒，不应外推到约五分钟的整个视频任务。

## 如何复验

在[原生工作区说明](../magi-comfy/)的 Bash 变量基础上，选择单独的新 WORK 路径再定义 CMD，保持 GPU 空闲。只有确认没有同名目录时才执行以下初始化。

```bash
"${CMD[@]}" --init --verify --ampere --tap62 \
  --nd "$PROJECT/source/comfyui-nd-magi2-offload" \
  --views "$PROJECT/evidence/rtx3090-angles/snow-views"

OMP_NUM_THREADS=8 "$PY" -B "$PROJECT/ops/qwen-62/compare.py" \
  --source "$WORK/runtime/comfyui-nd-magi2-offload" \
  --shortened "$WORK/runtime/preview-62" \
  --weights "$WEIGHTS_DIR/text_encoders/qwen3.5-27b-magi2-preview-nvfp4.safetensors" \
  --out "$WORK/text-62.json" --repeat 3
```

对照只运行脚本中的三条固定文字，不保存嵌入。请检查 `equal` 三项全部为 true，且进程正常退出，再启动同一工作区 `"${CMD[@]}" --run --no-cache`。图片、种子与时钟保持一致。确认服务日志实际出现 `Qwen 62/64`，记录队列、声轨、解码帧及生成节点缓存。失败时停止实验进程，回到没有 `--tap62` 的独立工作区。入口会自行设置开关，无须更改全局环境变量。
