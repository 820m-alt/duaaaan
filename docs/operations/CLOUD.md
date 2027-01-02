# 远程部署备忘

本地安装不依赖租机平台。以下仅用于复用已有 AutoDL 环境和核对远端启动方式。

- [MAGI-2 Preview Stream 镜像记录](https://www.autodl.art/i/feifeibear/MAGI-2-Preview-Distill/MAGI-2-Preview-Stream-8NFE)使用 Studio 快捷界面和原生 ComfyUI，默认入口为 6006。先查 [已有工作区、预检及恢复方法](../LOW_VRAM.md)。
- [H3 创作台镜像记录](https://www.autodl.art/i/820m-alt/duaaaan/H3-ComfyUI-Desk-INT8)为独立工具，使用自己的模型和 18762 端口。v2 内置 H3 Desk 1.3，使用 `/root/h3 start24`。参阅 [空盘还原与实测记录](h3-v2/) 和 [H3 操作说明](../../ops/h3-inspect/GPU.md)。
- 镜像介绍页可读不代表已有可租版本。实际开放以访客可选版本及平台审核为准。原始测量记录来自个人独立环境，不代替公开镜像交付验收。

按 GPU 实测时先查设备、驱动、主存和可用盘，检查已有模型与两个队列。只通过受信任的方式连接，不要公开原生端口或在工单中上传临时地址或密钥。使用按量服务时另看磁盘持有费用，运行结束请确认任务已完成并关机。详见[平台计费规则](https://www.autodl.com/docs/price/)。
