# 工作流所在位置

运行时图由 `backend/graph.py` 生成，Lite 修正由 `backend/lite.py` 应用。版本化静态示例见 `examples/pro` 和 `examples/lite`。Studio 服务不直接接受任意节点图。开发者可用 `./studio validate` 调用 ComfyUI 自带的校验器，不执行模型推理。
