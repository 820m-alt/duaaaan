# SSH 部署清单

## 先确认项目与目录

Studio 采用独立的 FastAPI 进程管理任务，实际推理由单独的 ComfyUI 进程执行。Pro 用 Colnb83 的原生节点，Lite、Stream 和 Compact 用 neural-dreamer 的分层加载节点。Compact 的 FITQ 主模型另用专门的 Preview 解码器。Stream 另有专用的 8-NFE 节点。INT8 版使用 [独立分支和部署方法](int8.md)。两个节点包注册相同的模型类型，必须分别放进不同的 ComfyUI 安装目录。请在干净实例上选择一个版本。

- 默认 Linux x86-64、Ubuntu 22.04、Python 3.12、Git、Bash、NVIDIA 驱动。平台基础镜像选 **PyTorch 2.12.1 / Python 3.12 (Ubuntu 22.04) / CUDA 13.0**。安装工具会复用匹配的 PyTorch，其他 Python 依赖写到独立的 `.venv`。CUDA 13.0 需要主机驱动支持。具体组合以 `torch.cuda` 实测为准。
- 系统盘放 `/root/ComfyUI`、`/root/MAGI-2-preview`、`/root/comfyui-magi2-native` 或 `/root/comfyui-nd-magi2-offload` 以及 `/root/magi2-studio`。推理使用节点包自带的兼容实现，官方 Preview 仓库保留用于阅读、核对和独立部署。
- 默认数据盘 `/root/autodl-tmp/magi2` 下，`models` 存权重，`input` 存规范化的图片，`output/Studio` 存视频，`state` 存数据库和访问码，`comfy` 存原生配置，`logs` 存日志，`cache` 和 `work` 存临时数据。普通主机请设置 `MAGI_HOME`。普通 Linux 用户也可装在有写权限的父目录下。
- 纯 CPU、无卡模式仅用于下载、编辑、校验和易用性测试。Pro 建议单张 RTX PRO 6000 Blackwell 96GB，主机内存 100–120GB。默认 GPU 分时编码，CPU 常驻模式应额外预留约 64GB 空闲主存。Lite 面向单张 RTX 5090，分层读取约 72GB 主模型，优先高内存和本地 SSD，具体实测见验证记录。
- 需要系统自带的解压工具和可用网络。预编译 UI 已随包提供。重新编译需要 Node 24 与 npm。Python 包版本见 `backend/requirements.txt`、`resources/runtime.txt`、两个上游仓库各自的 `requirements.txt`。PyAV 负责 Studio 的 MP4 编解码。建议安装 FFmpeg 和 ffprobe 做独立复核。

## 1 · 登录与检查机器

已从 Studio 社区镜像创建实例可用 [本地连接助手](connect.html) 直接连接，或跳到第 3 步，也可打开 /root/00-开始使用-MAGI-2.ipynb。以下 `PORT` 和 `HOST` 要用实例详情的 SSH 端口与主机名替换。

```bash
ssh -p PORT root@HOST
```

预期进入自己的实例终端。首次连接请核对目标主机。不要把账号密码放入安装脚本。

```bash
uname -m
nvidia-smi --query-gpu=name,memory.total,memory.free,driver_version,compute_cap --format=csv
df -h /root /root/autodl-tmp
cat /sys/fs/cgroup/memory.max 2>/dev/null || free -h
```

预期为 `x86_64`。GPU 开机时能看到显卡和可用显存，Pro 参考算力为 12.0。无卡模式下 GPU 查询可失败。确认数据盘空间后再下载。若机器显示的空闲内存是整台宿主机的，优先参考容器的 cgroup 限额。

## 2 · 干净主机只需执行一次

