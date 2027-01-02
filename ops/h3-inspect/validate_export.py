#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright 2027 820m-alt and h3-inspect contributors
"""CPU-only ComfyUI validation of this package's two native API exports."""
from __future__ import annotations

import argparse
import asyncio
from copy import deepcopy
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from unittest.mock import patch

import check

ROOT = Path(__file__).resolve().parent


async def run(engine, model_list, graphs, template, models):
    sys.path.insert(0, str(engine))
    sys.argv = [str(engine/"main.py"), "--cpu", "--offline", "--disable-dynamic-vram"]
    if models is not None:
        sys.argv.extend(["--models-directory", str(models.resolve(strict=True))])
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", CUDA_VISIBLE_DEVICES="")
    import comfy.options
    comfy.options.enable_args_parsing()
    import execution
    import folder_paths
    import nodes
    import server
    from app.assets.manager import default_asset_manager
    from comfyui_version import __version__

    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        for name in ("input", "output", "user"):
            folder = root/name
            folder.mkdir()
            getattr(folder_paths, "set_" + name + "_directory")(str(folder))
        for image in ("h3-boat.png", "h3-lake.png"):
            shutil.copyfile(ROOT/"examples"/image, root/"input"/image)
        server.PromptServer(asyncio.get_running_loop(), default_asset_manager())
        await nodes.init_extra_nodes(init_custom_nodes=False, init_api_nodes=False)
        real = folder_paths.get_filename_list
        print("ComfyUI", __version__, "CPU only. File list:", model_list)
        failed = False
        for task in (("i2v", "r2v") if template == "both" else (template,)):
            manifest = check.manifest(task)
            def files(name):
                paths = real(name)
                if model_list == "installed":
                    return paths
                return sorted(set(paths) | {item.split("/", 1)[1] for item in manifest
                                            if item.startswith(name + "/")})
            graph = json.loads((graphs/f"h3-{task}.api.json").read_bytes())["prompt"]
            with patch.object(folder_paths, "get_filename_list", side_effect=files):
                ok, error, outputs, details = await execution.validate_prompt(
                    "structural-" + task, deepcopy(graph), None)
            if not ok or details or "92" not in outputs:
                failed = True
                print(task, "REJECTED", str((error or {}).get("type", "")), sorted(details))
                for name, record in details.items():
                    print(" ", name, record.get("class_type"),
                          [e.get("type") for e in record.get("errors", [])])
            else:
                print(task, "PASS", len(graph), "nodes, outputs", sorted(outputs))
        print("No queue, sampling, weight read or generated media. Model list:", model_list)
        return int(failed)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--comfy", type=Path, required=True, help="Trusted ComfyUI source directory")
    ap.add_argument("--model-list", choices=("installed", "virtual"), default="installed",
                    help="Use virtual only to isolate structural errors without any weights")
    ap.add_argument("--graphs", type=Path, default=ROOT/"examples", help="Trusted example or binding directory")
    ap.add_argument("--template", choices=("both", "i2v", "r2v"), default="both")
    ap.add_argument("--models", type=Path, help="Separate models directory for ComfyUI versions supporting --models-directory")
    args = ap.parse_args()
    if args.model_list == "virtual" and args.graphs.resolve() != (ROOT/"examples").resolve():
        ap.error("使用适配目录时必须检查实际安装的文件名")
    engine = args.comfy.expanduser().resolve()
    if not (engine/"execution.py").is_file() or not (engine/"nodes.py").is_file():
        ap.error("ComfyUI not found")
    return asyncio.run(run(engine, args.model_list, args.graphs.resolve(), args.template, args.models))


if __name__ == "__main__":
    sys.exit(main())
