"""Import in the existing Studio backend after the Lite graph has been constructed."""

FILENAME = "magi2_preview_fitq2_ultra.safetensors"
NODE = "PreviewFITQLoader"


def adapt(graph, job):
    """Replace the Preview model only. The optional stock ND refiner stays unchanged."""
    if job.preset not in ("draft", "standard", "refine"):
        raise ValueError("未知的 Preview 档位")
    if graph["5"]["class_type"] != "MAGI2Guider" or "text_encoder" not in graph["2"]["inputs"]:
        raise ValueError("FITQ Preview 只可用于已适配 ND Preview 的基础工作流")
    if job.preset == "refine":
        if (
            graph["15"]["class_type"] != "UNETLoader"
            or graph["15"]["inputs"]["unet_name"] != "magi2_refiner.safetensors"
            or graph["22"]["class_type"] != "MAGI2UnloadModel"
        ):
            raise ValueError("请使用 Lite 的原版 Preview 精修模型和卸载节点")
        # Retain the FITQ mapping. Stock ND can re-open its own refiner file.
        graph["22"]["inputs"]["free_ram"] = False
    graph["1"] = {"class_type": NODE, "inputs": {"weights": FILENAME}}
    return graph
