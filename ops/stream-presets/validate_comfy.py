#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""在已安裝的 Stream CPU 環境檢驗輸出的原生圖，不提交任務。"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import uuid
from unittest.mock import patch

import presets


def payloads(directory, studio, inputs):
    modules = presets.activate(studio)
    result = {}
    for file in sorted(directory.glob("*.studio.json")):
        stem = file.name.removesuffix(".studio.json")
        presets.check(re.fullmatch(r"(?:quick|wide|tall|rain|story|next)-s[0-9]{2,3}-v[1-4]", stem),
                      "只接受本工具生成的預設")
        job = modules[0].Submission.model_validate_json(file.read_bytes()).request
        presets.check(job.image and job.steps == 8 and job.preset in ("draft", "standard"),
                      "請使用 Stream 首幀工作流")
        graphs = presets.rendered(stem, job, modules)
        for kind, obj in graphs.items():
            saved = directory / f"{stem}.{kind}.json"
            presets.check(not saved.is_symlink() and saved.is_file()
                          and json.loads(saved.read_bytes()) == obj, f"{stem} 的 {kind} 已變更或不一致")
        image = directory/"input"/job.image
        presets.check(image.is_file() and not image.is_symlink(), f"{stem} 首幀缺失")
        shutil.copyfile(image, inputs/job.image)
        result[stem] = graphs["api"]["prompt"]
    presets.check(result, "找不到預設")
    return result


async def native(studio, engine, folder, prompts):
    # Mirrors Studio tools/validate_graphs.py. Use only the trusted ND, Studio
    # and built-in nodes. No prompt server socket is opened, and nothing is sampled.
    sys.argv = [str(engine/"main.py"), "--cpu", "--offline", "--disable-dynamic-vram"]
    sys.path.insert(0, str(engine))
    import comfy.options
    comfy.options.enable_args_parsing()
    import execution
    import folder_paths
    import nodes
    import server
    from app.assets.manager import default_asset_manager

    for kind in ("input", "output", "user"):
        getattr(folder_paths, "set_"+kind+"_directory")(str(folder/kind))
    custom = folder/"custom"
    folder_paths.folder_names_and_paths["custom_nodes"] = ([str(custom)], set())
    nd = engine/"custom_nodes/comfyui-nd-magi2-offload"
    presets.check((nd/"__init__.py").is_file(), "缺少 Stream 的 ND 節點")
    (custom/nd.name).symlink_to(nd, target_is_directory=True)
    for name in ("studio_probe.py", "stream_nodes.py"):
        (custom/name).symlink_to(studio/"tools"/name)
    server.PromptServer(asyncio.get_running_loop(), default_asset_manager())
    await nodes.init_extra_nodes(init_custom_nodes=True, init_api_nodes=False)
    files = json.loads((studio/"resources/models-lite.json").read_text())
    real = folder_paths.get_filename_list

    def names(group):
        return sorted(set(real(group)) | {f["path"].split("/",1)[1] for f in files
                                          if f["path"].startswith(group+"/")})

    with patch.object(folder_paths,"get_filename_list",side_effect=names):
        for name, graph in prompts.items():
            valid, error, _, details = await execution.validate_prompt(str(uuid.uuid4()),graph,None)
            presets.check(valid and not details, f"{name} 原生驗證失敗 {str(error or details)[:500]}")
            print("PASS", name)
    print("CPU 原生結構驗證完成。使用虛擬模型清單，未載入權重或執行生成。")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path)
    p.add_argument("--studio",type=Path)
    p.add_argument("--comfy",required=True,type=Path)
    args = p.parse_args()
    studio = presets.studio_path(args.studio)
    comfy = args.comfy.resolve(strict=True)
    os.environ.update(MAGI_EDITION="stream", CUDA_VISIBLE_DEVICES="", HF_HUB_OFFLINE="1",
                      TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")
    with tempfile.TemporaryDirectory(prefix="cpu-graph-") as tmp:
        root = Path(tmp)
        for name in ("input","output","custom","user"):
            (root/name).mkdir()
        prompts = payloads(args.directory,studio,root/"input")
        asyncio.run(native(studio,comfy,root,prompts))


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    main()
