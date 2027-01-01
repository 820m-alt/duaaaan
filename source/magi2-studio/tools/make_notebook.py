"""Build a launch notebook with no outputs or embedded access code."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
cells = []


def add(kind, text):
    cell = {
        "cell_type": kind,
        "id": "studio-" + str(len(cells)),
        "metadata": {},
        "source": text.strip().splitlines(True),
    }
    if kind == "code":
        cell.update(execution_count=None, outputs=[])
    cells.append(cell)


add(
    "markdown",
    """
# MAGI-2 Preview Studio
### 从这里开始

用于单人工作区。首帧、历史和成片保存在实例的数据盘。释放实例前先备份。下方每个代码格可用 Shift + Enter 独立运行。默认不自动下载模型、开卡或提交推理。

**可选的本机连接助手**　把本实例中 `magi2-studio/docs/connect.html` 下载到自己的电脑后打开，粘贴 SSH 登录指令。只在自己的终端输入密码。手工操作可直接按以下步骤。

**请选择适合自己的路线**

1. 第一次使用时先运行第一格查看缺失文件。建议在无卡模式下载权重。
2. 已经准备好模型时运行第二格打开工作区。无卡模式会进入管理页，正常生成需重新开机为 GPU 模式。
3. 阅读完组件许可后可在工作区选择「运行环境 → 下载或续传」，也可以用下方终端命令。准备完成后再做第三格自检。

[Preview 模型卡](https://huggingface.co/sand-ai/MAGI-2-preview) · [音频组件许可](https://stability.ai/community-license-agreement) · Powered by Stability AI
""",
)
add(
    "code",
    """
import subprocess
subprocess.run(["/root/magi2-studio/studio", "doctor"], check=True)
""",
)
add(
    "markdown",
    """
### 打开工作区

默认只监听回环地址，适合 SSH 隧道。若已在 AutoDL 平台设置可信来源并希望使用「自定义服务」，将下一格的 WEB 改为 True，再运行。已经启动时若要切换模式，先在终端执行 `/root/magi2-studio/studio stop`。

请在 JupyterLab **终端** 输入 `/root/magi2-studio/studio key` 查看个人访问码。不要把访问码输出保存进共享笔记本。
""",
)
add(
    "code",
    """
import subprocess
WEB = False
command = ["/root/magi2-studio/studio", "start"]
subprocess.run(command + (["--web"] if WEB else []), check=True)
""",
)
add(
    "markdown",
    """
在自己的电脑打开第二个终端，将主机和端口改为控制台显示的实际值。

```bash
ssh -N -L 127.0.0.1:6006:127.0.0.1:6006 -p PORT root@HOST
```

然后访问 [工作区](http://127.0.0.1:6006)。登录后，顶部 ComfyUI 可以直接打开原生工作流。关闭模板弹窗，按 W 展开 MAGI-2 Studio，选 00 号免权重检查，点击运行。使用 WEB 模式时从平台的 6006 自定义服务进入。需要单独在终端下载模型时执行下列命令，加入 `--refiner` 可下载精修权重。

```bash
cd /root/magi2-studio
./studio weights --source cn
```

### 无权重自检

引擎载入后可运行本格。它会提交两秒色条，确认队列、MAGI 潜变量、音频轨与视频封装。不会加载生成模型，仍会按当前实例计费。管理页模式不运行 ComfyUI。
""",
)
add(
    "code",
    """
import json, subprocess
cli = "/root/magi2-studio/studio"
state = json.loads(subprocess.check_output([cli, "status"], text=True))
if state["registered"] and not state["active"]:
    subprocess.run([cli, "probe", "--wait"], check=True)
else:
    print("等待引擎启动和队列空闲。若为无卡模式，可直接管理模型文件。")
""",
)
add(
    "markdown",
    """
### 生成与保存

在浏览器点击「镜头灵感」任选一张首帧。检查提示词及档位，确认后点击「生成视频」。试跑只用于检查流程，标准档更适合正式出片。网页中「任务记录」可以下载、复用参数和对比种子。结果位于 `/root/autodl-tmp/magi2/output/Studio`。

完成后先下载成片和参数，再到 AutoDL 控制台关机。仅关闭浏览器或停止 Studio 不会停止实例计费。

[命令清单](magi2-studio/docs/commands-checklist.md) · [API 用法](magi2-studio/docs/api-usage.md) · [排查](magi2-studio/docs/faq.md)
""",
)
book = {
    "cells": cells,
    "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}},
    "nbformat": 4,
    "nbformat_minor": 5,
}
(ROOT / "00-开始使用-MAGI-2.ipynb").write_text(json.dumps(book, ensure_ascii=False, indent=1) + "\n")
