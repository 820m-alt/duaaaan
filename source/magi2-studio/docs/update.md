# 复用已安装的 AutoDL v1 环境

适用于 Pro、32G Lite 和 Stream 8-NFE 的初版 Studio 镜像。新版增加「带参数到 ComfyUI」、可编辑画布 JSON、分实例草稿、独立网页会话和磁盘缺口提示。请先在控制台确认使用的是带 Studio 的初版镜像。

## 只需要模板

原生界面按 W 已经有内置预设。独立工作流包中的 .ui.json 可以直接拖入相同版本的 ComfyUI。用户已有的 .studio.json 可在「高级参数」导入，.api.json 是给程序的原生请求体。

## 想用新版界面

先完成工作区内正在运行的任务并保存作品。将 `magi2-studio-v1-update.tar.gz` 上传到系统盘根目录下的 /root。保持原目录和数据盘不变。

```bash
cd /root
/root/magi2-studio/studio stop
test ! -e /root/magi2-studio-update && tar -xzf magi2-studio-v1-update.tar.gz
cd /root/magi2-studio-update
bash scripts/use_v1.sh doctor
bash scripts/use_v1.sh
```

应显示原镜像版本、缺失文件、工作区地址及访问码。若已有同名更新目录，请先核对旧版本，另选空目录解压。此入口复用原有 Python、ComfyUI、自定义节点、Stream 适配器、数据盘与历史记录。服务端代码和浏览器页面使用独立副本。它不会启动新实例、改写原版代码或自动下载权重。网页端登录需要当前实例的访问码。

在自己的电脑上打开连接助手，勾选「Studio 已启动，只建立 SSH 隧道」。首次连接后刷新页面，导入需要的参数。新版临时交给原生画布的草稿链接有效 30 分钟，最多同时保留 48 份。草稿无需上传外部平台，打开后请另存为自己的工作流。

## 回到原版

```bash
cd /root/magi2-studio-update
bash scripts/use_v1.sh stop
bash /root/magi2-studio/scripts/quickstart.sh
```

原生画布和快捷任务都空闲时才会正常停止。两版复用同一个状态目录和端口，不要同时运行。请在控制台关机以停止算力计费。
