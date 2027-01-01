# 482B 正式版的独立部署

## 先选对项目

本套 Studio 版本均针对 114B Preview。官方 482B 代码在 [SandAI-org/MAGI-2](https://github.com/SandAI-org/MAGI-2/tree/7d76568cc97cae2c9788b4173a9a31cbf7e2f91c)。以下说明以该提交为准，且不承诺在本次单卡设备上运行。官方参考管线是多卡 Python 入口，源码没有提供与 Studio 相同的 REST 服务。不能把正式版的分片拷入 Preview 目录使用。

[正式版许可与可接受使用政策](https://github.com/SandAI-org/MAGI-2/blob/main/LICENSE) 对商业使用、托管、衍生模型与再分发作出专门限制。商业使用及对外提供托管推理需核实独立书面授权。发布前保留 LICENSE、NOTICE、THIRD_PARTY_LICENSES.md 并核对第三方权重条款。本套 Studio 不加载也不再分发这些正式版资源。

## 参考要求

- 官方 README 的 BF16 参考路径使用 8 张约 240GB 显存 GPU，一张卡常驻约 146GB 权重。报告的首卡常见峰值约 195GB，极端长片可更高。该数据仅描述此参考实现。社区已有其他量化/流式运行路径，使用不同代码、权重和许可约束。
- 参考 PyTorch 2.9、CUDA 13.0、FlashAttention 至少 2.7.4、cuDNN 至少 9.15、Transformers 5.17.0。以官方 Dockerfile 的完整构建为准，基础镜像为 NVIDIA NGC PyTorch 25.10。普通主机还需要 NVIDIA Container Toolkit。
- 主检查点 [sand-ai/MAGI-2](https://huggingface.co/sand-ai/MAGI-2) 约 965GB。另需 [TurboVAED](https://huggingface.co/sand-ai/MAGI-2-TurboVAED)、[Qwen3.5-27B](https://huggingface.co/Qwen/Qwen3.5-27B)、[Wan VAE](https://huggingface.co/Wan-AI/Wan2.2-TI2V-5B) 与 [EAR VAE](https://huggingface.co/earlab/EAR_VAE)。总共约 1.03TB，建议单独预留 1.2TB 以上 SSD 并另计缓存、构建与成片空间。

## 具备上述条件的主机

确认可按许可证使用后，在独立主机运行下列命令。不要在本次 170GB 实例上执行正式版下载。示例使用全新的 /data/magi2-official 作为项目及权重目录。

```bash
mkdir -p /data/magi2-official
cd /data/magi2-official
git init
git remote add origin https://github.com/SandAI-org/MAGI-2.git
git fetch --depth 1 origin 7d76568cc97cae2c9788b4173a9a31cbf7e2f91c
git checkout --detach FETCH_HEAD
git rev-parse HEAD
nvidia-smi --query-gpu=name,memory.total --format=csv
df -h .
mkdir -p ckpt/{base,turbo_vae,text_encoder,vae,ear_vae} output
```

预期提交号一致，能看到 `configs/magi2.json`、`inference/pipeline/entry.py`、`scripts/run_demo.sh` 和 `assets`，显存、磁盘达到需求。

```bash
python3 -m venv .downloader
.downloader/bin/python -m pip install huggingface_hub
.downloader/bin/hf download sand-ai/MAGI-2 --local-dir ckpt/base
.downloader/bin/hf download sand-ai/MAGI-2-TurboVAED --local-dir ckpt/turbo_vae
.downloader/bin/hf download Qwen/Qwen3.5-27B --local-dir ckpt/text_encoder
.downloader/bin/hf download Wan-AI/Wan2.2-TI2V-5B Wan2.2_VAE.pth --local-dir ckpt/vae
.downloader/bin/hf download earlab/EAR_VAE pretrained_weight/ear_vae_44k.pyt --local-dir ckpt/ear_vae
du -sh ckpt/*
test -f ckpt/ear_vae/pretrained_weight/ear_vae_44k.pyt
```

核对主模型分片与索引，视频解码器、编码器及两个 VAE 均存在。建议保存每个仓库实际下载的 revision 供复现。

### 推荐使用官方构建环境

```bash
cd /data/magi2-official
docker build --build-arg BUILD_INFO="$(git rev-parse --short HEAD)" -t magi2-base:7d76568 .
docker run --rm --gpus all --ipc=host \
  -v "$PWD":/workspace:ro -v "$PWD/ckpt":/workspace/ckpt:ro -v "$PWD/output":/workspace/output \
  -w /workspace -e PYTHONPATH=/workspace -e MAGI2_CKPT_ROOT=/workspace/ckpt \
  magi2-base:7d76568 torchrun --nproc_per_node=8 inference/pipeline/entry.py \
  --prompt 'A single red fox walks through new snow. Quiet crunching and wind in the pines, no music.' \
  --resolution 540p --aspect-ratio 16:9 --seconds 5 --fps 12.5 --seed 42 --no-enhance --output output
```

官方镜像提供依赖，代码与检查点通过卷挂载。输出会写入宿主机 output 目录。已有官方运行时也可从 Studio 仓库使用 `docker/Dockerfile.infer`，构建时传 `--build-arg BASE=magi2-base:7d76568`。该薄封装已经设置 torchrun 入口，启动只传推理参数。

### 已经有匹配依赖的裸机

在具备上述 PyTorch、CUDA、cuDNN 和 FlashAttention 的专用 Python 环境中运行。若缺少兼容二进制，请先使用上面的官方构建。

```bash
cd /data/magi2-official
python -m pip install -r requirements.txt
python -c 'import torch, flash_attn, transformers; print(torch.__version__,torch.version.cuda,torch.backends.cudnn.version(),flash_attn.__version__,transformers.__version__); assert torch.backends.cudnn.version() >= 91500'
export PYTHONPATH="$PWD"
export MAGI2_CKPT_ROOT="$PWD/ckpt"
export PYTORCH_ALLOC_CONF=expandable_segments:True
export NCCL_ALGO='^NVLS'
export NCCL_NVLS_ENABLE=0
torchrun --nproc_per_node=8 inference/pipeline/entry.py \
  --image assets/sample_000.jpeg --prompt-file assets/sample_000.txt \
  --seconds 5 --resolution 540p --fps 12.5 --seed 42 --no-enhance --output output
```

预期多进程初始化成功，首个 rank 保存有声 MP4。若需参考图、音视频联合条件，请按上游说明使用 `--reference-groups` 或 `--samples`。在获准的独立环境做服务化时，应实现新的受限 worker，用参数列表调用此入口，并按输出文件及退出码核实成片。当前 Studio 没有把正式版伪装成可用引擎。

## Preview 官方原始管线

如需原始 Preview BF16 和官方精修，请另读 [Preview 参考说明](https://github.com/SandAI-org/MAGI-2-preview)。参考部署为 8 张 Hopper、Python 3.12、MagiAttention、MagiCompiler、FFmpeg 与约 307GB 检查点。Studio 的 Preview NVFP4 通过节点包自带的兼容实现运行，直接调用官方 Preview CLI 需要另外配齐原始依赖和权重。
