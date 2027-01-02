# 将六组预设加入原生 ComfyUI

只适用于此版压缩包里的 `demo/` 和 `follow/`。解压后，在含 `install.py`、`demo/` 和 `follow/` 的目录运行。需要 Linux 和 Python 3.10 以上，无须额外 Python 包。

先确认已存在的 **MAGI_HOME 工作区**，不要填 Studio 源码目录。下例是普通安装的常用路径。若使用私人 Ampere 入口，通常应改为 `/root/autodl-tmp/ampere-private/home`。先核对预览，再执行第二条安装命令。

```bash
H=/root/autodl-tmp/magi2
python3 -B install.py --home "$H" --pack "$PWD" --dry-run
python3 -B install.py --home "$H" --pack "$PWD"
```

安装器只核对并补齐四张 PNG 到 `$H/input` 和六张画布到 `$H/comfy/default/workflows/Stream Presets`。文件内容使用固定 SHA-256 校验。同名相同会跳过，重复安装不会覆盖。发现同名冲突、软链接或来源版本不符会停止，先核对工作区和预设包，保留已有文件。定制生成的其他预设请手动导入。

刷新原生 ComfyUI，在工作流列表中打开 **Stream Presets**。本工具不会启动服务、安装模型、访问网络或提交渲染。运行画布时仍需已有的 MAGI-2 Preview Stream 环境和权重。
