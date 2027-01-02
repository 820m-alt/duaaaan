# 在自己的机器上单独打开 H3

本工具仅提供启动脚本和公开工作流。你需要已安装兼容版本的 ComfyUI、Python 环境与自己获准使用的 H3 模型。按 [单卡部署](HARDWARE.md) 先查版本、许可、硬盘和主存。云机推荐用 SSH。以下命令在解压后的 h3-inspect 目录，用运行 ComfyUI 的同一个 Python 环境执行。

## 初始化单独的工作区

```bash
C=/root/ComfyUI
M=/root/autodl-tmp/h3-models
W=/root/autodl-tmp/h3-private
python3 -B launch_h3.py --comfy "$C" --models "$M" --workspace "$W" --setup
```

按自己的机器改这三个路径。C 是有 main.py 的程序目录，M 是实际已有的模型目录，例如 "$C/models"。W 必须是新的独立路径，不能嵌在 C、M 或工具目录里，也不能包含这些目录。初始化只创建新的输入、输出、临时文件、历史和自有插件目录，不改原程序、不复制模型。不要把装了个人素材、访问码或任务历史的目录公开。ComfyUI 宿主和软件环境仍会复用，请只用信任的安装和模型。

## 首先检查模型

```bash
python3 -B check.py --models "$M" --template i2v
python3 -B validate_export.py --comfy "$C" --models "$M" --template i2v --model-list installed
```

第一句只核对默认位置与文件大小。完整内容校验请加 --verify，先确认没有其他写入任务或刚完成的相同校验。第二句在 CPU 用原生校验器检查两个示例中指定的一张，不读模型张量。检查 R2V 时将两处 i2v 换为 r2v。若权重实际名称或层级不同，按 [别名适配](DESK.md) 用 bind_models.py 在新目录生成已验证副本、指定 --graphs 复验，并根据同页说明在启动前设置 H3_DESK_BINDINGS。只传安装清单检查不能确认真实推理。

## 启动与访问

复现 [3090、4090 实卡首帧](evidence/README.md)时，请在下方启动命令末尾加 `--mode pytorch`。两台均用 90 GiB 主存额度、ComfyUI 0.46.0，默认预留 2 GB。

```bash
python3 -B launch_h3.py --comfy "$C" --models "$M" --workspace "$W" --run
```

上面一行会占用当前终端，停止时先确认队列为空再按 Ctrl+C。默认在远端 127.0.0.1:18762 监听。用本地电脑的第二个终端建立隧道，替换实际 PORT、HOST 和用户名。不要把 SSH 命令或访问凭据粘进公开问题。

```bash
ssh -N -o ExitOnForwardFailure=yes -p PORT -L 127.0.0.1:18188:127.0.0.1:18762 root@HOST
```

打开本机 http://127.0.0.1:18188/ 。关掉原生模板弹窗，点右下角 H3 创作台。选首帧或双图，点填入示例，确认图片名。初次初始化已加入两张示例图。选择原生画布后检查加载器、节点和输入。只有点击运行才提交视频生成。要使用本机 Qwen 润色，先读 [文字助手配置](DESK.md)。

| 启动模式 | 用法 |
|---|---|
| --mode default | 让 ComfyUI 选注意力和卸载。已实测的 5090 和 5090 D 采用同类原生参数 |
| --mode pytorch | 用 PyTorch 注意力作单项对照，图里别再叠加其他后端 |
| --mode lowvram | 关闭动态显存及异步卸载，尝试传统 lowvram 与 PyTorch 注意力。可能变慢，不能保证一定省显存 |
| --mode cpu-check | 只在无卡时检查网页、模板和节点注册，不能作为显卡出片证据 |

默认 --reserve 2 是给 ComfyUI 的显存预留请求，并非硬上限。以上各模式都打开 --offline 和 --cache-none。不要把这套独立环境用作公网多租户生成服务。

## 可复核的测速

命令在云机另一个 SSH 终端中运行。先进入本包目录并重新定义 W。确保原生队列和其他服务空闲。先省略 --run，只核对例图参数。以下第二行会实际占用一张 GPU，在按量实例上会产生费用。

```bash
python3 -B benchmark_h3.py --template i2v
python3 -B benchmark_h3.py --template i2v --port 18762 --output "$W/output" --record "$W/run-001" --run
```

- 按需指定 --bindings 指向自己生成的 bindings.json。这个 CLI 只读随包的两个 API 样例，不会读网页里未保存的草稿。要测另一张图用 --template r2v 和新的记录目录。可分别用 --megapixels 0.2 和 --encoder-cpu 测试降低尺寸、只卸载文字编码器。仍然使用原配的 H3 专用 CLIP 权重。
- 先核实是自己的独立引擎、单卡且有 nvidia-smi。命令要求 --cache-none。出现无法判定缓存、非空节点缓存或原生校验失败时不报告完整测速。若连接中断、监测超时，原任务可能仍在运行，先查队列与历史，不要重复提交。
- 命令记录本机任务号、设备采样和报告。只对照 report.json，发布前再检查隐私。输出需要 PyAV、NumPy 解析 H.264 和 AAC。统计量不能代替人工看画面和听声音。系统缓存、设备后台占用和首次加载都会影响单次结果。
- 运行结束核对实际文件、队列与账单。关闭隧道或命令行不会停止云机计费。按量使用结束后及时关机，并检查单独计费的硬盘。
