---
name: h3-inspect
description: 盘点已安装的 MiniMax H3 与 ComfyUI，核对单卡环境、权重和原生工作流，使用独立编辑器或非覆盖扩展制作首尾帧、双图参考画布，验证示例 API 图。适用于本机及获授权的 SSH 主机。
---

# MiniMax H3 工作流与单卡核验

先区分用户要做的是只读盘点、编辑、安装还是实际出片。以所选实例、实际加载器和执行记录为准。不要将 MAGI-2 的权重、LoRA、节点或测试结果套用到 H3。

## 24 GB 快捷创作

使用 [1.3 快捷入口](QUICK.md) 前先核对可用显卡、内存和六个已授权权重。 `./h3 start24` 只开服务，用户明确希望生成时才在网页点“生成视频”。提交前确认任务队列空闲、同卡文字服务已卸载。完成后核对 MP4、队列状态与显存，记录是从网页提交还是 API 基准。独立编辑器仍只编辑和导出。

## 正式 GPU 使用入口

先读 [显卡配置、RAM、磁盘、模型精度和加速器](GPU.md)。正式测试选择 GPU 按量开机，从 nvidia-smi 和容器主存上限核对实际规格。H3 专用镜像在 SSH 使用 /root/h3 plan、/root/h3 check、/root/h3 start。需要取缺件时核对范围与许可，再运行 /root/h3 fetch。自备环境用 ./h3。先检查 6 件或 8 件清单，不要重复取已有的模型。缺件时不启动实际生成测试。

默认用 --backbone int8 --encoder nvfp4。若用户选择社区 INT4，可用 --backbone int4 --encoder nvfp4 单改主模型，再用 --backbone int4 --encoder int4 看两项变化。5 种主模型与 4 种专用编码器是文件选择，40 组跨任务的编图检查不代表 40 组实机验证。量化模型用 quant_profiles.py 核对实际大小和哈希。普通文案 Qwen 与视频编码器分开。每次测试只改一项并附上实际运行记录。

## 先核实已有机器

1. 远端已有安装时，优先用用户授权的 SSH 连接。用当前实例页核对实例、主机、端口、用户名和主机指纹。首次连接核实指纹，指纹变化时先查明原因。不要禁用主机校验、转发认证代理、索取或传输私钥，也不要将密码、访问码或签名链接写入聊天、脚本和报告。
2. 初次检查只读。确认实际 ComfyUI 根目录、Python 环境、模型挂载、启动版本、可用显存、内存、磁盘及已有队列。不要读取密钥文件、整份环境变量、私人提示词或未授权的历史。以下示例在已核实的 Linux 主机执行，先替换实际路径。

```bash
COMFY=/path/to/ComfyUI
hostname
nvidia-smi --query-gpu=name,memory.total,memory.free,driver_version --format=csv
df -h "$COMFY" "$COMFY/models"
cat /sys/fs/cgroup/memory.max 2>/dev/null || free -h
```

3. 访问远端现有画布时，只转发已核实的服务端口。在本机终端使用 `ssh -N -o ExitOnForwardFailure=yes -p PORT -L 127.0.0.1:18188:127.0.0.1:8188 USER@HOST`。将 PORT、USER、HOST 和远端 8188 换成实际值。浏览器打开 `http://127.0.0.1:18188/`。不公开引擎或助手端口。
4. 在原生队列及已有快捷界面核对运行中和待处理任务。不要中断其他任务。安装、重启、下载、生成或付费操作须在授权范围内执行。开机空闲也可能计费，停止程序或 SSH 转发不会关机。结束时报告实际服务和实例状态，按授权处理关机，切勿误点释放。

## 核对文件和版本

以下命令在解压包根目录或仓库的 `ops/h3-inspect` 执行。只在脚本已存在的机器上运行，COMFY 必须指向该机的安装目录。先读 [单卡指南](HARDWARE.md) 和 [固定文件清单](templates/README.md)。

```bash
python3 -B check.py --models "$COMFY/models" --template i2v
python3 -B check.py --models "$COMFY/models" --template both --verify --json
```

- 单查多参考用 `--template r2v`。每张图六件，两张去重八件。首条仅比对路径和长度。确认磁盘已停止写入、挂载流量可接受后再全读，核对 `all_hashes_verified`。退出码 1 表示有缺项或未通过，2 表示参数或清单错误。
- 看到 `nested_candidate` 时检查实际加载器、软链接与额外模型目录，避免重复下载。清单只覆盖原始两张图，不包含应用私有分支。工作流参数索引也不能代替完整节点注册表。
- 3090 24 GB 先试剪枝 INT8 ConvRot，4090 24 GB 可再单测 FP8，5090 32 GB 在兼容软件环境下可用 NVFP4 原生计算。本包主模型为 INT8，NVFP4 AWQ 用在 H3 专用 Qwen3-VL-32B 编码器。普通 Qwen 8B 只用于辅助文案。不要用 `--use-ck-attention` 当作 NVFP4 开关。