完整源代码从 [GitHub 主仓库](https://github.com/820m-alt/duaaaan) 获取。已下载过且校验通过的副本可直接使用其中的 `source/magi2-studio`。现有 v1 镜像如需升级，请按 [更新说明](update.md) 使用小型升级包。升级包不含完整的安装资源。

```bash
# 仅用于全新 AutoDL 环境。已有 Studio 的镜像跳至第 3 步。
(
  set -eu
  cd /root
  test ! -e /root/magi2-studio && test ! -L /root/magi2-studio || {
    echo '已有 Studio，请先确认现有版本，勿覆盖。' >&2
    exit 2
  }
  git clone --depth 1 --branch main https://github.com/820m-alt/duaaaan.git
  cd duaaaan
  sha256sum --check --quiet SHA256SUMS.txt
  cp -a source/magi2-studio /root/magi2-studio
  cd /root/magi2-studio
  export PATH="/root/miniconda3/bin:$PATH"
  python3 --version
  ./studio setup stream
)
```

选择与权重匹配的 setup 命令，只运行一种。示例为 Stream。Pro 用 `./studio setup pro`，Lite 用 `./studio setup lite`，[Compact](fitq.md) 用 `./studio setup fitq`，INT8 用 `./studio setup int8`。不要在同一套目录先装一个再换另一个。随包的 [上游源码](../vendor/README.md) 由 Git 校验后离线检出，Python 和系统软件仍需安装。

若使用普通 Ubuntu 主机且缺少前置工具，可用系统包管理器安装 `git curl build-essential ffmpeg libgl1 libglib2.0-0 libsndfile1`，并提供含 venv 的 Python 3.12。AutoDL 不必安装 Docker。源码中缺少前端构建目录时，安装程序会在 frontend 中执行 `npm ci` 与 `npm run build`。

预期输出上游提交号、Torch、Triton、CUDA 版本及安装完成。已有仓库版本不符时保留原目录并终止，改用干净父目录。不要把其他项目的 ComfyUI 环境覆盖掉。

## 3 · 验证版本与所需的磁盘空间

```bash
cd /root/magi2-studio
cat edition.txt
./studio doctor
./studio weights --plan
./studio weights --plan --refiner
```

返回缺失文件和总字节数。Pro 基础 24 项，精修 25 项。Lite 和 Compact 基础 4 项，精修 5 项。Stream 如果已内置适配器，数量与 Lite 相同，未内置则各多 1 项。INT8 文生 7 项、首帧图生 8 项、含精修 9 项。新版的 `required_free_bytes` 已考虑断点文件实际占用及新下载的 3 GiB 保留空间。`unverified` 是存在但尚未完成校验的项。校验标记存储为同名 `.ok`。刚复制的文件即使大小正确，也需先核验。系统盘不用于存权重。

## 4 · 下载或复用模型

先阅读 [组件授权](credits.md)，不要并发写同一个模型目录。

### 先复用已经挂载的相同文件

```bash
cd /root/magi2-studio
./studio weights --link-cache --plan
./studio weights --link-cache
./studio weights --plan
```

第一条只查文件名和大小，possible_cache 显示可能匹配的名称。第二条不联网，只在完整 SHA-256 与固定版本相符时建立软链接。网页「运行环境」也会在发现候选文件时提供「核验并复用」。最后一条确认还缺什么。未发现候选时可直接下载。

默认检查当前 ComfyUI 的 models 目录和平台已挂载的公共文件。AutoDL.Art 应用中的 [公共模型](https://www.autodl.art/app/common/model) 与普通算力实例不同。只有系统实际存在 `/.autodl` 时才会检查已知候选路径。目前只收录两个 Wan VAE 和一个 Stable Audio 检查点的候选位置，未将同名或体积相近的上传当作验证完成。平台可调整供给，参考 [公共模型文档](https://www.autodl.art/docs/app_model/)。

已有自建权重卷可在启动前使用 `export STUDIO_MODEL_CACHE=/mnt/cache-one:/mnt/cache-two` 指定可信的绝对根目录。只检查固定清单内的相对文件，不递归搜索。原文件应持续可读。不会覆盖已存在的目标、删除部分下载或自动替换失效链接。

### 只补缺段，拒绝从头下载

此选项见新版 main 的 `./studio weights --help`。已发布的 RC4 云镜像没有这个新增开关。先暂停原有下载，检查 `.part` 和 `.parts` 是否对应同一份清单。使用已确认的完整分块数量替换下例的 646。该选项仅在主模型只有一个文件时可用，不能与复用、精修、计划或单独校验混用。

```bash
./studio weights --only core --resume-min-blocks 646 --source cn
```

在 71,829,599,560 字节的 NVFP4 主模型上，646 个起点若都有效且不含末块，余下 425 个区间共 28,477,273,416 字节。已记录不代表已通过验证。新版会在完成后重算全文件 SHA-256，未通过就保留分块表和半成品，不能用改名绕过。若另一台自有机器已有完整权重，可先用 [跨区分块核对工具](https://github.com/820m-alt/duaaaan/tree/main/ops/preview-transfer/) 做只读比对或按块搬运，避免转移全部文件。不要并发写入同一目录。

### 再选择下载或校验方式

以下为三种替代操作。

```bash
./studio weights --source cn
```

默认国内路线按清单使用魔搭 ModelScope 和 HF Mirror，后者是第三方镜像。需要精修可加 `--refiner`。可访问 Hugging Face 官方站时可选择 `--source hf`。不发送令牌。每个文件 SHA-256 校验通过才改名启用。中断后原命令续传。若希望关闭 SSH 窗口后继续下载，可改用以下命令。

```bash
mkdir -p /root/autodl-tmp/magi2/logs
nohup ./studio weights --source cn --refiner > /root/autodl-tmp/magi2/logs/manual-fetch.log 2>&1 < /dev/null &
tail -f /root/autodl-tmp/magi2/logs/manual-fetch.log
```

按 Ctrl+C 只退出 tail。看到完成后运行 `./studio weights --plan --refiner`，预期 `missing` 为空。下载过程不会自动开卡或改变磁盘容量。

已有文件可复用。把示例目录换成自己的持久目录。

```bash
./studio weights --reuse /mnt/existing/ComfyUI/models --verify
```

这条命令只核验并链接匹配内容，缺文件时会报告第一个缺项。去掉 `--verify` 会下载缺少的项。可重复指定 `--reuse`，已有文件在链接期间须保持可读，容器内也必须能解析链接。模型完整校验可用 `./studio weights --verify --refiner`。旧数据盘、其他版本权重或不同文件名不能直接混用。

## 5 · 启动及访问

```bash
cd /root/magi2-studio
./studio start
./studio status
./studio key
```

会返回工作区端口、启动模式和日志位置。引擎单独加载，初次 `connected` 可能为 false。无卡模式默认开启管理页，模式显示 `portal`，无需加载 Torch。正常 GPU 开机、引擎注册且对应的基础权重校验完毕后，`connected`、`registered`、`gpu_ok` 和 `ready` 都应为 true。还需额外检查精修文件是否齐全。访问码相当于个人工作区权限，不要公布。

在另一窗口的本机终端保持以下 SSH 隧道。只需转发一个端口。

```bash
ssh -N -p PORT -L 127.0.0.1:6006:127.0.0.1:6006 root@HOST
```

预期 SSH 不再打印内容。打开 [Studio](http://127.0.0.1:6006)，登录后点顶栏 [ComfyUI](http://127.0.0.1:6006/comfy/) 进入原生画布。若出现「从模板开始」，关闭此窗口。按 W 展开「MAGI-2 Studio」，从 00 号免权重自检开始。01–05 是生成预设。若本机端口冲突，可仅修改转发左端，例如 `127.0.0.1:16006:127.0.0.1:6006`。如果通过 AutoDL 自定义服务访问，先配置可信地址白名单。停止现有进程后用 `./studio start --web`，只将 6006 暴露给可信网关。不要公开 8188。

## 6 · 从环境自检到真实推理

INT8 的 `./studio gpu-check` 检验 CUDA INT8 矩阵乘法及 MoE 导入。其余版本运行 `./studio gpu-check` 可用小型合成张量对比节点包的 Triton NVFP4 解码结果与其 PyTorch 参考实现。它还验证基础 Transformer 结构能否创建。这个检查需要 GPU，不下载检查点，不证明实际成片质量。若是较早发布的版本没有此子命令，可先使用下列通道检查。

```bash
./studio probe --wait
./studio run --prompt '雪地里一只赤狐向右缓步行走，近处有踩雪声，远处有松涛，无配乐。' --preset draft --seed 42 --wait
./studio run --image frontend/public/tea.png --aspect tall --prompt '清亮的茶汤缓缓落入杯中，微距镜头，听得见水流声，无配乐。' --preset standard --seed 120 --save /root/autodl-tmp/tea.mp4
```

第一条只生成色条和静音轨。第二条才会加载 MAGI-2，第三条是独立的竖屏正式任务，耗时更长。成功时有任务编号、分辨率、帧率、音视频编码和实际时长。Lite、Stream、Compact 和 INT8 都可加 `--seconds 2` 先短测。首跑包括读盘和编译，不能按理想热态估时。

## 7 · 停止、备份和计费

```bash
./studio history
./studio stop
```

停止只管理本站启动的进程。若仍有任务，先完成或用 `./studio cancel 任务编号` 中止。下载由单独的 nohup 命令启动时不随此命令退出。查看进度后再操作。

在本机执行以下命令，备份成片、输入和参数库。访问码需单独保管。若数据不小心放入系统盘，不应直接公开保存整盘。

```bash
mkdir -p ./magi-backup
scp -P PORT -r root@HOST:/root/autodl-tmp/magi2/output ./magi-backup/
scp -P PORT -r root@HOST:/root/autodl-tmp/magi2/input ./magi-backup/
scp -P PORT root@HOST:/root/autodl-tmp/magi2/state/studio.sqlite3 ./magi-backup/
```

待备份完成，在控制台关机。关机不等于释放，平台可能继续收取扩容或存储费。释放实例会清空本地数据。请核对实际规则与备份再决定。参考 [AutoDL SSH 隧道](https://www.autodl.com/docs/ssh_proxy/)、[无卡模式](https://autodl.com/docs/save_money/) 与 [费用规则](https://www.autodl.com/docs/price/)。
