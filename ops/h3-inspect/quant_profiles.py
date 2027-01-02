#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright 2027 820m-alt and contributors
"""Select H3 checkpoint and encoder independently. This never fetches or runs a model."""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path
import re
if __package__:
    from . import bind_models, check
else:
    import bind_models, check

HERE = Path(__file__).resolve().parent
BACKBONES = {"int8":"int8_convrot", "int4":"int4_convrot", "fp8":"fp8_scaled",
             "w6a8":"w6a8", "bf16":"bf16"}
ENCODERS = {"nvfp4":"nvfp4_awq", "int8":"int8_convrot", "int4":"int4_convrot", "bf16":"bf16"}
APPROVED = {"Comfy-Org/MiniMax-H3":"7361244d1a5a44bb6d1b3e72b9b2fe3d7bba968e",
            "Merserk/MiniMax-H3-INT4-ConvRot":"61d7325b228e2c83c46072dc2a55e6dbaa3a89c4"}


def require(cond, msg):
    if not cond:
        raise ValueError(msg)


def catalog():
    data = json.loads((HERE / "quantizations.json").read_bytes())
    require(len(data)==14, "量化文件清单不完整")
    for path, rec in data.items():
        category, filename = bind_models.parts(path)
        org = rec["repo"]
        require(APPROVED.get(org) == rec["commit"] and org in APPROVED
                and re.fullmatch(r"[a-z0-9_.-]+\.safetensors", filename)
                and rec["file"] == (filename if org.startswith("Merserk/") else path)
                and re.fullmatch(r"[0-9a-f]{64}",rec["sha256"])
                and type(rec["bytes"]) is int and rec["bytes"] > 0, "请核对量化清单来源")
    return data


def choose(template, backbone="int8", encoder="nvfp4"):
    require(template in ("i2v","r2v"), "模板须为 i2v 或 r2v")
    require(isinstance(backbone,str) and backbone in BACKBONES
            and isinstance(encoder,str) and encoder in ENCODERS, "未知主模型或视频编码器")
    base = check.manifest(template)
    family = "fl2va" if template=="i2v" else "ref2va"
    if (backbone,encoder) == ("int8","nvfp4"):
        return base, {}
    names = {"diffusion_models":f"minimax_h3_{family}_pruned_{BACKBONES[backbone]}.safetensors",
             "text_encoders":f"qwen3vl_32b_minimax_h3_{ENCODERS[encoder]}.safetensors"}
    items = catalog()
    paths = {}
    chosen = {}
    for key, expected in base.items():
        group = key.split("/",1)[0]
        new = group+"/"+names[group] if group in names else key
        if new != key:
            paths[key] = new
            row = items[new]
            expected = row["bytes"], row["sha256"]
        chosen[new] = expected
    return chosen, paths


def remap(doc, paths):
    """Update ordered/named widgets, loader inputs and metadata for alternate models."""
    if not paths:
        return deepcopy(doc)
    graph = bind_models.remap(doc, paths)
    items = catalog()
    def update(g):
        for node in g.get("nodes",[]):
            for meta in node.get("properties",{}).get("models",[]):
                if not isinstance(meta,dict):
                    continue
                id_ = str(meta.get("directory"))+"/"+str(meta.get("name"))
                if id_ not in paths:
                    continue
                new = paths[id_]
                source = items[new]
                meta.update(name=new.split("/",1)[1],
                            url=f"https://huggingface.co/{source['repo']}/resolve/{source['commit']}/{source['file']}")
                for name in ("hash","sha256","hash_type","size"):
                    meta.pop(name,None)
        for sub in g.get("definitions",{}).get("subgraphs",[]):
            update(sub)
    update(graph)
    return graph


def plan(template, backbone, encoder):
    items, _ = choose(template,backbone,encoder)
    records = catalog()
    original = json.loads((HERE / "templates/models-and-source.json").read_bytes())
    original = {m["path"]:m for graph in original["templates"] for m in graph["models"]}
    files = []
    for key,(size,digest) in items.items():
        if key in records:
            m=records[key]
            repo,commit,name=m["repo"],m["commit"],m["file"]
        else:
            m=original[key]
            repo,commit=m["upstream"],m["commit"]
            name=m["template_url"].split("/resolve/main/",1)[1]
        files.append(dict(path=key,bytes=size,sha256=digest,
                          url=f"https://huggingface.co/{repo}/resolve/{commit}/{name}"))
    return {"task":template,"backbone":backbone,"encoder":encoder,
            "reference_pair":(backbone,encoder)==("int8","nvfp4"),
            "total_bytes":sum(r["bytes"] for r in files),"files":files}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--template",choices=("i2v","r2v"),default="i2v")
    p.add_argument("--backbone",choices=tuple(BACKBONES),default="int8")
    p.add_argument("--encoder",choices=tuple(ENCODERS),default="nvfp4")
    p.add_argument("--models",type=Path,help="Trusted local ComfyUI/models directory")
    p.add_argument("--verify",action="store_true",help="Re-read full files to compare SHA-256")
    p.add_argument("--out",type=Path,help="Generate a new plan and two workflow copies")
    p.add_argument("--json",action="store_true")
    a=p.parse_args()
    if a.verify and not a.models:
        p.error("--verify 需要 --models")
    result=plan(a.template,a.backbone,a.encoder)
    entries,paths=choose(a.template,a.backbone,a.encoder)
    rc=0
    if a.models:
        report=check.inspect(a.models.expanduser(),entries,a.verify)
        result["inspection"]=report
        rc=int(not report["exact_locations_match"])
    if a.out:
        a.out.mkdir(mode=0o700,parents=True,exist_ok=False)
        for filename in (f"MiniMax-H3-{a.template.upper()}.json",f"h3-{a.template}.api.json"):
            doc=json.loads((HERE/"examples"/filename).read_bytes())
            (a.out/filename).write_text(json.dumps(remap(doc,paths),ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        (a.out/"models.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    if a.json:
        print(json.dumps(result,ensure_ascii=False,indent=2))
    else:
        print(a.template,a.backbone,a.encoder,"文件合计",result["total_bytes"],"bytes。不是显存占用。")
        if not result["reference_pair"]:
            print("实验组合。只改文件选择，不保证插件、LoRA、显存和画质兼容")
        for f in result["files"]:
            print(f["path"],f["bytes"],f["url"])
        for f in result.get("inspection",{}).get("items",[]):
            print(f["status"],f["path"])
    return rc


if __name__=="__main__":
    raise SystemExit(main())
