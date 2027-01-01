#!/usr/bin/env python3
"""Convert a verified local EAR-VAE 44.1 kHz state dictionary to safetensors.

Original standalone utility for the TELA input container. Never uses a network,
imports a model implementation, launches inference or accepts arbitrary pickle input.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = json.loads((ROOT / "sources.json").read_text(encoding="utf-8"))["groups"][
    "ear_mamad"
][0]


def digest(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def validate_layout(state):
    def shape(key):
        return tuple(state[key].shape)

    def weight(prefix):
        return shape(
            prefix + (".weight_v" if prefix + ".weight_v" in state else ".weight")
        )

    if shape("transformers.layers.0.pre_norm.gamma") != (64,):
        raise ValueError("EAR 预归一化维度不符")
    if (
        len(shape("transformers.layers.0.ff.ff.2.weight")) != 2
        or shape("transformers.layers.0.ff.ff.2.weight")[0] != 64
    ):
        raise ValueError("EAR 前馈层维度不符")
    first = weight("decoder.layers.0")
    if len(first) != 3 or first[1:] != (64, 7):
        raise ValueError("EAR 入口维度不符")
    channels = first[0]
    for i in range(1, 6):
        sh = weight(f"decoder.layers.{i}.layers.1")
        if len(sh) != 3 or sh[0] != channels or sh[2] < 2 or sh[2] % 2:
            raise ValueError(f"EAR 第 {i} 层维度不符")
        channels = sh[1]
    if (
        weight("decoder.layers.7") != (2, channels, 7)
        or "decoder.layers.7.bias" in state
    ):
        raise ValueError("EAR 双声道出口维度不符")


def verify_converted(path):
    note = path.with_name(path.name + ".local.json")
    if not note.is_file():
        raise ValueError("找不到 EAR 转换记录，请检查本地转换结果")
    doc = json.loads(note.read_text(encoding="utf-8"))
    if doc.get("source_sha256") != SOURCE["sha256"] or digest(path) != doc.get(
        "output_sha256"
    ):
        raise ValueError("EAR 转换后文件的 SHA-256 与记录不符")


def _write(state, target, source_hash):
    import torch
    from safetensors import safe_open
    from safetensors.torch import save_file

    if (
        not isinstance(state, dict)
        or not state
        or any(
            not isinstance(k, str) or not torch.is_tensor(v) for k, v in state.items()
        )
    ):
        raise ValueError("仅接受扁平的张量字典")
    validate_layout(state)
    tensors = {k: v.detach().cpu().contiguous().clone() for k, v in state.items()}
    note = target.with_name(target.name + ".local.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() or note.exists():
        raise FileExistsError("目标文件或记录已存在，未覆盖")
    with tempfile.TemporaryDirectory(prefix=".ear-convert-", dir=target.parent) as tmp:
        partial = Path(tmp) / "audio.safetensors"
        save_file(tensors, str(partial))
        with safe_open(str(partial), framework="pt", device="cpu") as sf:
            if set(sf.keys()) != set(tensors):
                raise ValueError("转换前后张量名称不一致")
            for name, v in tensors.items():
                decoded = sf.get_tensor(name)
                if decoded.dtype != v.dtype or not torch.equal(decoded, v):
                    raise ValueError(f"转换前后张量不一致 {name}")
        meta = {
            "source_sha256": source_hash,
            "output_sha256": digest(partial),
            "tensors": len(tensors),
            "bytes": partial.stat().st_size,
        }
        manifest = Path(tmp) / "result.json"
        manifest.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
        # Same filesystem. Hard links publish without replacing an existing target.
        os.link(partial, target)
        os.link(manifest, note)
    return meta


def convert(root):
    src = root / SOURCE["path"]
    target = root / "vae/ear_vae_44k.safetensors"
    if (
        not src.is_file()
        or src.stat().st_size != SOURCE["bytes"]
        or digest(src) != SOURCE["sha256"]
    ):
        raise ValueError(
            "请先准备固定版本的原始 earlab 44.1 kHz 文件，源文件 SHA-256 校验不通过"
        )
    if target.exists():
        verify_converted(target)
        print("已有经过本工具校验的 EAR 文件，未改动")
        return
    import torch

    state = torch.load(str(src), map_location="cpu", weights_only=True, mmap=True)
    result = _write(state, target, SOURCE["sha256"])
    verify_converted(target)
    print("已转换并逐张量核对", target, "张量数", result["tensors"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(
        description="仅转换已核对摘要的本地 EAR 44.1 kHz 文件。默认只显示计划。"
    )
    p.add_argument("--models", required=True, type=Path)
    p.add_argument("--write", action="store_true", help="不加此标志只显示计划")
    args = p.parse_args()
    if args.write:
        convert(args.models)
    else:
        print("源文件", args.models / SOURCE["path"])
        print("转换目标", args.models / "vae/ear_vae_44k.safetensors")
        print("未写入。只用于 TELA，原始文件保留。执行时加 --write。")
