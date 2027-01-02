# SPDX-License-Identifier: MIT
# Copyright 2027 820m-alt and h3-inspect contributors
"""Build editable UI graphs from the two pinned Comfy-Org MiniMax H3 templates.

The original templates retain their MIT license (templates/LICENSE). This module
does not read images, run a graph, submit a task, fetch files or modify the source.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
DIGESTS = {
    "i2v": "ce707d12a4a84f32591e6ce841af06b4356005569cb0eae1aaab0bdc6181a8b6",
    "r2v": "20d2d5877aecde6a98a2055fb0b8cd2b69e27d529908cba2e80a4af4e3e2beb6",
}
ASPECTS = {
    "1:1": "1:1 (Square)", "16:9": "16:9 (Widescreen)", "9:16": "9:16 (Portrait Widescreen)",
    "4:3": "4:3 (Standard)", "3:4": "3:4 (Portrait Standard)", "3:2": "3:2 (Photo)",
    "2:3": "2:3 (Portrait Photo)", "21:9": "21:9 (Ultrawide)",
}
MAX_SEED = 2**53 - 1
OPTIONS = frozenset(("prompt", "image", "image2", "duration", "seed", "turbo", "context_windows",
                     "context_length", "context_overlap", "aspect", "megapixels"))
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".avif", ".gif"}


def _check(ok, message):
    if not ok:
        raise ValueError(message)


def _validate(template, options):
    _check(isinstance(template, str) and template in DIGESTS, "模板仅支持 i2v 或 r2v")
    _check(isinstance(options, dict) and options.keys() <= OPTIONS, "含有不支持的选项")
    _check(template == "r2v" or "image2" not in options, "image2 仅用于 R2V 的第二张参考图")
    for key, value in options.items():
        if key == "prompt":
            _check(isinstance(value, str) and value.strip()
                   and not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff]", value), "请输入有效提示词")
        elif key in ("image", "image2"):
            _check(isinstance(value, str) and value == value.strip()
                   and not re.search(r'[\\/:*?"<>|\[\]\x00-\x1f\x7f\ud800-\udfff]', value)
                   and not value.startswith(".") and Path(value).suffix.lower() in IMAGE_SUFFIXES,
                   "请输入已在 ComfyUI input 中的图片文件名，不要使用路径或网址")
        elif key in ("duration", "megapixels"):
            lo, hi = (4, 15) if key == "duration" else (0.1, 1.0)
            _check(type(value) in (int, float) and lo <= value <= hi and math.isfinite(value),
                   f"{key} 必须为 {lo} 至 {hi} 的数字")
        elif key == "aspect":
            _check(isinstance(value, str) and value in ASPECTS, "请选择支持的画幅比例")
        elif key == "seed":
            _check(type(value) is int and 0 <= value <= MAX_SEED, f"种子必须为 0 至 {MAX_SEED} 的整数")
        elif key in ("turbo", "context_windows"):
            _check(type(value) is bool, f"{key} 仅接受布尔值")
        else:
            _check(type(value) is int and (22 if key == "context_length" else 5) <= value <= 16384
                   and value % 17 == 5, f"{key} 必须为 17 的倍数加 5")
    _check(options.get("context_overlap", 39) < options.get("context_length", 124), "重叠帧数必须小于窗口长度")


def _set(nodes, ident, expected_type, field, value):
    node = nodes[ident]
    _check(node["type"] == expected_type, f"节点 {ident} 类型不匹配")
    _check(not any(slot["name"] == field and slot.get("link") is not None for slot in node.get("inputs", [])),
           f"节点 {ident} 的 {field} 由上游连线控制")
    named = node["widgets_values_named"]
    ordered = node["widgets_values"]
    _check(field in named and list(named.values()) == ordered, f"节点 {ident} 控件映射不匹配")
    ordered[list(named).index(field)] = value
    named[field] = value


def build(template: str, options: dict, root=None) -> dict:
    """Return a fresh ComfyUI UI-format dict. Omit a field to preserve its original value.

    Supported keys: prompt, image, image2 (R2V only), duration (seconds), seed,
    turbo, context_windows, context_length, context_overlap, aspect and megapixels.
    root may point at the package or directly at the templates directory.
    """
    _validate(template, options)
    base = HERE if root is None else Path(root)
    folder = base / "templates" if (base / "templates").is_dir() else base
    path = folder / f"video_minimax_h3_{template}.json"
    source = path.read_bytes()
    _check(hashlib.sha256(source).hexdigest() == DIGESTS[template], "模板版本或内容已改变，请使用随附的原版 JSON")
    graph = json.loads(source)
    nodes = {n["id"]: n for n in graph["nodes"]}

    # Both actual width and height come from 115, not the stale controls on 105/136.
    if "aspect" in options:
        _set(nodes, 115, "ResolutionSelector", "aspect_ratio", ASPECTS[options["aspect"]])
    if "megapixels" in options:
        _set(nodes, 115, "ResolutionSelector", "megapixels", options["megapixels"])
    if template == "i2v":
        # These files use promoted subgraph inputs, not legacy proxyWidgets.
        top = nodes[105]
        sub = graph["definitions"]["subgraphs"][0]
        _check(top["type"] == sub["id"] and not top["properties"].get("proxyWidgets"),
               "I2V 子图控件形式不匹配")
        _check([port["name"] for port in sub["inputs"] if port["type"] != "IMAGE"]
               == list(top["widgets_values_named"]), "I2V 子图端口顺序不匹配")
        if "image" in options:
            _set(nodes, 114, "LoadImage", "image", options["image"])
        controls = {"prompt": "prompt", "duration": "value_1", "seed": "noise_seed",
                    "turbo": "value", "context_windows": "value_3",
                    "context_length": "context_length", "context_overlap": "context_overlap"}
        for option, field in controls.items():
            if option in options:
                _set(nodes, 105, sub["id"], field, options[option])
        if "seed" in options:
            inner = {n["id"]: n for n in sub["nodes"]}
            _set(inner, 15, "RandomNoise", "control_after_generate", "fixed")
    else:
        controls = {
            "image": (137, "LoadImage", "image"), "image2": (139, "LoadImage", "image"),
            "prompt": (138, "PrimitiveStringMultiline", "value"),
            "duration": (132, "PrimitiveFloat", "value"), "seed": (129, "RandomNoise", "noise_seed"),
            "turbo": (146, "PrimitiveBoolean", "value"),
            "context_windows": (150, "PrimitiveBoolean", "value"),
            "context_length": (151, "MiniMaxH3ContextWindows", "context_length"),
            "context_overlap": (151, "MiniMaxH3ContextWindows", "context_overlap"),
        }
        for option, (node, kind, field) in controls.items():
            if option in options:
                _set(nodes, node, kind, field, options[option])
        if "seed" in options:
            _set(nodes, 129, "RandomNoise", "control_after_generate", "fixed")
    return graph
