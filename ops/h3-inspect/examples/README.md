# 两份可编辑画布、API 图与示例输入

面向 ComfyUI 原生 MiniMax H3。两个 PNG 由本项目的本地示例绘图代码生成。将 h3-boat.png 和 h3-lake.png 复制到自己的 ComfyUI/input，不覆盖同名异内容文件。使用自己的素材时在 Load Image 中换图，并重新检查文字与参考对象的对应关系。

| 文件 | 原生设置 |
|---|---|
| MiniMax-H3-I2V.json | 一张纸船图，种子 3021，1:1，0.4 MP，5 秒，Turbo 8 步 |
| MiniMax-H3-R2V.json | 纸船与湖景两图，种子 4032，16:9，0.4 MP，5 秒，Turbo 4 步 |

拖入画布的是上表两张 JSON。h3-i2v.api.json 和 h3-r2v.api.json 是经原生 ComfyUI 0.46.0 前端展开的 API 图，外层为 prompt，分别包含 41、39 个节点。两个版本的 Context Windows 控件定义有差异，建议在目标版本从 UI 重新导出。原图未启用上下文窗口和升频。不要把 UI 格式直接提交到 /prompt。

这些是基于 [Comfy Org MIT 模板](../templates/LICENSE) 修改的示例，已替换输入、文字、种子及 Turbo 开关。与未修改的 templates/ 两图分开存放。无权重和生成影片。示例绘图和本项目原创新增部分随 [MIT](../LICENSE) 提供，另见 [模型条款](../templates/MiniMax-H3-COMMUNITY-LICENSE.txt) 和 [使用说明](../DESK.md)。
