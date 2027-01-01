#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2027 820m-alt and contributors
"""Stage a separate Ampere-compatible Stream installation from a trusted RC4 and ND checkout."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import tempfile

PACK = "comfyui-nd-magi2-offload"
PINS = {
    "prepare_nd24.py": "5aa486f0586892d066833903419bb02943d9ef155de38d600488f0b54ff37a9e",
    "stream_nodes.py": "2480eea484e54c5e4ca0e4dbf127c477c94f5e79ba330a151497d179b987175d",
    "studio_probe.py": "b62570cad613bf5a6401f59eb769365c29c29f0a7f215c89ca483cb51831f3ee",
}
MAIN = "441ea859b2458c37ec965f502acbd664e69ce3d09b54616551b3a9da1d982c2e"
COMFY_DIRS = set(("alembic_db api_server app blueprints comfy comfy_api comfy_api_nodes "
                  "comfy_config comfy_execution comfy_extras middleware utils").split())


def check(path, expected):
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError(f"Unexpected revision of {path.name}, check the RC4 prerequisites")


def skip(folder, names):
    root = Path(folder)
    return [n for n in names if n.startswith(".") or n == "__pycache__" or
            (root/n).is_symlink() or (root/n).suffix.lower() in
            {".pyc", ".pt", ".pth", ".ckpt", ".safetensors", ".db", ".sqlite", ".log"}]


def copy_comfy(source, dest):
    dest.mkdir()
    for entry in source.iterdir():
        if entry.is_symlink() or entry.name.startswith("."):
            continue
        if entry.is_file() and (entry.suffix == ".py" or entry.name in {
            "alembic.ini", "LICENSE", "pyproject.toml", "requirements.txt", "default_workflow.json"
        }):
            shutil.copyfile(entry, dest/entry.name)
        elif entry.is_dir() and entry.name in COMFY_DIRS:
            shutil.copytree(entry, dest/entry.name, ignore=skip)
    for name in ("models", "custom_nodes", "input", "output", "user", "temp"):
        (dest/name).mkdir()


def stage(studio, legacy, comfy, out):
    """Build privately, then rename. Only use locally trusted, inactive source directories."""
    studio, legacy, comfy = [Path(p).resolve(strict=True) for p in (studio, legacy, comfy)]
    nd = (comfy/"custom_nodes"/PACK).resolve(strict=True)
    out = Path(out).absolute()
    if out.exists() or out.is_symlink():
        raise FileExistsError("Select a new, unused --out path")
    out = out.parent.resolve(strict=True) / out.name
    if any(out.is_relative_to(p) for p in (studio, legacy, comfy, nd)):
        raise ValueError("Use a separate output directory outside all source trees")
    if (legacy/"edition.txt").read_text().strip() != "stream":
        raise ValueError("Only the Stream edition is supported")
    for name in ("python", "python3"):
        exe = legacy/".venv/bin"/name
        if not exe.is_file() or not os.access(exe, os.X_OK):
            raise ValueError("Expected an installed Stream virtual environment")
    for name, digest in PINS.items():
        check(studio/"tools"/name, digest)
    check(comfy/"main.py", MAIN)
    for f in (nd/"assets/qwen35/tokenizer.json", studio/"scripts/use_v1.sh", studio/"studio"):
        if not f.is_file():
            raise FileNotFoundError(f.name)
    if any(p.is_symlink() for p in nd.rglob("*") if ".git" not in p.parts):
        raise ValueError("Expected a clean ND checkout without internal symlinks")
    transform = runpy.run_path(str(studio/"tools/prepare_nd24.py"))
    with tempfile.TemporaryDirectory(prefix=".stream-stage-", dir=out.parent) as tmp:
        root = Path(tmp)/"runtime"
        pack = transform["build"](nd, root)
        # Keep the original source, app data, keys and other nodes out of the new instance.
        copy_comfy(comfy, root/"ComfyUI")
        nodes = root/"ComfyUI/custom_nodes"
        (nodes/PACK).symlink_to("../../"+PACK, target_is_directory=True)
        for name in ("stream_nodes.py", "studio_probe.py"):
            shutil.copyfile(studio/"tools"/name, nodes/name)
        (root/".venv").symlink_to(legacy/".venv", target_is_directory=True)
        (root/"edition.txt").write_text("stream\n")
        (root/"resources/adapter").mkdir(parents=True)
        adapter = legacy/"resources/adapter/lora_v2_8nfe.pt"
        if adapter.is_file():
            check(adapter, "65e25c351713937f58d981e1a896ff8ebf6126b1f110046c0ffdc03a82d807cd")
            (root/"resources/adapter"/adapter.name).symlink_to(adapter)
        meta = json.loads((pack/"STUDIO_CHANGES.json").read_text())
        for name, expected in meta["modified_sha256"].items():
            check(nodes/PACK/name, expected)
        assert (root/"stream_runtime").samefile(nodes/PACK/"vendor/magi2")
        if out.exists() or out.is_symlink():
            raise FileExistsError("Destination appeared during staging")
        root.rename(out)
    return out


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--studio", type=Path, default=Path.cwd(), help="RC4 update or current source tree")
    args.add_argument("--legacy", type=Path, default=Path("/root/magi2-studio"))
    args.add_argument("--comfy", type=Path, default=Path("/root/ComfyUI"))
    args.add_argument("--out", type=Path, required=True)
    try:
        stage(**vars(args.parse_args()))
    except (OSError, ValueError) as exc:
        args.error(str(exc))
    print("STAGED Stream + ND24 compatibility. Run weights, validate and gpu-check before inference.")
