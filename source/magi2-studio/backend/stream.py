"""8-NFE adaptation. The refiner, when requested, retains its own five-step schedule."""


def adapt(graph, job):
    if job.steps != 8:
        raise ValueError("Stream 蒸馏基础阶段固定为 8 次模型前向，不能手动更改步数")
    graph["5"] = {"class_type": "StudioPreviewEight", "inputs": {"model": ["1", 0], "positive": ["2", 0]}}
    graph["9"]["inputs"].update(guider=["5", 0], sampler=["5", 1], sigmas=["5", 2])
    del graph["6"]
    if job.preset != "refine":
        del graph["3"], graph["7"]
