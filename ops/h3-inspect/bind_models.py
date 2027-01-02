#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright 2027 820m-alt and h3-inspect contributors
"""Match pinned model hashes in a different ComfyUI layout and rebind new copies."""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path, PurePosixPath
import re
import stat

if __package__:
    from . import check
else:
    import check

LOADERS = {
    "UNETLoader": {"unet_name": "diffusion_models"},
    "CLIPLoader": {"clip_name": "text_encoders"},
    "VAELoader": {"vae_name": "vae"},
    "LoraLoaderModelOnly": {"lora_name": "loras"},
    "LatentUpscaleModelLoader": {"model_name": "latent_upscale_models"},
}
SUBFIELDS = {k: v for mapping in LOADERS.values() for k, v in mapping.items()}
SUBFIELDS["vae_name_1"] = "vae"
HERE = Path(__file__).resolve().parent


def parts(path):
    if (not isinstance(path, str) or not path or path.startswith("/") or "\\" in path
            or re.search(r"[:\x00-\x1f]", path) or any(t in ("", ".", "..") for t in path.split("/"))):
        raise ValueError("模型清单须使用安全的相对路径")
    group, sep, file = path.partition("/")
    if not sep or group not in set(SUBFIELDS.values()):
        raise ValueError("不支持的模型类别")
    return group, file


def resolve(root, entries):
    """Prefer exact location, then equal basename, then sorted aliases. Hash before binding."""
    root = Path(root)
    if not root.is_dir() or not entries:
        raise ValueError("请提供现有的 models 目录和非空清单")
    inventory = {}
    result = {}
    for key, (size, digest) in entries.items():
        group, name = parts(key)
        if group not in inventory:
            files = {}
            for candidate in (root/group).rglob("*"):
                try:
                    info = candidate.stat()
                except (OSError, RuntimeError):
                    continue
                if stat.S_ISREG(info.st_mode):
                    files.setdefault(info.st_size, []).append(candidate.relative_to(root).as_posix())
            inventory[group] = files
        paths = sorted(inventory[group].get(size, []), key=lambda s: (
            s != key, PurePosixPath(s).name != PurePosixPath(name).name, s))
        for path in paths:
            if check.inspect_one(root/path, size, digest, True) == "verified":
                parts(path)
                result[key] = path
                break
        else:
            raise ValueError("缺少符合 SHA-256 的文件 " + key)
    return result


def remap(doc, mapping):
    """Rewrite only loader selections. Includes promoted fields in the pinned I2V subgraph."""
    result = deepcopy(doc)
    bindings = {}
    for old, new in mapping.items():
        group, name = parts(old)
        target_group, selected = parts(new)
        if group != target_group:
            raise ValueError("不能跨类别替换模型")
        bindings[group, name] = selected

    def replace(group, val):
        if not isinstance(val, str):
            return val
        return bindings.get((group, val.replace("\\", "/")), val)

    def ui(block):
        subs = block.get("definitions", {}).get("subgraphs", [])
        sub_ids = {s["id"] for s in subs}
        for node in block.get("nodes", []):
            kind = node.get("type")
            names = SUBFIELDS if kind in sub_ids else LOADERS.get(kind, {})
            if not names:
                continue
            widget = node.get("widgets_values")
            named = node.get("widgets_values_named")
            if isinstance(widget, dict):
                for field, group in names.items():
                    if field in widget:
                        widget[field] = replace(group, widget[field])
            elif isinstance(widget, list) and isinstance(named, dict):
                if list(named.values()) != widget:
                    raise ValueError("控件顺序不符，停止改图")
                for index, field in enumerate(named):
                    if field in names:
                        widget[index] = replace(names[field], widget[index])
            elif isinstance(widget, list) and widget and kind in LOADERS:
                widget[0] = replace(next(iter(names.values())), widget[0])
            if isinstance(named, dict):
                for field, group in names.items():
                    if field in named:
                        named[field] = replace(group, named[field])
        for sub in subs:
            ui(sub)

    if isinstance(result.get("nodes"), list):
        ui(result)
    else:
        for node in result.get("prompt", result).values():
            if not isinstance(node, dict):
                continue
            for field, group in LOADERS.get(node.get("class_type"), {}).items():
                inputs = node.get("inputs", {})
                if field in inputs:
                    inputs[field] = replace(group, inputs[field])
    return result


def save(documents, mapping, out):
    # Complete validation before creating a new directory. Never modify existing inputs.
    converted = {path.name: remap(json.loads(path.read_bytes()), mapping) for path in documents}
    if len(converted) != len(documents) or "bindings.json" in converted:
        raise ValueError("文件名重复或与清单冲突")
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    for name, data in {**converted, "bindings.json": mapping}.items():
        with (out / name).open("x", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)
            f.write("\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--models", type=Path, required=True, help="Trusted ComfyUI/models directory")
    ap.add_argument("--template", choices=("i2v", "r2v", "both"), default="both")
    ap.add_argument("--out", type=Path, required=True, help="New output directory")
    ap.add_argument("graphs", nargs="*", type=Path, help="Trusted H3 UI or API JSON from this package")
    a = ap.parse_args()
    if a.out.exists() or a.out.is_symlink():
        ap.error("输出目录已存在，请换用新目录")
    tasks = ["i2v", "r2v"] if a.template == "both" else [a.template]
    docs = a.graphs or [HERE / "examples" / file for t in tasks
                        for file in ("MiniMax-H3-" + t.upper() + ".json", "h3-" + t + ".api.json")]
    if not all(p.is_file() and p.suffix == ".json" and not p.is_symlink() for p in docs):
        ap.error("请提供本机可信的普通 JSON 文件")
    try:
        mapping = resolve(a.models, check.manifest(a.template))
        save(docs, mapping, a.out)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        ap.error(str(exc))
    print("文件已核验", len(mapping), "新画布与 API 文件", len(docs), "未排队")


if __name__ == "__main__":
    main()
