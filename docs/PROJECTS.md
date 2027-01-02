# 选工作流和项目

主线是 [MAGI-2 Preview 单卡渲染](../README.md)。按你手上的素材与需求选择入口。

| 需求 | 文件 |
|---|---|
| 先看三个真实镜头，下载首帧和画布 | [3090 对照](../evidence/rtx3090-angles/) · [换角度和运镜](../ops/multi-angle/) · [原生画布启动](../ops/magi-comfy/) |
| 已有 ComfyUI，想接入同一组模型 | [模型文件及节点图](COMFY.md) |
| 想用 8B 起草分镜，或理解 27B 层输出 | [文本编码器与剪枝](TEXT_ENCODER.md) |
| 首帧、文生、竖屏、精修或简化创作 | [Studio 源码](../source/magi2-studio/) · [所有 Stream 示例](../source/magi2-studio/examples/stream/) |
| 剪辑与多张卡分摊镜头 | [分卡工具](../ops/shot-lanes/) · [接镜和剪辑](../ops/shot-lanes/EDIT.md) |
| 正式 482B、Preview INT8、G16 或 FITQ | [研究目录](../research/) · [精度和限制](TEXT_ENCODER.md) |
| MiniMax H3 原生创作台 | [独立 H3 工具](../ops/h3-inspect/) · [H3 配置对照](H3-to-MAGI2-Stream.md) |
| 云端环境与迁移 | [远程部署](operations/CLOUD.md) · [交接记录](HANDOFF.md) |
| 代码、素材和模型的版权 | [来源和许可](../NOTICE.md) |
