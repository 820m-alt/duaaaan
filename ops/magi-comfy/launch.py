#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2027 820m-alt and contributors
"""Native, separate ComfyUI workspace for the pinned MAGI-2 Preview Stream graphs."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import socket
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
PACK = "comfyui-nd-magi2-offload"
PINS = {
    "stream_nodes.py": "2480eea484e54c5e4ca0e4dbf127c477c94f5e79ba330a151497d179b987175d",
    "studio_probe.py": "b62570cad613bf5a6401f59eb769365c29c29f0a7f215c89ca483cb51831f3ee",
    "prepare_nd24.py": "5aa486f0586892d066833903419bb02943d9ef155de38d600488f0b54ff37a9e",
    "prepare_stream.py": "c11ae339d9e67f5b4556008548517231d0025b9eaeb3ff706e2537d0a266fcfb",
    "nd_profiles.py": "bdad3815cba8fb7dbe32b3b736050ab35eaac4c0b43f91d32bef644d9c38011b",
}


def need(test, msg):
    if not test:
        raise ValueError(msg)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def manifest(studio):
    root = studio/"resources"
    items = json.loads((root/"models-lite.json").read_bytes())
    result = [x for x in items if not x["refiner"]] + [json.loads((root/"adapter.json").read_bytes())]
    need(len(result) == 5 and sum(x["bytes"] for x in result) == 94535630301, "清单不匹配")
    return result


def inventory(studio, models, adapter, verify):
    for row in manifest(studio):
        p = models/row["path"]
        if row["path"] == "loras/lora_v2_8nfe.pt" and adapter:
            p = adapter
        need(p.is_file() and p.stat().st_size == row["bytes"], "缺件或长度不符 " + row["path"])
        if verify or row["path"] == "loras/lora_v2_8nfe.pt":
            need(sha(p) == row["sha256"], "哈希不符 " + row["path"])
    print("五件文件", "SHA-256 通过" if verify else "长度匹配，仅校验了 LoRA 的 SHA-256")


def install_views(views, base):
    """Import only the three checksum-verified local example PNGs and their canvases."""
    folder = base/"user/default/workflows/MAGI-2 Views"
    folder.mkdir()
    shots = json.loads((views/"index.json").read_bytes())["shots"]
    need(len(shots)==3, "仅适用于三机位示例目录")
    for n, row in enumerate(shots, 1):
        stem = f"angle-{n:02d}"
        digest = row["image_sha256"]
        need(row["stem"] == stem and len(digest)==64 and set(digest) <= set("0123456789abcdef"),
             "非法示例清单")
        name = digest[:32] + ".png"
        img = views/"input"/name
        ui = views/(stem+".ui.json")
        need(not img.is_symlink() and not ui.is_symlink() and row["image"]==name and sha(img)==digest,
             "示例图片不匹配")
        graph = json.loads(ui.read_bytes())
        loaders = [node for node in graph["nodes"] if node["type"]=="LoadImage"]
        need(len(loaders)==1 and loaders[0]["widgets_values"][0]==name, "请检查 LoadImage")
        shutil.copyfile(img,base/"input"/name)
        shutil.copyfile(ui,folder/ui.name)


def stage(studio, nd, home, ampere, tap62, views):
    need(not os.path.lexists(home), "请用不存在的独立工作区。已有工作区直接 --run")
    need(home.parent.is_dir(), "请先创建工作区的父目录")
    for file in nd.rglob("*"):
        need(not file.is_symlink(), "请选择没有内部软链接的干净 ND 源码")
    with tempfile.TemporaryDirectory(dir=home.parent,prefix=".magi-install-") as tmp:
        t=Path(tmp)
        base=t/"work"
        base.mkdir(mode=0o700)
        custom=base/"custom_nodes"
        custom.mkdir()
        runtime=base/"runtime"
        if ampere:
            node=runpy.run_path(str(studio/"tools/prepare_nd24.py"))["build"](nd,runtime)
            fork=runtime/"stream_runtime"
        else:
            runtime.mkdir()
            node=runtime/PACK
            shutil.copytree(nd,node,ignore=shutil.ignore_patterns(".git","__pycache__","*.pyc","*.safetensors","*.pt","*.ckpt","*.pth",".venv"))
            fork=runpy.run_path(str(studio/"tools/prepare_stream.py"))["prepare"](node,runtime)
        need((fork/"inference/model/qwen35.py").is_file(), "缺少文字编码器实现")
        if tap62:
            alt=runtime/"preview-62"
            runpy.run_path(str(HERE.parent/"qwen-62/stage.py"))["stage"](node,alt)
            node=alt
        (custom/PACK).symlink_to(Path("../runtime")/node.name,target_is_directory=True)
        for f in ("studio_probe.py","stream_nodes.py"):
            shutil.copyfile(studio/"tools"/f,custom/f)
        for d in ("input","output","temp","user/default/workflows/MAGI-2 Stream"):
            (base/d).mkdir(parents=True)
        for n in ("snowline.png","boat.png","tea.png"):
            img=studio/"frontend/dist"/n
            if not img.is_file():
                img=studio/"frontend/public"/n
            shutil.copyfile(img,base/"input"/n)
        for f in (studio/"examples/stream").glob("*.ui.json"):
            if f.name.startswith("04-"):
                continue
            shutil.copyfile(f,base/"user/default/workflows/MAGI-2 Stream"/f.name)
        need((base/"user/default/workflows/MAGI-2 Stream/06-snow-five.ui.json").is_file(),"缺少 06 画布")
        if views:
            install_views(views.expanduser().resolve(strict=True),base)
        record={"views":bool(views),"v":1,"ampere":ampere,"tap62":tap62,"node":node.name,
                "digest":sha(node/"nvfp4_qwen.py"),"stream":PINS["stream_nodes.py"]}
        (base/"install.json").write_text(json.dumps(record,indent=2)+"\n")
        need(not os.path.lexists(home), "工作区已存在，未覆盖")
        base.rename(home)


def validate_workspace(home):
    need(home.is_dir() and home.stat().st_uid==os.geteuid() and not home.stat().st_mode & 0o022,
         "请使用本人拥有的独立工作区，禁止组或其他用户写入")
    for name in ("input","output","temp","user","custom_nodes","runtime"):
        path=home/name
        need(path.is_dir() and not path.is_symlink(),"工作区目录缺失或已重定向 " + name)
    for name in ("cache","input","output","temp","user"):
        root=home/name
        need(not root.is_symlink() and not any(p.is_symlink() for p in root.rglob("*")),
             "请勿从工作区重定向读写路径 " + name)
    manifest_path=home/"install.json"
    need(not manifest_path.is_symlink() and manifest_path.is_file(), "缺少工作区初始化信息")
    meta=json.loads(manifest_path.read_bytes())
    need(meta["v"]==1 and meta["node"]==("preview-62" if meta["tap62"] else PACK),"节点配置不符")
    runtime=home/"runtime"
    for name in (PACK,meta["node"]):
        need((runtime/name).is_dir() and not (runtime/name).is_symlink(),"节点目录已改变")
    fork=runtime/"stream_runtime"
    expected=runtime/PACK/"vendor/magi2" if meta["ampere"] else fork
    need(fork.is_dir() and fork.resolve()==expected,"运行时目录已改变")
    return meta


def launch(a,studio,comfy,models,home,adapter):
    meta=validate_workspace(home)
    node=home/"custom_nodes"/PACK
    if meta["tap62"]:
        original=home/"runtime"/PACK
        runpy.run_path(str(HERE.parent/"qwen-62/stage.py"))["validate"](original)
        for rel in ("config.json","tokenizer.json","tokenizer_config.json","vocab.json"):
            need(sha(original/"assets/qwen35"/rel)==sha(node/"assets/qwen35"/rel),"分词器与实验配置不匹配")
        text=next(models/r["path"] for r in manifest(studio) if r["path"].startswith("text_encoders/"))
        for root in {text.parent,text.resolve().parent,models/"clip",home/"output/clip",
                     home/"output/text_encoders"}:
            for directory in (root,root/text.stem):
                need(not ((directory/"tokenizer.json").is_file() and (directory/"config.json").is_file()),
                     "62 层实验仅使用随包分词器，请选择独立模型目录")
    need(node.resolve()==(home/"runtime"/meta["node"]).resolve() and sha(node/"nvfp4_qwen.py")==meta["digest"],
         "节点完整性校验失败")
    for name in ("studio_probe.py","stream_nodes.py"):
        need(sha(home/"custom_nodes"/name)==PINS[name], "本工作区插件版本不符")
    cards=subprocess.check_output(["nvidia-smi","--query-gpu=name,memory.total,compute_cap",
        "--format=csv,noheader,nounits"],text=True,timeout=10).strip().splitlines()
    need(len(cards)==1, "此入口为一张物理 GPU 设计")
    name,mib,sm=[s.strip() for s in cards[0].split(",")]
    need(float(sm)>=8.0 and (float(sm)>=8.9 or meta["ampere"]), "Ampere 需要用 --ampere --init 新建工作区")
    settings=runpy.run_path(str(studio/"tools/nd_profiles.py"))["profile"](int(mib)/1024,a.safe,True)
    # ComfyUI creates and cleans its own "temp" child. Isolate every invocation.
    scratch=tempfile.mkdtemp(prefix="comfy-",dir=home/"temp")
    args=[sys.executable,"-B",str(comfy/"main.py"),"--offline","--listen","127.0.0.1","--port",str(a.port),
          "--disable-auto-launch","--disable-metadata",*settings["comfy_args"],
          "--base-directory",str(home),"--models-directory",str(models),"--temp-directory",scratch]
    if a.no_cache:
        args.append("--cache-none")
    args += ["--disable-all-custom-nodes","--whitelist-custom-nodes",PACK,"studio_probe.py","stream_nodes.py"]
    env={k:v for k,v in os.environ.items() if not k.startswith(("STUDIO_","MAGI2_","MAGI_","STREAM_"))
         and k not in ("PYTHONPATH","PYTHONHOME","NODE_DIR","PYTORCH_CUDA_ALLOC_CONF")}
    env.update(settings["env"])
    env.update(MAGI_EDITION="stream",MAGI_HOME=str(home),WEIGHTS_DIR=str(models),HF_HUB_OFFLINE="1",
               MAGI2_FORK_DIR=str(home/"runtime/stream_runtime"),MAGI2_CKPT_ROOT=str(models/"magi2"),
               MAGI_PREVIEW_TAP62="1" if meta["tap62"] else "0",STUDIO_ND_QWEN_MEMORY="mmap",
               PYTHONDONTWRITEBYTECODE="1",PYTORCH_ALLOC_CONF="expandable_segments:True",
               OMP_NUM_THREADS="8",HF_HOME=str(home/"cache/hf"),TORCH_HOME=str(home/"cache/torch"),
               TRITON_CACHE_DIR=str(home/"cache/triton"),TORCHINDUCTOR_CACHE_DIR=str(home/"cache/inductor"))
    if adapter:
        # Only an explicitly verified path with the filename expected by the loader.
        env["STUDIO_LEGACY_ROOT"]=str(adapter.parents[2])
    with socket.socket() as sock:
        # Allow a recently stopped ComfyUI socket in TIME_WAIT, never a live listener.
        sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        sock.bind(("127.0.0.1",a.port))
        sock.listen(1)
    print("启动原生 ComfyUI", name, settings["nd_profile"], "62层实验", meta["tap62"],
          f"http://127.0.0.1:{a.port}/",flush=True)
    os.chdir(comfy)
    os.execve(sys.executable,args,env)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--comfy",type=Path,required=True)
    p.add_argument("--nd",type=Path,help="Clean ND checkout at 6e1c64ef. Required for --init")
    p.add_argument("--studio",type=Path,default=PROJECT/"source/magi2-studio")
    p.add_argument("--models",type=Path,required=True)
    p.add_argument("--workspace",type=Path,required=True)
    p.add_argument("--adapter-root",type=Path,help="Optional existing Studio root containing resources/adapter")
    p.add_argument("--port",type=int,default=8189)
    p.add_argument("--ampere",action="store_true",help="Choose the isolated SM 8.6 compatibility layer at setup")
    p.add_argument("--tap62",action="store_true",help="Experimental: omit last two text blocks at setup")
    p.add_argument("--views",type=Path,help="At setup, also import the example snow-views directory")
    p.add_argument("--verify",action="store_true")
    p.add_argument("--safe",action="store_true")
    p.add_argument("--no-cache",action="store_true")
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--init",action="store_true")
    mode.add_argument("--run",action="store_true")
    a=p.parse_args()
    os.umask(0o077)
    try:
        need(sys.version_info[:2]==(3,12),"请用 Studio 的 Python 3.12 环境执行")
        need(a.init or not (a.ampere or a.tap62 or a.views), "--ampere、--views 与 --tap62 仅用于 --init")
        need(1024<=a.port<=65535, "端口范围无效")
        studio,comfy,models=[p.expanduser().resolve(strict=True) for p in [a.studio,a.comfy,a.models]]
        home=a.workspace.expanduser().absolute()
        need(".." not in home.parts and not home.is_symlink(),"请选择独立工作路径")
        home=home.resolve()
        for f,target in PINS.items():
            need(sha(studio/"tools"/f)==target, "需要固定版本的 Studio 工具 " + f)
        need(sha(comfy/"main.py")=="441ea859b2458c37ec965f502acbd664e69ce3d09b54616551b3a9da1d982c2e",
             "需要固定版本 ComfyUI a277b5bf。请在单独目录安装，不降级原程序")
        need(not (comfy/"extra_model_paths.yaml").is_file(),
             "已有额外搜索路径，请改用独立的 ComfyUI 内核目录以免同名节点或模型冲突")
        adapter=a.adapter_root.expanduser().resolve(strict=True)/"resources/adapter/lora_v2_8nfe.pt" if a.adapter_root else None
        inventory(studio,models,adapter,a.verify)
        for folder in (studio,comfy,models):
            need(not folder.is_relative_to(home) and not home.is_relative_to(folder), "工作区应与源码、模型目录分开")
        if a.init:
            need(a.nd is not None,"--init 需要 --nd 指定 ND 仓库")
            nd=a.nd.expanduser().resolve(strict=True)
            need(not home.is_relative_to(nd),"工作区不能放在 ND 内")
            need(sha(nd/"nvfp4_qwen.py")=="2d45bc7e3b12c7a7568638a7d7b7ab5e5c1a8fa19ed92bde5f35ff8f47248be2",
                 "请使用固定 ND 6e1c64ef 的原始文件")
            stage(studio,nd,home,a.ampere,a.tap62,a.views)
            print("已创建私人目录，不修改主程序，不提交任务")
        elif a.run:
            launch(a,studio,comfy,models,home,adapter)
        else:
            print("文件检查结束。--init 建立新工作区，--run 打开已配置的工作区。")
    except (ValueError, RuntimeError, KeyError, OSError, subprocess.SubprocessError) as exc:
        p.error(str(exc))


if __name__=="__main__":
    main()
