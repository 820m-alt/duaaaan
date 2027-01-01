# 在 INT8 环境试用专家层 INT4 存储

适用对象为 114B Preview 的 **appmana INT8 ConvRot** 专用版。此选项保留原始权重不动，另存三片有符号 4 位专家权重。它通过分组压缩降低盘上体积，运行时由 CPU 逐头读取并还原为 INT8，再走原有的 W8A16 计算。页面上的 G16 指 16 个值一组。该实现没有原生 W4 乘法加速，额外解码可能增加耗时。画质和低显存表现需要看实际镜头。

本版使用工具包 0.1.1。早期 0.1.0 的 GPU 诊断可能因不固定的累加顺序误报不匹配，建议使用新版。修订只改变独立测试进程，未降低误差要求，未改变转换格式和生产采样方式。

## 先核算空间

| 项目 | 十进制 GB |
|---|---:|
| 初始 INT8 主模型的三个分片 | 115.55 |
| 预期另存的 G16 三个分片 | 67.99 |
| 同时保留两套主模型 | 183.53 |
| 加上文本、视频、首帧、音频和精修的合计 | 226.36 |
| 试验数据盘建议总容量 | 250 或以上 |

上表的 G16 预计字节数为 67,985,087,852，按三份真实张量头计算，相对原始分片的 115,548,505,076 字节减少约 41.16%。体积不含下载缓存、试跑输出和系统盘。显存、主存和磁盘是三个独立资源。

## 前置要求

- 先完整部署 [INT8 专用版](int8.md)，确认命令 `cat edition.txt` 输出 int8。至少保存原始的索引、三片 INT8 主模型及文字、视频、音频配套文件。不要把正式版 482B、NVFP4、FITQ、其他 INT8 文件传给此程序。
- Linux x86-64，gcc 和 OpenMP。AutoDL 的 PyTorch 2.12.1、Python 3.12、CUDA 13.0 已有匹配的基础环境。工具运行时才编译 CPU 库。更换 CPU 型号后请用新的实验目录重新编译。使用 CUDA 还需要 BF16、Triton、可用的单张 NVIDIA GPU 和足够的主存。
- 所有转换由操作者在终端启动。网页端无法选择模型路径或执行编译命令。运行实验前先结束常规 INT8 两个界面的任务，确认正常停止，避免共用一张卡和端口。

## 1　无模型的 CPU 准备

```bash
cd /root/magi2-studio
./studio int4 prepare
./studio int4 profile
```

预期输出 native OK、portable OK、实验节点安装完成。第二条只读取包内的公开张量头，展示预计三分片体积。使用原生 CPU 优化的库仅适用于编译它的系统。已准备的同一目录会先检查插件完整性。独立工具包的 20 项单元测试无需模型。

## 2　先用一组专家头核验

```bash
./studio int4 smoke-cpu
./studio int4 smoke-gpu
./studio int4 smoke-source
./studio int4 pilot
```

第一条检查 CPU 路径，第二条在 GPU 上使用合成数据，第三条用已下载的 INT8 实际权重，最后一条只对小样本做转换计时。请使用内存充足的环境，普通 2GB 无卡实例不适合 Torch 冒烟测试。GPU 校验或文件检查失败时，保留日志并暂停，不要跳过校验强行生成。

## 3　完整另存与校验

```bash
./studio int4 pack
./studio int4 smoke-packed
```

先校验三片原始 SHA-256，再编码并校验三份衍生片。预期新目录含 s4store.json、三份 .s4store、来源与许可证。它拒绝覆盖已有输出。如果已经持有本工具生成的完整 G16 目录，执行 `./studio int4 verify` 后再做 smoke-packed，避免重复另存。模型校验较慢时请留意磁盘读速。

## 4　快捷界面和原生 ComfyUI

```bash
./studio int4 start
./studio int4 status
./studio int4 probe --wait
./studio int4 key
```

若已在本地运行 SSH 连接助手，请勾选「只建立 SSH 隧道」，然后用此实验工作区的访问码登录 6006。确认顶栏标记 INT4 · G16。进入原生 ComfyUI，按 W 打开 01–05。基础阶段应出现 `Magi2PreviewS4PagedLoader`，精修模型依旧使用原分支的 `UNETLoader`。`GET /api/status` 仍返回引擎 int8，另用 `expert_int4`、`int4_verified` 标记实际模式和本地校验状态。0 号色条只验收通路。主模型在计算前还会做完整校验。

```bash
./studio int4 run --prompt '雪林，一只赤狐向前迈出一步，踩雪声很轻，无音乐。' --seconds 2 --steps 8 --seed 42 --wait
./studio int4 history
./studio int4 stop
```

建议保持相同的初始图片、种子和提示词，与原始 INT8 作对照。这套 8 步是工作流步数，未使用 Stream 蒸馏 LoRA。完成后回到控制台关机。中止服务不能结束算力计费。

## 路径和数据边界

基础目录为普通版的 MAGI_HOME。默认模型文件夹为 `MAGI_HOME/models`，实验插件、SQLite、密钥、输入和输出另放在 `MAGI_HOME/studio-int4`。可在启动前设置绝对路径 `STUDIO_INT4_HOME` 和 `PREVIEW_S4_ROOT`。新分片默认位于 `MAGI_HOME/preview-g16`。普通 INT8 命令仍能使用原生检查点。实验工作区的 `./studio int4 weights --plan` 只列出共用的配套文件。G16 三片需另行验证。

若要调试引擎而不出片，`./studio int4 start --cpu` 能验证节点注册、色条和任务记录。缺少已验证的分片时正式提交会被阻止。实验路径不自行公开服务，也不会把任何权重上传给其他人。

## 实验结果如何阅读

公开片段取样涵盖 534,773,760 个 INT8 值，G16 加权相对 L2 约 7.421%。两个完整专家头的 512 个合成 token 产生约 6.481% 相对 L2，余弦相似度约 0.997994。指标反映局部数值误差，不能推断整片质量。开发机与远端 x86 主机均完成 CPU 编译和 20 项测试。独立工具包 `resources/s4-kit.tar.gz` 内含转换源代码、格式、精度实验、操作说明与上游许可。进度更新见 [验证记录](verification.md)。

[原始 INT8 仓库](https://huggingface.co/appmana/MAGI-2-preview-int8/tree/14bd09837669a3921cb4c7d530ab5c20085d4097) · [HiddenSwitch 分支](https://github.com/hiddenswitch/forks-pip-and-uv-installable-ComfyUI/tree/bbd354d4a59212c8a725d03437cf9ea38a0f390e) · [音频组件许可](credits.md)

音频解码组件 Powered by Stability AI。
