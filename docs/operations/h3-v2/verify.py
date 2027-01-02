#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright 2027 820m-alt and contributors
"""Read-only verification for a restored H3 Desk 1.3 image and the public release bundle."""
from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path, PurePosixPath
import re
import sys

MANIFEST = "de1574645fa57522d2b3926698d1b47ed5f65415b3da5bd751a5af44e732c1b4"
NOTEBOOK = "3b96aa97a7510eeeef706e14d8fc4539a0328eb2eb149292b31651875b8269c4"
COMFY_MAIN = "441ea859b2458c37ec965f502acbd664e69ce3d09b54616551b3a9da1d982c2e"
ASSETS = {
    "index.html":"ui/index.html","desk.js":"ui/desk.js","desk.css":"ui/desk.css",
    "quick.html":"ui/quick.html","quick.css":"ui/quick.css","quick.js":"ui/quick.js",
    "boat.png":"examples/h3-boat.png","baseline.json":"examples/h3-i2v.api.json",
    "license.txt":"templates/MiniMax-H3-COMMUNITY-LICENSE.txt",
}


def require(test, msg):
    if not test:
        raise ValueError(msg)


def digest(path):
    require(path.is_file() and not path.is_symlink(), "缺少文件或文件被重定向")
    h=hashlib.sha256()
    with path.open("rb") as f:
        for part in iter(lambda:f.read(1<<20), b""):
            h.update(part)
    return h.hexdigest()


def verify_bundle(folder):
    folder=folder.resolve(strict=True)
    index=folder/"CHECKSUMS.txt"
    require(digest(index)==MANIFEST, "不是固定的 H3 Desk 1.3 发行包，或校验清单已变动")
    checked={}
    for line in index.read_text(encoding="utf-8").splitlines():
        value,name=line.split("  ",1)
        item=PurePosixPath(name)
        require(re.fullmatch("[0-9a-f]{64}",value) and item.parts and not item.is_absolute()
                and ".." not in item.parts and name not in checked, "非法清单条目")
        file=folder/name
        require(file.resolve()==file and digest(file)==value, "文件不匹配 "+name)
        checked[name]=value
    require(len(checked)==69 and set(ASSETS.values())<=checked.keys(),"清单不完整")
    return checked


def verify_image(root):
    folder=root/"duaaaan/ops/h3-inspect"
    checked=verify_bundle(folder)
    require((root/"h3").is_symlink() and (root/"h3").resolve(strict=True)==(folder/"h3").resolve()
            and os.access(root/"h3", os.X_OK), "启动入口未指向随包脚本")
    require(digest(root/"ComfyUI/main.py")==COMFY_MAIN, "ComfyUI 核心版本不同")
    require(digest(root/"00-H3-GPU.ipynb")==NOTEBOOK, "启动笔记本内容已变更")
    require(os.access(root/"magi2-studio/.venv/bin/python",os.X_OK),"缺少运行环境")
    return checked


def local_bytes(port, route, body=None):
    host=f"127.0.0.1:{port}"
    conn=http.client.HTTPConnection("127.0.0.1",port,timeout=8)
    try:
        headers={"Origin":"http://"+host,"X-H3-Desk":"1","Content-Type":"application/json"}
        conn.request("GET" if body is None else "POST",route,body=body,headers=headers)
        response=conn.getresponse()
        require(response.status==200,"本机服务未提供 "+route)
        data=response.read(2*1024*1024+1)
        require(len(data)<=2*1024*1024,"响应体超过校验范围")
        return data
    finally:
        conn.close()


def verify_service(port,checked):
    require(1024<=port<=65535,"端口不合法")
    base="/duaaaan-h3/"
    for route,name in ASSETS.items():
        require(hashlib.sha256(local_bytes(port,base+route)).hexdigest()==checked[name],
                "服务器返回了不同的文件 "+route)
    reply=json.loads(local_bytes(port,base+"action",
        b'{"action":"status","template":"i2v","backbone":"int8","encoder":"nvfp4"}'))
    require(reply.get("connected") and reply.get("quick24") is True and reply.get("missing_nodes")==[],
            "需要 start24 与完整首帧节点")
    models=reply.get("models") or {}
    items=models.get("items",[])
    require(len(items)==6 and models.get("total_bytes")==42720628151 and
            all(x["status"] in ("size_only","verified") for x in items), "首帧文件不全")
    stats=json.loads(local_bytes(port,"/api/system_stats"))
    devices=stats.get("devices",[])
    opts=stats.get("system",{}).get("argv",[])
    require(len(devices)==1 and devices[0].get("type")=="cuda","需要单张可见 CUDA 显卡")
    require("--use-pytorch-cross-attention" in opts and "--cache-none" in opts,"请核对运行参数")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--root",type=Path,default=Path("/root"),help="还原系统的用户根目录")
    mode.add_argument("--bundle",type=Path,help="仅核对独立发行包的 69 个文件")
    p.add_argument("--service",type=int,help="额外核对本机 start24 的实际 HTTP 端口")
    args=p.parse_args()
    try:
        if args.bundle is not None:
            checked=verify_bundle(args.bundle)
            print("H3 Desk 1.3，69 件文件通过。没有检验系统镜像。")
        else:
            checked=verify_image(args.root.resolve(strict=True))
            print("H3 Desk 1.3、启动入口、ComfyUI 主程序和未修改笔记本通过。")
        if args.service is not None:
            verify_service(args.service,checked)
            print("本机 9 项网页资源、节点、模型尺寸、GPU 和启动选项符合预期。")
        print("无下载、无生成。仍需另行核实模型哈希、实际出片和公众可租性。")
    except (OSError,ValueError,KeyError,TypeError,AttributeError,http.client.HTTPException) as e:
        print("未通过。",str(e) if type(e) is ValueError else "请检查路径、文件和本机服务。",file=sys.stderr)
        return 1
    return 0


if __name__=="__main__":
    raise SystemExit(main())
