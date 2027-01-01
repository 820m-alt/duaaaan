# MAGI-2 Preview Studio

一台实例，一个有声视频工作区。可以直接填写镜头描述，也能上传首帧、切到节点画布调整参数、批量比较种子，或在任务记录里重新打开某一次生成。

这是基于 [Sand AI MAGI-2 Preview](https://github.com/SandAI-org/MAGI-2-preview) 的独立社区工具，使用 114B Preview 对应的 NVFP4、FITQ 或 INT8 ConvRot 量化文件。482B 正式版的环境、权重与许可另见 [官方版部署](docs/official.md)。两条路线不共用检查点。

## 一次启动，两种界面

进入 6006 后，直接填提示词可以用快捷创作台。点击顶部 **ComfyUI**，会在新标签页打开完整原生界面。若第一次出现模板向导，关掉向导，按 W 打开「工作流」，展开 **MAGI-2 Studio**。先打开 **00-环境自检（免权重，先运行本项）** 点「运行」，几秒后应看到两秒测试色条。01–05 是五套真实生成预设，需先下载对应的模型。两个界面共享同一张卡与模型，任务记录各自独立。浏览器不用再单独映射 8188。

## 已经租用了带 Studio 的 AutoDL 镜像

最短路径是在自己电脑上下载并双击 [连接助手](docs/connect.html)。只粘贴控制台的 SSH 指令，复制生成的一行到 PowerShell 或终端，核实后运行。它会同时启动 Studio 和建立本地转发。密码只在本机终端输入。勾选「只建立 SSH 隧道」可连接已运行的镜像。助手无需联网解析指令，不会租卡或购买磁盘。

### 手动连接

打开 JupyterLab 根目录的 **00-开始使用-MAGI-2.ipynb**，也可以在终端用一行命令 `bash /root/magi2-studio/scripts/quickstart.sh` 启动并查看访问码。逐步操作如下。

```bash
cd /root/magi2-studio
./studio doctor
./studio start
./studio key
```

最后一条只在自己的终端查看。把平台的 SSH 主机和端口带入本机终端，保持这个窗口打开。

```bash
ssh -N -L 127.0.0.1:6006:127.0.0.1:6006 -p PORT root@HOST
```

访问 [创作台](http://127.0.0.1:6006)，输入 Studio 访问码。打开右上角的运行环境，查看文件清单并按需下载。首次下载建议用无卡模式，完成后用 GPU 重新开机，再执行 `./studio start`。仅需要管理模型时可指定 `./studio start --portal`。如需使用平台自定义服务，请先按平台指引限制访问来源，然后执行 `./studio start --web`，只映射 6006。

1. 先试「运行两秒色条自检」。它只检查运行链路，片段不代表推理效果。
2. 选择「雪林寻踪」「一盏新茶」或「雨夜纸舟」，自动带入首帧、描述与横竖屏方向。文生视频模式只使用文字。
3. 用「试跑」检查画面和资源，再按需要提高步数。已经完成的试跑可点「同种子做标准版」，只恢复参数，确认后才会运行。
4. 在「任务记录」下载 MP4 或参数。关闭浏览器后任务仍在当前实例上运行。释放实例前请备份数据盘。

| 版本 | 推理路径 | 基础文件 | 含精修 | 建议数据盘总容量 |
|---|---|---:|---:|---:|
| Pro | RTX PRO 6000 96GB，一次一条，文本编码器可选 GPU 分时或 CPU 常驻 | 135.09 GB | 148.57 GB | 170 GB 以上 |
| Lite | 面向 RTX 5090 32GB，逐层装入模型，量化文本编码器 | 94.34 GB | 107.82 GB | 130 GB 以上 |
| Stream · 实验 | ND 分层 + 专用 8-NFE 蒸馏 LoRA，自动分档 | 94.54 GB | 108.02 GB | 130 GB 以上 |
| Compact · 实验 | FITQ 2.0 主模型分层解码，沿用 Lite 的配套文件 | 57.92 GB | 71.40 GB | 基础 80 GB，精修 100 GB |
| INT8 · 实验 | HiddenSwitch 独立引擎，ConvRot 分片、量化文本和 Turbo VAE | 148.76 GB 文生，151.58 GB 图生 | 158.38 GB | 180 GB 以上 |

[Compact 使用方法](docs/fitq.md) 说明小体积版本的磁盘优势和额外解码开销。

[INT8 操作说明](docs/int8.md) 包含单独的安装、原生画布与快捷界面、档位、命令以及显存和主存限制。该版本使用独立的引擎环境。

[Stream 工程说明](docs/stream.md) 给出 8、12、16、24、32、48、60、80GB 选档细节、主存压力与实测边界。8–12GB 为实验配置。

[可选的 INT4 专家存储实验](docs/int4.md) 在 INT8 环境中独立运行，采用有符号 INT4 + G16 缩放，计算前逐头还原到 INT8。原始三片和衍生三片会同时保留。建议 250GB 实验盘，未将存储节省量当作显存节省量。

表中体积按十进制 GB 和锁定清单汇总。Lite 对系统内存、SSD 读速和可用显存敏感，优先考虑高内存主机。不能仅凭「32GB」判断所有 GPU 都可用。核验数据见 [测试记录](docs/verification.md)。

## 初版镜像的新增功能

现有 Pro、Lite 和 Stream 初版可以用 [独立更新目录](docs/update.md) 复用底座。新版创作台下方「带参数到 ComfyUI」会把当前镜头描述、首帧、种子、尺寸和精修分支复制到原生草稿，无需先生成视频。也能下载可编辑的画布 JSON。未在初版上看到这一按钮时，可直接使用顶部的原生入口和 W 菜单。

## 从源码安装与使用

- [SSH 命令清单与预期结果](docs/commands-checklist.md) 包含主机部署、目录规划、安装、校验、启停和备份。
- [CLI 与 API](docs/api-usage.md) 包含 Python、curl、图片输入、批次、中止、结果和工作流复用。
- [界面与队列设计](docs/architecture.md) 说明节点连线、任务状态、鉴权和持久化。
- [Docker 构建与发布](docs/container.md) 说明 GPU 运行环境、挂载、Compose、镜像仓库及 AutoDL 保存流程。
- [排查与费用](docs/faq.md) 说明常见错误和降低空转成本的方法。
- [依赖与授权](docs/credits.md) 列出模型、节点、界面和第三方材料的来源。

## 示例文件

进入 [Pro](examples/pro/)、[Lite](examples/lite/)、[Stream](examples/stream/)、[Compact](examples/fitq/) 或 [INT8](examples/int8/) 目录。同一镜头有三种文件，选择与工具对应的那一种。

| 后缀 | 使用方式 |
|---|---|
| `.studio.json` | 在「高级参数」导入，或作为请求体提交给 Studio |
| `.ui.json` | 导入原生 ComfyUI 编辑器，或在 Studio 启动后的个人工作流目录中选择 |
| `.api.json` | 原生 ComfyUI 的 `POST /api/prompt` 请求体，含一层 `prompt` |

首帧放在 `frontend/public/` 并随构建分发。浏览器内的示例静帧用 OpenAI 图像生成，模型输出以实际任务记录为准。成片、日志、权重、访问码与个人输入存放在镜像外。

**音频解码组件 · Powered by Stability AI**  
Stable Audio Open 1.0 适用 [Stability AI Community License](licenses/Stability-AI-Community-License.txt)。下载与使用前请阅读各模型许可，商业场景另核对主体资格和登记要求。公开发行包不含基础模型。AutoDL Stream 快照单独附带经过校验的 8-NFE LoRA。
