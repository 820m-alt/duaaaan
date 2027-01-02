# H3 v2 · 恢复后如何核对

[返回部署目录](../CLOUD.md) · [H3 Desk 1.3 使用说明](../../../ops/h3-inspect/QUICK.md) · [运行版本源码](https://github.com/820m-alt/duaaaan/tree/4fbdc0ecd0ebff0bbd6f0257d5d515b2efbec286/ops/h3-inspect)

本文对应 [H3 版本页](https://www.autodl.art/i/820m-alt/duaaaan/H3-ComfyUI-Desk-INT8)的 **v2**。v1 包含创作台 1.2。v2 的 1.3 快捷页支持选择 PNG、分项填写、单任务提交、刷新后继续查看、在线播放和下载。原生 ComfyUI 仍可使用。公开可租性需另外从未登录页面展开版本下拉框，并以能成功创建实例为准。

## 系统盘内有哪些内容

- `/root/00-H3-GPU.ipynb` 是[中文首启笔记本](00-H3-GPU.ipynb)。唯一可执行的单元查看显卡、内存、剩余空间和文件计划，不获取模型或提交任务。
- `/root/h3` 指向 `/root/duaaaan/ops/h3-inspect/h3`。代码是固定提交 `4fbdc0e` 的稀疏检出，包含 69 项校验文件、原生模板、自制输入和许可。不要在这个裁剪版目录执行整库升级，以免意外取回其他工程。
- `/root/ComfyUI` 对应 a277b5bf、0.46.0。Python 3.12 在 `/root/magi2-studio/.venv/bin/python`，沿用已有通用依赖，包括 PyTorch 2.12.1+cu130。镜像没有预装 H3 的生成权重和 Qwen 文案服务。H3 运行不依赖三呆的专用 LoRA。
- 模型和输出保存在系统盘以外。默认模型库为 `/root/autodl-tmp/h3-models`，用户工作区为 `/root/autodl-tmp/h3-desk-13`。建议为六件首帧权重保留一个有 50 GiB 可用空间的 SSD 卷。双参考、其他精度和长期留存需要额外空间。

## 空盘检查与准备文件

在新机器的终端执行第一组命令。只检查环境和安装内容，不分配任务。首次查缺会列出缺少的文件。

```bash
nvidia-smi
cat /sys/fs/cgroup/memory.max
df -h /root /root/autodl-tmp
git -C /root/duaaaan rev-parse HEAD
(cd /root/duaaaan/ops/h3-inspect && sha256sum --quiet -c CHECKSUMS.txt)
/root/h3 plan
/root/h3 check
```

如果使用已有文件库，在当前终端先设置 `export H3_MODELS=/实际路径/models`。缺件时先查看 [MiniMax H3 条款](../../../ops/h3-inspect/templates/MiniMax-H3-COMMUNITY-LICENSE.txt) 和 [来源清单](../../../ops/h3-inspect/templates/models-and-source.json)。在有权使用的情况下，执行 `/root/h3 fetch` 或 `/root/h3 fetch --source mirrors` 其中一种。也可从同一账号已核验的同区模型目录复制，不要复制私人工作区和旧任务历史。完整文件校验会读取约 42.72 GB，刚通过同一批文件校验的可直接使用。重新开终端要保留相同的模型目录。

```bash
/root/h3 check --verify
/root/h3 validate --template i2v
/root/h3 start24
```

## 正式生成

1. 让程序保持在前台。远程环境在自己电脑上另开终端，把 SSH 参数替换为自己的连接方式。使用本机时直接看下一项。

   ```bash
   ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:18762:127.0.0.1:18762 -p PORT USER@HOST
   ```

2. 从本机打开 [快捷页](http://127.0.0.1:18762/duaaaan-h3/quick.html) 或[原生画布](http://127.0.0.1:18762/)。首帧示例为纸船，Turbo 8 步、0.4 MP、1:1、目标 5 秒、种子 3021。选择一个入口排队。不要把无认证的原生端口开放到公网。
3. 若要复测下表，使用下面的基准命令代替在网页点生成。保持队列为空，在服务器第二个终端执行。只运行一次，使用一个不存在的新报告目录。命令使用随包基准图，未导出的网页草稿不参与。此步骤会使用真实算力。

   ```bash
   /root/h3 benchmark --template i2v --record /root/autodl-tmp/h3-run-01 --run
   ```

4. 原片在 `/root/autodl-tmp/h3-desk-13/output/video`。先播放、下载并核对，再停服务。若使用租用的显卡，另在平台确认关机。存储保留期和费用需要单独管理。

## 可选的只读核查工具

将此目录中的 [verify.py](verify.py) 保存到本机或服务器的独立目录。它是镜像封装后加到 GitHub 的核验脚本，镜像里无需预装。使用 Python 3.10 及以上。

```bash
# 已还原的 v2 主机，检查入口、程序清单、主程序与原始笔记本
python3 -B verify.py
# 在服务器端核对快捷服务。只读取固定状态，不传提示词、图片或创建任务
python3 -B verify.py --service 18762
# 也可以在普通电脑上检查下载解压的独立 1.3 工具包
python3 -B verify.py --bundle /实际路径/h3-inspect
```

校验清单固定到本次发行，修改笔记本或升级脚本会触发不匹配。验证程序不向外部服务发送任何信息，不替代权重哈希检查、实际成片和镜像公开可租性验收。

## 实际还原记录

**2027-01-02 UTC，私有快照已还原，访客版本列表仍为空。** 这次在原项目的 v1 之外提交了 v2，保留旧版本。作者端 v2 对应 H3 Desk 1.3、PyTorch 2.12.1、CUDA 13.0，快照 1.84 GB。快照只含系统盘。模型、视频、临时工作区和之前的运行历史未随系统盘还原。

先在原环境完成[封装前基准](rtx3090.json)，随后用保存好的同一份私有快照创建另一台机器。新实例初始数据卷约 50 GiB，找不到原机的模型目录与工作区。执行 `/root/h3 plan` 显示缺少全部六项，`/root/h3 start24` 在空盘停止，没有排队或自动下载。核对了 69 个发行文件、入口、笔记本和 ComfyUI 主文件。在同一账号内跨实例只复制六件模型所在目录，逐件校验 SHA-256，合计 42,720,628,151 字节。然后用上述命令启动，九项网页资源与发布包一致。

| 运行入口 | 引擎事件耗时 | 全卡采样最高值 | 输出 |
|---|---:|---:|---|
| 封装前的 1.3，标准首帧 | 92.111 s | 22,890 MiB | 640×640、124 帧 |
| 新实例，原生基准命令 | 89.008 s | 22,890 MiB | 640×640、124 帧 |
| 新实例，快捷页提交已润色文字 | 88.090 s | 22,892 MiB | 640×640、124 帧 |

详见[还原后两条运行记录](restore-report.json)。均使用 RTX 3090 单卡、24,576 MiB、驱动 595.71.05、主存配额 90 GiB、ComfyUI 0.46.0、PyTorch 2.12.1+cu130。每项一次，未清空系统页缓存。时间来自执行开始和完成事件，不含取权重、启动、手工编辑、浏览器下载、平台初始化等时间。两组样例的原生记录均无节点缓存命中。请勿用三次计时判断版本加速幅度。

- 从恢复机的“更多参数”点击“24 GB 实测参数”后下载可编辑画布，与[随包 UI 图](../../../ops/h3-inspect/examples/MiniMax-H3-I2V.json)解析后的对象一致。点击此预设没有产生额外任务。
- 基准输出文件的 SHA-256 与[第一次 3090 原生 API 记录](../../../ops/h3-inspect/evidence/i2v-3090.json)和封装前记录相同。快捷页使用先前另一文字会话的 Qwen3-8B 改写句，不在恢复实例同时启动两个模型。41 个节点中只有两处正向文字不同，原片含 H.264 和 AAC。浏览器播放后下载，与服务端文件及[先前快捷页纸船记录](../../../ops/h3-inspect/evidence/quick-3090-boat.json)一致。只公开摘要，不分发 H3 输出文件。
- 这两组特定样本的匹配不保证其他硬件、软件版本、输入或种子会逐字节复现。镜像不预装 8B，视频条件仍由 H3 专用 Qwen3-VL-32B 提供。24 GB 下双参考未验证。
- 完成后已确认服务器队列为空，停止服务并关闭恢复实例。公开租用验收还需等待版本出现在访客可选列表，再通过公开入口验证。私有快照验证无法证明平台已上架。

Powered by MiniMax H3 · [工具声明](../../../ops/h3-inspect/NOTICE) · [模型及输出的许可](../../../ops/h3-inspect/templates/MiniMax-H3-COMMUNITY-LICENSE.txt)