## 安装库的文件名不一致时

按 [SSH 路径和内容校验](DESK.md) 用 bind_models.py 生成新目录。验证文件大小和 SHA-256 后，只在受信任的图副本中改加载器引用。不要自动改动用户原图或权重。可在安装插件的宿主进程设置 H3_DESK_BINDINGS，或用独立编辑器的 --bindings。对已修改过的模型库重新做内容校验。

## 选择创作入口

详见 [创作台](DESK.md) 和 [隔离启动与测速](LAUNCH.md)。使用已有 ComfyUI 时，优先用 launch_h3.py --setup 创建独立目录。--run 才启动服务，启动服务不会生成影片。benchmark_h3.py 默认只描述图，另加 --run 会提交一个真实任务，须先确认已获授权、图和模型相符、队列空闲及当前价格。选用自有或获授权素材。

- **独立编辑**。Python 3.10+，在本机运行 `python3 -B desk.py serve`，打开 `http://127.0.0.1:8778/`。可附加 `--models "$COMFY/models"` 做长度检查。先导出 UI JSON 再刷新或按 Ctrl+C 停止。若编辑器在远端，按上面的本机转发方式改用远端端口 8778。
- **原生 ComfyUI**。确认是本人可控的独立环境且队列空闲后，按需执行 `python3 -B desk.py install --comfy "$COMFY"`。只新增 `custom_nodes/duaaaan_h3`。同名已存在就停止核查，不覆盖、不删除。重启相应服务并刷新页面，点右下角「H3 创作台」。先保存原工作流，在空白画布打开草稿。导出 API JSON 前确认当前画布就是所选草稿。
- **素材与模型**。I2V 使用 FL2VA，先替换首帧，指定尾帧才接 `last_frame`。R2V 使用 Ref2VA，按图片顺序写 `<Picture 1>` 和 `<Picture 2>`。图片要先经 Load Image 上传或放入实际 input 目录。导出界面文件不会复制素材。
- **离线分镜**。默认使用本地规则。只有用户选择改写且已核实助手完全本机运行时，才按 DESK.md 指定助手端口。勿把密钥交给编辑器，勿将私人素材或提示语发给第三方。

## 分开报告结构验证和真实出片

在已激活的 ComfyUI Python 环境、含 `examples/` 的完整工具包中运行。此检查只验证随包两份示例 API 图，不验证用户当前画布，不加载模型或提交渲染。

```bash
python -B validate_export.py --comfy "$COMFY" --model-list installed
python -B validate_export.py --comfy "$COMFY" --model-list virtual
```

默认 installed 读取节点可见的文件名。virtual 补入清单名称以隔离结构问题。两项均不能代替全档哈希或实卡出片。扩展安装目录不含全部示例，请保留原包。

实际推理获授权后，先用实测例图，0.4 MP、5 秒、固定种子、24 GB 使用 PyTorch 注意力、专用 Turbo，关闭升频和上下文窗口。对照版本关 Turbo 改用 20 步，后续一次只改一项。两张原图的 Turbo 分别为 I2V 8 步、R2V 4 步。只计入完整执行的任务，核对缓存、峰值显存、耗时、画面首中尾及音轨。未实测时明确说明，不推断最低显存或加速比。

## 权利边界

遵守 [MiniMax H3 社区协议与使用政策](templates/MiniMax-H3-COMMUNITY-LICENSE.txt)。社区许可排除欧盟、英国、韩国和美国，输出使用与展示也受地域限制。使用 H3 的商业产品或服务须在界面显著标示 MiniMax H3。商业产品和服务年营收超过 2,000 万美元须事先取得书面授权。分发、商用或托管前另核对具体权重、配套授权和 [NOTICE](NOTICE)。工具与模板的 MIT 许可不授予模型商用权。

[SSH 单卡实测和计时范围](evidence/README.md) · [页面默认值与执行图的区别](SETTINGS.md)。RTX 3090 与 4090 均已在单卡 24 GB、90 GiB 主存配额下完成 0.4 MP 的首帧视频，命令用 `--mode pytorch`。双参考的原生图实测限 RTX 5090 和 5090 D。不要据此推定 24 GB 也支持双参考或更大画幅。
