#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright 2027 820m-alt and contributors
"""为一张图建立三个独立的 Qwen Image Edit 2509 原生 ComfyUI 工作流。

Python 3.10+，只生成 JSON。不读取图片、不联网、不下载权重、不提交任务。
--image 是已放入 ComfyUI input 的文件名。--models-file 只需列出有变化的
unet、clip、vae、angles、lightning 文件名，可带各自模型分类内的相对子目录。
build("left45", "scene.png") 返回 (ui, api)。write_workflows 写入新目录。
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import re
import uuid

__all__ = ["ANGLES", "DEFAULT_MODELS", "build", "load_models", "write_workflows"]

ANGLES = {
    "left45": "将镜头向左旋转45度。",
    "right45": "将镜头向右旋转45度。",
    "topdown": "将镜头转为俯视。",
}
_LABELS = {"left45": "向左旋转 45°", "right45": "向右旋转 45°", "topdown": "俯拍"}
DEFAULT_MODELS = {
    "unet": "qwen_image_edit_2509_fp8_e4m3fn.safetensors",
    "clip": "qwen_2.5_vl_7b_fp8_scaled.safetensors",
    "vae": "qwen_image_vae.safetensors",
    "angles": "Qwen-Edit-2509-Multiple-angles.safetensors",
    "lightning": "Qwen-Image-Edit-2509-Lightning-4steps-V1.0-bf16.safetensors",
}
_ORIGIN = (
    "https://github.com/Comfy-Org/workflow_templates/blob/main/templates/"
    "templates-1_click_multiple_scene_angles-v1.0.json"
)
_LICENSE = """MIT License
Copyright (c) 2023-present Comfy Org
Copyright (c) 2027 820m-alt and contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE."""


def _credits():
    return {
        "reference": _ORIGIN,
        "changes": "独立单机位画布，中文指令，固定种子，自定义输入与文件名。",
        "workflow_license": _LICENSE,
        "published_weights_license": "Apache-2.0; weights not included",
        "sources": [
            "https://huggingface.co/Qwen/Qwen-Image-Edit-2509",
            "https://huggingface.co/Comfy-Org/Qwen-Image-Edit",
            "https://huggingface.co/Comfy-Org/Qwen-Image",
            "https://huggingface.co/dx8152/Qwen-Edit-2509-Multiple-angles",
            "https://huggingface.co/lightx2v/Qwen-Image-Lightning/tree/main/Qwen-Image-Edit-2509",
        ],
    }


def _name(value, *, image=False):
    if not isinstance(value, str) or not value or value != value.strip() or len(value) > 512:
        raise ValueError("模型和首图需要有效的相对文件名")
    if re.search(r'[:*?"<>|\[\]\x00-\x1f\x7f-\x9f\ud800-\udfff]', value):
        raise ValueError("不能使用网址、盘符、标注路径或控制字符")
    parts = re.split(r"[/\\]", value)
    if any(not part or part.startswith(".") or part != part.strip() for part in parts):
        raise ValueError("不能使用绝对路径、隐藏文件或空路径片段")
    if image:
        if len(parts) != 1 or not value.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
            raise ValueError("--image 仅接受 input 中的 PNG、JPEG 或 WebP 文件名")
    elif not value.lower().endswith(".safetensors") or "2511" in parts[-1]:
        raise ValueError("请使用与 Qwen Image Edit 2509 兼容的 safetensors 权重")
    # Keep the host's actual model dropdown spelling, including nested directories.
    return value


def _models(overrides):
    if overrides is None:
        overrides = {}
    if not isinstance(overrides, dict) or overrides.keys() - DEFAULT_MODELS.keys():
        raise ValueError("模型映射只接受 unet、clip、vae、angles 和 lightning")
    resolved = {key: _name(value) for key, value in (DEFAULT_MODELS | overrides).items()}
    if resolved["angles"] == resolved["lightning"]:
        raise ValueError("多机位与 4 步加速应分别使用两种 LoRA")
    return resolved


def load_models(path: str | Path) -> dict[str, str]:
    """读取本机文件名映射，未列出的字段沿用默认值。"""
    def unique(items):
        if len(dict(items)) != len(items):
            raise ValueError("模型映射中有重复字段")
        return dict(items)

    with Path(path).open("rb") as stream:
        data = stream.read(65_537)
    if len(data) > 65_536:
        raise ValueError("模型映射最多 64 KiB")
    obj = json.loads(data.decode("utf-8-sig"), object_pairs_hook=unique)
    if not isinstance(obj, dict):
        raise ValueError("模型映射必须是 JSON 对象")
    return _models(obj)


def build(angle: str, image: str, seed: int = 3159, models: dict | None = None,
          mp: float = 1.0) -> tuple[dict, dict]:
    """建立一个机位。返回可拖入的 UI 图和可提交到 /prompt 的请求对象。"""
    if not isinstance(angle, str) or angle not in ANGLES:
        raise ValueError("angle 必须是 left45、right45 或 topdown")
    image = _name(image, image=True)
    if type(seed) is not int or not 0 <= seed <= 2**53 - 1:
        raise ValueError("seed 应为 0 至 9007199254740991 的整数")
    if type(mp) not in (int, float) or not 0.01 <= mp <= 16.0 or not math.isfinite(mp):
        raise ValueError("mp 必须在 0.01 至 16 之间")
    m = _models(models)
    nodes, links, prompt = [], [], {}
    label = _LABELS[angle]

    def add(kind, title, x, y, width, height, *, inputs=(), outputs=(), widgets=None,
            controls=None, color="#244353", bg="#192d39"):
        """Use one edge list for the LiteGraph UI and the ComfyUI execution prompt."""
        ident = len(nodes) + 1
        widgets = widgets or {}
        values = dict(widgets)
        if controls is not None:
            values = controls  # upload and control_after_generate are UI-only controls
        api_values = dict(widgets)
        ports = []
        for dest_slot, (port, dtype, source) in enumerate(inputs):
            slot = {"name": port, "type": dtype, "link": None}
            if kind == "TextEncodeQwenImageEditPlus" and port != "clip":
                slot["shape"] = 7
            if source is not None:
                origin = nodes[source - 1]["outputs"][0]
                if origin["type"] != dtype:
                    raise ValueError(f"节点 {ident} 的 {port} 连线类型错误")
                lid = len(links) + 1
                origin["links"].append(lid)
                links.append([lid, source, 0, ident, dest_slot, dtype])
                slot["link"] = lid
                api_values[port] = [str(source), 0]
            ports.append(slot)
        output_ports = [
            {"name": name, "type": dtype, "links": [], "slot_index": i}
            for i, (name, dtype) in enumerate(outputs)
        ]
        nodes.append({
            "id": ident, "type": kind, "title": title, "pos": [x, y],
            "size": [width, height], "flags": {}, "order": ident - 1, "mode": 0,
            "inputs": ports, "outputs": output_ports,
            "properties": {"Node name for S&R": kind, "cnr_id": "comfy-core"},
            "widgets_values": list(values.values()), "widgets_values_named": dict(values),
            "color": color, "bgcolor": bg,
        })
        prompt[str(ident)] = {"class_type": kind, "inputs": api_values, "_meta": {"title": title}}
        return ident

    image_out = (("IMAGE", "IMAGE"),)
    model_out = (("MODEL", "MODEL"),)
    latent_out = (("LATENT", "LATENT"),)
    accent = {"color": "#514028", "bg": "#332b20"}
    view = {"color": "#345240", "bg": "#22372e"}

    base = add("UNETLoader", "01 · Qwen 图像编辑 2509", 20, 60, 365, 105,
               outputs=model_out, widgets={"unet_name": m["unet"], "weight_dtype": "default"})
    fast = add("LoraLoaderModelOnly", "02 · Lightning 4 步", 435, 60, 355, 100,
               inputs=(("model", "MODEL", base),), outputs=model_out,
               widgets={"lora_name": m["lightning"], "strength_model": 1.0})
    camera = add("LoraLoaderModelOnly", "03 · 多机位适配器", 840, 60, 340, 100,
                 inputs=(("model", "MODEL", fast),), outputs=model_out,
                 widgets={"lora_name": m["angles"], "strength_model": 1.0})
    flow = add("ModelSamplingAuraFlow", "04 · 时间偏移", 1230, 60, 225, 82,
               inputs=(("model", "MODEL", camera),), outputs=model_out, widgets={"shift": 3.0})
    normalized = add("CFGNorm", "05 · 引导归一化", 1505, 60, 245, 102,
                     inputs=(("model", "MODEL", flow),), outputs=(("patched_model", "MODEL"),),
                     widgets={"strength": 1.0, "pre_cfg": False})
    source = add("LoadImage", "原始图片 · 三个机位使用同一张图", 20, 300, 365, 410,
                 outputs=image_out + (("MASK", "MASK"),), widgets={"image": image},
                 controls={"image": image, "upload": "image"}, **accent)
    resized = add("ImageScaleToTotalPixels", "等比例调整 · 百万像素", 435, 545, 355, 136,
                  inputs=(("image", "IMAGE", source),), outputs=image_out,
                  widgets={"upscale_method": "nearest-exact", "megapixels": float(mp),
                           "resolution_steps": 1}, **accent)
    clip = add("CLIPLoader", "Qwen 2.5 VL · 7B", 835, 270, 365, 138, outputs=(("CLIP", "CLIP"),),
               widgets={"clip_name": m["clip"], "type": "qwen_image", "device": "default"})
    vae = add("VAELoader", "Qwen Image · VAE", 835, 486, 365, 84,
              outputs=(("VAE", "VAE"),), widgets={"vae_name": m["vae"]})
    cond_inputs = (
        ("clip", "CLIP", clip), ("vae", "VAE", vae), ("image1", "IMAGE", resized),
        ("image2", "IMAGE", None), ("image3", "IMAGE", None),
    )
    positive = add("TextEncodeQwenImageEditPlus", "机位指令 · " + label, 1310, 268, 440, 224,
                   inputs=cond_inputs, outputs=(("CONDITIONING", "CONDITIONING"),),
                   widgets={"prompt": ANGLES[angle]}, **accent)
    negative = add("TextEncodeQwenImageEditPlus", "负向条件 · 保留参考图", 1310, 580, 440, 210,
                   inputs=cond_inputs, outputs=(("CONDITIONING", "CONDITIONING"),),
                   widgets={"prompt": ""})
    latent = add("VAEEncode", "原图编码", 1310, 880, 275, 75,
                 inputs=(("pixels", "IMAGE", resized), ("vae", "VAE", vae)), outputs=latent_out)
    sampler = dict(seed=seed, steps=4, cfg=1.0, sampler_name="euler", scheduler="simple", denoise=1.0)
    sample = add("KSampler", "采样 · 固定种子", 1865, 255, 313, 274,
                 inputs=(("model", "MODEL", normalized), ("positive", "CONDITIONING", positive),
                         ("negative", "CONDITIONING", negative), ("latent_image", "LATENT", latent)),
                 outputs=latent_out, widgets=sampler,
                 controls={"seed": seed, "control_after_generate": "fixed", **sampler}, **view)
    decoded = add("VAEDecode", "画面解码", 1865, 716, 313, 74, outputs=image_out,
                  inputs=(("samples", "LATENT", sample), ("vae", "VAE", vae)), **view)
    save = add("SaveImage", "保存首帧候选 · " + label, 2280, 260, 436, 535,
               inputs=(("images", "IMAGE", decoded),), outputs=(("images", "IMAGE"),),
               widgets={"filename_prefix": "MagiView_" + angle}, **view)
    prompt[str(save)]["_meta"]["credits"] = _credits()
    ui = {
        "id": str(uuid.uuid5(uuid.NAMESPACE_URL, _ORIGIN + "#" + angle)),
        "revision": 0, "last_node_id": len(nodes), "last_link_id": len(links),
        "nodes": nodes, "links": links, "groups": [], "config": {}, "version": 0.4,
        "extra": {"ds": {"scale": 0.44, "offset": [55, 65]}, "credits": _credits()},
    }
    return ui, {"prompt": prompt}


def write_workflows(image: str, out: str | Path, seed: int = 3159,
                    models: dict | None = None, mp: float = 1.0) -> list[Path]:
    """写入新目录并返回六个文件的路径。不会覆盖已有目录或文件。"""
    folder = Path(out)
    exports = {}
    for angle in ANGLES:
        ui, api = build(angle, image, seed=seed, models=models, mp=mp)
        for fmt, data in (("ui", ui), ("api", api)):
            exports[folder / f"{angle}.{fmt}.json"] = json.dumps(
                data, indent=2, ensure_ascii=False, allow_nan=False
            ) + "\n"
    folder.mkdir(parents=True, exist_ok=False)
    for path, text in exports.items():
        with path.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
    return list(exports)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True, help="ComfyUI input 中的原图文件名")
    parser.add_argument("--out", type=Path, required=True, help="尚不存在的输出目录")
    parser.add_argument("--seed", type=int, default=3159, help="三个机位使用同一固定种子")
    parser.add_argument("--mp", type=float, default=1.0, help="输出目标百万像素，默认 1.0")
    parser.add_argument("--models-file", type=Path, help="可选的本机权重名称 JSON")
    args = parser.parse_args(argv)
    try:
        models = load_models(args.models_file) if args.models_file is not None else None
        paths = write_workflows(args.image, args.out, args.seed, models, args.mp)
    except FileExistsError:
        parser.error("输出目录或文件已存在，请指定新的 --out 目录")
    except (ValueError, OSError, RecursionError) as exc:
        parser.error(str(exc))
    for path in paths:
        print(path)


if __name__ == "__main__":
    main()
