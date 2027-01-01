# Stream · 8-NFE 实验版

这个版本在 114B Preview 的 NVFP4 专家权重上使用分层加载，并给非专家线性层增加专用蒸馏 LoRA。适配器来自 [feifeibear/MAGI-2-Preview-Distill-LoRA](https://huggingface.co/feifeibear/MAGI-2-Preview-Distill-LoRA)，与原项目 [MAGI-2-Preview-Distill](https://github.com/feifeibear/MAGI-2-Preview-Distill/tree/9a7c89b0109ef2983ded1a233b198205df4ec7f2) 同样固定基座修订。本项目新增了适用于原生 ComfyUI 的实验性接入。上游多卡耗时不能当作这套单卡实现的成绩。

## 推荐首帧试片

快捷台新工作区或原生 06 模板使用 snowline.png，目标 5 秒，实际常为 61 帧、4.88 秒。已有工作区可从「高级参数」导入 examples/stream/06-snow-five.studio.json。旧版选 05 后将时长改为 5 秒。原声可能出现非预期人声，先预览，再决定是否导出无声版。短文生模板用于验证流程，不能作为画质示例。实测和失败样本说明见 [单卡记录](https://github.com/820m-alt/duaaaan/tree/main/evidence/stream-96-cap24)。

## 07 雨夜纸舟

在当前源码的 Stream 工作流中选 07，或在旧版 RC4 中导入 `07-rain-five.studio.json`。原生画布直接拖入 `07-rain-five.ui.json`，不要把 .api.json 当作画布。请选择 `boat.png`，896×512、5 秒、种子 603。旧版内置的 02 是 2 秒草稿，参数不同。新配方已在 [RTX PRO 6000 96 GB](https://github.com/820m-alt/duaaaan/tree/main/evidence/rtxpro6000-stream/) 上通过快捷台 API 完整生成，原声带节拍，建议先检查再使用无声副本。原生 API 实机对照使用 06，07 画布已通过结构和连线检查。

## 内存与操作方式

- 基础模型与 Lite 共享四份约 94.34GB 文件，精修共五份约 107.82GB。额外适配器 197,150,877 字节。若系统内已含这个适配器，会先检查 SHA-256，普通源码和 Docker 构建可用下载器获取。
- 建议 NVIDIA Ampere 或更新架构、高速本地 SSD 和 96–128GB 级主存。分层读取会将一部分显存需求转移到主存和 SSD。主机内存与缓存越少，重复读取代价越高。主存更紧时尤其要观察第二条任务。
- 小显存首次用 480×272、目标 2 秒、单任务和固定种子试跑。目标时长由潜变量帧数取整，5 秒短片可能只解出约 4.88 秒的画面。模型原始训练片长为 10 秒。
- 8–12GB 只作实验级配置。不能按 8 次模型前向推断 8GB 显存就足够。请先验证短片再调整；精修任务会增加额外负载。不得把模拟上限当作实卡测试。

| 实际设备或试验上限 | 分层处理策略 | 首测建议 |
|---|---|---|
| 约 8 GiB | 单个专家头，注意力阈值 8192，优先 CPU 视频 VAE | 2 秒试跑，主存不足先换机 |
| 约 12 GiB | 单个专家头，阈值 12288，优先 CPU 视频 VAE | 同上 |
| 约 16 GiB | 单个专家头，阈值 16384 | 短片试跑，检查峰值 |
| 约 24 GiB | 整层解量化，阈值 32768 | 2 秒，再试 5 秒 |
| 约 32 GiB | 整层解量化，阈值 65536 | 先确认内存和磁盘读取 |
| 48、60、80 GiB 及更大 | 沿用上游 48GB 分层参数，阈值 131072 | 先试跑，再验证标准档和精修 |

表中档位来自 [分层节点的实际代码](https://github.com/neural-dreamer/comfyui-nd-magi2-offload/blob/6e1c64eff17e1cd631332336bbb72b6e6ab1a491/vendor/magi2/inference/utils/vram_budget.py)，不是保证的显存占用。60GB 和 80GB 不需要把整个模型塞入一张卡。仅用显存标签无法判断硬件兼容性。

## 新环境安装与试跑

选择干净的父目录或专用实例。不要在已装 Pro 的 ComfyUI 中叠装同名节点。

```bash
cd /root/magi2-studio
./studio setup stream
python3 tools/nd_profiles.py 8 12 16 24 32 60 80 --distilled
./studio weights --plan
./studio weights --source cn
./studio start
./studio gpu-check
./studio validate
./studio probe --wait
./studio run --seconds 2 --preset draft --steps 8 --seed 42 --prompt '清晨的雪松林里，赤狐轻轻转头，远处传来松涛，无配乐。' --wait
```

云端预装镜像跳过 setup。若已有外部 Lite 目录，可用 `./studio weights --reuse /已有的Lite目录 --source cn` 链接校验符合的文件，补齐适配器。只需要适配器时运行 `./studio weights --only adapter`。检查通过后从 6006 进入，点击 ComfyUI 即可打开原生画布。用 00 号工作流做免权重自检，01–07 为真实生成任务。

## 如何减小峰值

先正常停止服务。确认两边都无任务后执行 `./studio stop`，再用 `STREAM_SAFE=1 ./studio start` 请求更保守的模式。它会采用更小的分块、按头处理和更严格的精修内存控制。需要恢复默认模式时，停止后重新运行 `./studio start`。

大卡可用 `STREAM_LIMIT_GIB=60 ./studio start` 做受限配置试验，也可以按需要指定 8、12、16、24、32、48 或 80。数值不能高于当前 GPU 可用的总容量。此参数只限制当前进程内的 PyTorch 分配器，不能限制驱动、其他进程或所有 CUDA 库的开销。请结合 nvidia-smi 的总占用判断。它不会改变租用规格或单价。

## 技术细节与限制

1. 启动时读取实际显存和上限，保留文件映射和分层策略。在独立复制的推理目录中，先从主存筛选 Stable Audio Open 的解码器参数，再把所需解码器移入 GPU，避免将完整约 4.85GB 音频文件同时放到显卡上。原上游 Git 树未改写。
2. LoRA 按 SHA-256 和 tensor 结构双重核对，只在 `weights_only=True` 下读取。224 对增量均针对浮点层。216 对可直接应用，8 对按分组投影的输出行展开 B。低秩因子展开后 209,584,128 字节，目标 BF16 权重约 5.43 GiB。通过模型副本挂载，不直接改写基础文件。
3. 基础阶段使用连续时间、固定的 9 个时间点、8 次单分支 Euler 前向。视频与音频引导规范化到 1，不跑负向生成分支。不能用其他步数替换。精修仍用独立 5 步及原有负向条件。原始 LoRA 与调用方式见 [上游说明](https://github.com/feifeibear/MAGI-2-Preview-Distill)。
4. 8 步短片、首帧与量化结合可能影响画面、声音和动作。遇到明显质量损失时，保留输入和种子，使用独立 Lite 或 Pro 标准档比较。不要将 MiniMax H3 的 LoRA 或 MAGI-2 482B 的 DMD2 直接用在此工作流。

[适配器清单](../resources/adapter.json) · [适配器声明](../licenses/Distill-NOTICE.txt) · [Apache 2.0](../licenses/Distill-Apache-2.0.txt) · [组件声明](credits.md)
