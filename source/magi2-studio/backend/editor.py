"""Turn an already validated Studio job into editable ComfyUI canvas data.

Only the packaged, edition-specific recipes are used as templates. No workflow
code, remote paths or user-provided JSON graphs are executed by this module.
"""

from __future__ import annotations

import json
import time
import uuid
from collections import OrderedDict
from graphlib import TopologicalSorter
from pathlib import Path

from .graph import Job

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def _template(edition, name):
    return json.loads((EXAMPLES / edition / f"{name}.ui.json").read_text())


def editable(job: Job, prompt: dict, edition: str) -> dict:
    """Include widgets, typed sockets and links even for portrait image + refiner jobs."""
    if edition == "int8":
        from tools.build_int8_examples import to_ui
        from tools.int4_mode import NODE, ORIGINAL, switch_canvas

        paged = prompt["1"]["class_type"] == NODE
        layout = prompt
        if paged:
            layout = {
                **prompt,
                "1": {
                    "class_type": "UNETLoader",
                    "inputs": {"unet_name": ORIGINAL, "weight_dtype": "default"},
                },
            }

        data = to_ui(layout, job.name or ("MAGI-2 · INT4" if paged else "MAGI-2 · INT8"))
        if paged:
            switch_canvas(data)
        data["id"] = str(uuid.uuid4())
        return data
    refiner = job.preset == "refine"
    graph = _template(
        edition, "04-refine" if refiner else ("02-image-draft" if job.image else "01-text-draft")
    )
    nodes = {str(n["id"]): n for n in graph["nodes"] if str(n["id"]) in prompt}
    if job.image and "21" not in nodes:
        nodes["21"] = next(n for n in _template(edition, "02-image-draft")["nodes"] if n["id"] == 21)
    if set(nodes) != set(prompt):
        raise ValueError("画布模板与所选工作流不对应")
    for key, node in nodes.items():
        spec = prompt[key]
        if node["type"] != spec["class_type"]:
            raise ValueError("原生节点版本不符")
        v = spec["inputs"]
        if key in ("2", "3"):
            node["widgets_values"] = [
                v["text"],
                v["kind"],
                v.get("text_encoder", v.get("ckpt_root", "")),
                *job.base_size(),
                v.get("text_encoder_device", "cpu"),
            ]
            if edition != "pro":
                node["widgets_values"].append(False)
            if key == "3" and job.negative:
                node["title"] = "反向描述"
        elif key == "4":
            node["widgets_values"] = [*job.base_size(), 1] + ([] if edition == "pro" else [job.seconds])
        elif key=="5" and node["type"]=="StudioPreviewRoute24":
            node["widgets_values"]=[v["mode"],v["original_video_cfg"],v["original_audio_cfg"]]
        elif key == "5" and node["type"] == "MAGI2Guider":
            node["widgets_values"] = [v["video_cfg"], v["audio_cfg"], v["cfg_rescale"]]
            if "verbose" in v:
                node["widgets_values"].append(v["verbose"])
        elif key in ("6", "18"):
            node["widgets_values"] = [v["steps"], v["shift"]]
        elif key == "8":
            node["widgets_values"] = [v["noise_seed"], "fixed"]
        elif key == "13":
            node["widgets_values"][0] = 25.0 if refiner else 12.5
        elif key == "14":
            node["widgets_values"] = [v["filename_prefix"], "mp4", "auto"]
        elif key == "16":
            node["widgets_values"] = [*job.size(), job.seed, "fixed", v["noise_level"]]
        elif key == "21":
            node["widgets_values"] = [job.image]
        elif key == "22":
            node["widgets_values"] = [v.get("free_ram", True), v.get("verbose", False)]
        for slot in node.get("outputs", []):
            slot["links"] = None
        for slot in node.get("inputs", []):
            slot["link"] = None
    links = []
    sorter = TopologicalSorter()
    for key, node in nodes.items():
        values = prompt[key]["inputs"]
        expected = {k for k, v in values.items() if isinstance(v, list)}
        sorter.add(key)
        for number, slot in enumerate(node.get("inputs", [])):
            if slot["name"] not in expected:
                continue
            expected.remove(slot["name"])
            origin, index = values[slot["name"]]
            output = nodes[origin]["outputs"][index]
            if output["type"] != slot["type"] and "*" not in (output["type"], slot["type"]):
                raise ValueError(f"不兼容的连接 {origin} → {key}")
            link_id = len(links) + 1
            output["links"] = (output.get("links") or []) + [link_id]
            slot["link"] = link_id
            dtype = slot["type"] if output["type"] == "*" else output["type"]
            links.append([link_id, int(origin), index, int(key), number, dtype])
            sorter.add(key, origin)
        if expected:
            raise ValueError(f"节点 {key} 缺少连接 {sorted(expected)}")
    for index, key in enumerate(sorter.static_order()):
        nodes[key]["order"] = index
    graph.update(
        id=str(uuid.uuid4()),
        last_node_id=max(map(int, nodes)),
        last_link_id=len(links),
        links=links,
        nodes=list(nodes.values()),
    )
    graph.setdefault("extra", {}).setdefault("studio", {}).update(
        edition=edition, name=job.name or "Studio 创作草稿"
    )
    return graph


class Drafts:
    """Small, private in-memory store for the native editor's template URL loader."""

    def __init__(self, lifetime=1800, capacity=48):
        self.entries = OrderedDict()
        self.lifetime = lifetime
        self.capacity = capacity

    def _expire(self):
        now = time.monotonic()
        while self.entries and next(iter(self.entries.values()))[0] <= now:
            self.entries.popitem(last=False)

    def put(self, value):
        self._expire()
        while len(self.entries) >= self.capacity:
            self.entries.popitem(last=False)
        key = "Studio-" + uuid.uuid4().hex
        self.entries[key] = (time.monotonic() + self.lifetime, value)
        return key

    def get(self, key):
        self._expire()
        record = self.entries.get(key)
        return record[1] if record else None
