#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2027 820m-alt and contributors
"""Compare the two text paths in a fresh process per variant. Never writes user features."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import time
import importlib.util
import tempfile

from stage import validate, need, sha, LOADER, WEIGHTS_SHA

PROMPTS = {
    "short": "赤狐向右走。",
    "normal": "清晨的雪松林中，一只赤狐向右缓步前行。低机位镜头平稳跟随，阳光照亮它背上的绒毛。雪地上出现一行浅浅的足迹。",
    "long": " ".join(["同一只赤狐沿松林小路缓慢行走，雪粉落在尾巴上，镜头和它保持同速，冬日的阳光落到树梢。"]*12),
}


def examples(folder):
    if folder is None:
        return PROMPTS
    prompts={}
    for n in ("01","02","03"):
        src=folder/("angle-"+n+".api.json")
        graph=json.loads(src.read_bytes())["prompt"]
        node=graph["2"]
        need(node["class_type"]=="MAGI2TextEncode" and node["inputs"]["image"]==["21",0]
             and node["inputs"]["kind"]=="prompt","只接受原生三机位单首帧样例")
        brief=node["inputs"]["text"]
        need(isinstance(brief,str) and 0<len(brief)<=5000 and not brief.lstrip().startswith("{")
             and "<Figure" not in brief,"仅对照纯文字单首帧提示")
        # Same plain-text branch as Magi2InferenceEngine._ensure_figure_tokens(..., [1]).
        prompts["angle-"+n]=brief+"reference_layer:The first frame refers to <Figure 1>"
    return prompts


def feature_hash(tensor):
    return hashlib.sha256(tensor.detach().cpu().contiguous().view(__import__("torch").uint8).numpy().tobytes()).hexdigest()


def load_module(folder):
    sys.path.insert(0, str(folder / "vendor/magi2"))
    spec=importlib.util.spec_from_file_location("nd_local_tower", folder/LOADER)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def measure(args):
    import importlib.metadata
    import torch
    os.environ["MAGI_PREVIEW_TAP62"]="1" if args.child=="shortened" else "0"
    os.environ["STUDIO_ND_QWEN_STATES"]="stock"
    os.environ["STUDIO_ND_QWEN_MEMORY"]="mmap"
    pack=args.shortened if args.child=="shortened" else args.source
    loader=load_module(pack)
    need(torch.cuda.is_available() and torch.cuda.device_count()==1, "要求一张空闲 CUDA GPU")
    need(Path(loader.tokenizer_dir_for(str(args.weights))).resolve() == (pack/"assets/qwen35").resolve(),
         "请使用随节点的分词器，检查是否有其他同名文件夹")
    torch.cuda.synchronize()
    begin=time.perf_counter()
    with torch.inference_mode():
        enc=loader.load_nvfp4_text_encoder(str(args.weights), skip_layer=2)
    torch.cuda.synchronize()
    t=time.perf_counter()-begin
    blocks=len(enc.text_model.layers)
    need(blocks==(62 if args.child=="shortened" else 64),"实际构建层数不符")
    report=dict(gpu=torch.cuda.get_device_name(),torch=torch.__version__,
                transformers=importlib.metadata.version("transformers"),blocks=blocks,
                load_s=round(t,3),cases={})
    for key,prompt in examples(args.views).items():
        # Warm the same shape once, then retain only the hash and memory counters.
        with torch.inference_mode():
            warm=enc.encode(prompt)
            torch.cuda.synchronize()
            warm_hash=feature_hash(warm)
            del warm
            samples=[]
            for i in range(args.repeat):
                torch.cuda.reset_peak_memory_stats()
                torch.cuda.synchronize()
                now=time.perf_counter()
                result=enc.encode(prompt)
                torch.cuda.synchronize()
                elapsed=time.perf_counter()-now
                peak=torch.cuda.max_memory_allocated()/2**20
                shape=list(result.shape)
                need(result.ndim==3 and shape[-1]==5120 and bool(torch.isfinite(result).all()),"无效文字特征")
                h=feature_hash(result)
                need(h==warm_hash, "同路径重复结果不一致，停止对照")
                samples.append([round(elapsed,4),round(peak,1)])
                if args.views:
                    label=enc.get_special_token(prompt,["<Figure 1>"],result)
                    need(bool(torch.isfinite(label).all()) and bool(torch.count_nonzero(label)),"无效首帧标签")
                    label_hash=feature_hash(label)
                    del label
                del result
        report["cases"][key]=dict(shape=shape,sha256=h,measurements_s_allocated_MiB=samples,
            median_s=statistics.median(x[0]for x in samples),peak_allocated_MiB=max(x[1]for x in samples))
        if args.views:
            report["cases"][key]["figure_sha256"]=label_hash
        print(args.child,key,shape,report["cases"][key]["median_s"],report["cases"][key]["peak_allocated_MiB"],flush=True)
    with args.out.open("x",encoding="utf-8") as output:
        output.write(json.dumps(report,indent=2)+"\n")


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--source",type=Path,required=True)
    ap.add_argument("--shortened",type=Path,required=True)
    ap.add_argument("--weights",type=Path,required=True)
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--repeat",type=int,default=3,choices=range(1,11))
    ap.add_argument("--views",type=Path,help="改测本仓库 snow-views 三条提示词和首帧标签")
    ap.add_argument("--child",choices=("original","shortened"),help=argparse.SUPPRESS)
    args=ap.parse_args()
    os.umask(0o077)
    args.out = args.out.expanduser().absolute()
    need(not os.path.lexists(args.out),"请提供新输出文件")
    for attr in ("source","shortened","weights"):
        setattr(args,attr,getattr(args,attr).expanduser().resolve(strict=True))
    parent = args.out.parent.resolve(strict=True)
    need(parent.is_dir() and os.access(parent,os.W_OK|os.X_OK), "请先建立可写的输出目录")
    for base in (args.source, args.shortened, args.weights.parent):
        need(not parent.is_relative_to(base), "请把报告写到源码与权重目录之外")
    args.out = parent/args.out.name
    validate(args.source)
    for rel in ("config.json","tokenizer.json","tokenizer_config.json","vocab.json"):
        need(sha(args.shortened/"assets/qwen35"/rel)==sha(args.source/"assets/qwen35"/rel),
             "两份分词器不同，请重新创建实验工作区")
    meta=json.loads((args.shortened/"MAGI_PREVIEW_62.json").read_bytes())
    need(meta["after"]==sha(args.shortened/LOADER) and meta["before"]==sha(args.source/LOADER),
         "请重新核对版本")
    os.environ.update(HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",PYTHONDONTWRITEBYTECODE="1")
    if args.child:
        measure(args)
        return
    need(args.weights.stat().st_size==16245589888 and sha(args.weights)==WEIGHTS_SHA,
         "请选择已验证的 MAGI-2 Preview 27B NVFP4")
    records={}
    with tempfile.TemporaryDirectory(prefix="features-") as tmp:
        for mode in ("original","shortened"):
            target=Path(tmp)/(mode+".json")
            subprocess.run([sys.executable,"-B",str(Path(__file__).resolve()),"--child",mode,
                "--source",str(args.source),"--shortened",str(args.shortened),
                *(["--views",str(args.views)] if args.views else []),
                "--weights",str(args.weights),"--repeat",str(args.repeat),"--out",str(target)],
                check=True,stdin=subprocess.DEVNULL)
            records[mode]=json.loads(target.read_bytes())
    a,b=records.values()
    records["equal"]={k:a["cases"][k]["shape"]==b["cases"][k]["shape"]
        and a["cases"][k]["sha256"]==b["cases"][k]["sha256"]
        and a["cases"][k].get("figure_sha256")==b["cases"][k].get("figure_sha256")
        for k in examples(args.views)}
    records["weights_sha256"]=WEIGHTS_SHA
    with args.out.open("x") as dst:json.dump(records,dst,ensure_ascii=False,indent=2);dst.write("\n")
    print("Exact feature matches",records["equal"])
    need(all(records["equal"].values()),"特征存在差异，不能采用该快捷路径")


if __name__ == "__main__":
    main()
