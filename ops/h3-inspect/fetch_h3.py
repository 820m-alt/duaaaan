#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright 2027 820m-alt and contributors
"""Fetch exactly the files of a named H3 plan. Keep user files and resume partial transfers."""
from __future__ import annotations

import argparse
from pathlib import Path
import os
import shutil
import time
from urllib.parse import urlsplit

import check
import quant_profiles as q

MIB = 1024 * 1024


def candidates(row, source):
    url = row["url"]
    q.require(url.startswith("https://huggingface.co/") and "/resolve/" in url,
              "需要固定的上游地址")
    if source == "hf":
        return [url]
    # The original digest stays mandatory across mirrors. Do not pass any credentials.
    repo, key = url.removeprefix("https://huggingface.co/").split("/resolve/", 1)
    path = key.split("/",1)[1]
    urls = []
    if repo in {"Comfy-Org/MiniMax-H3", "lightx2v/Minimax-h3-Turbo"} and not path.startswith("latent_upscale_models/"):
        urls.append("https://www.modelscope.cn/models/"+repo+"/resolve/master/"+path)
    return urls + [url.replace("https://huggingface.co/", "https://hf-mirror.com/",1)]


def inspect_target(root, row):
    target = root / row["path"]
    part = target.with_name(target.name+"."+row["sha256"][:16]+".part")
    info = check.inspect_one(target,row["bytes"],row["sha256"],False)
    if info == "size_only":
        state = check.inspect_one(target,row["bytes"],row["sha256"],True)
        q.require(state == "verified", "同名文件哈希不符，已保留原文件。请检查其他目录")
        return target,part,0,True
    q.require(info == "missing" and not target.is_symlink(), "目标已存在且内容冲突，保留原文件")
    q.require(not target.parent.is_symlink() and not part.is_symlink(), "仅向常规目录和文件续写")
    if part.exists():
        q.require(part.is_file() and part.stat().st_nlink==1, "临时文件不安全")
    offset = part.stat().st_size if part.exists() else 0
    q.require(0 <= offset <= row["bytes"], "临时文件长度不符，未覆盖")
    return target,part,offset,False


def receive(response, stream, start, total):
    q.require(urlsplit(response.url).scheme=="https", "仅接受 HTTPS 下载")
    end = total
    if response.status_code == 206:
        import re
        m = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", response.headers.get("Content-Range",""))
        q.require(m and int(m[1]) == start and int(m[3]) == total and start <= int(m[2]) < total,
                  "续传范围不匹配")
        end = int(m[2]) + 1
    else:
        q.require(response.status_code == 200 and start == 0, "源站不支持本次续传")
    if "Content-Length" in response.headers:
        q.require(int(response.headers["Content-Length"]) == end-start, "文件大小与清单不符")
    pos=start
    for buf in response.iter_content(2*MIB):
        if not buf:
            continue
        q.require(pos + len(buf) <= end, "收到超出范围的内容")
        q.require(stream.write(buf)==len(buf), "写入未完成")
        pos+=len(buf)
    q.require(pos == end, "连接提前关闭，保留已下载数据")
    return pos


def fetch_one(root,row,source,session):
    import requests
    target,part,start,done=inspect_target(root,row)
    if done:
        print("已核验并复用",row["path"],flush=True)
        return
    total=row["bytes"]
    target.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    endpoints=candidates(row,source)
    retries=0
    with os.fdopen(os.open(part,os.O_APPEND|os.O_CREAT|os.O_WRONLY|os.O_NOFOLLOW,0o600),"ab",buffering=0) as stream:
        import fcntl
        fcntl.flock(stream.fileno(),fcntl.LOCK_NB|fcntl.LOCK_EX)
        while (start:=os.fstat(stream.fileno()).st_size)<total:
            q.require(not os.path.lexists(target), "目标已存在，停止续传")
            endpoint=endpoints[retries%len(endpoints)]
            try:
                stop=min(total,start+256*MIB)-1
                h={"Accept-Encoding":"identity","Range":f"bytes={start}-{stop}"}
                with session.get(endpoint,stream=True,timeout=(15,60),headers=h) as r:
                    current=receive(r,stream,start,total)
                print(row["path"],current,"/",total,flush=True)
                retries=0
            except (requests.RequestException, ValueError, TimeoutError):
                retries+=1
                if retries>=6:
                    raise ValueError("来源暂不可用或响应范围不符，已保留分片。请检查网络、来源与许可") from None
                time.sleep(min(2**retries,20))
        os.fsync(stream.fileno())
        q.require(check.inspect_one(part,total,row["sha256"],True)=="verified",
                  "临时文件哈希不符，未安装。请手工核对保留的分片")
        os.link(part,target)
        part.unlink()
    print("已完成 SHA-256 校验",row["path"],flush=True)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--template",choices=("i2v","r2v","both"),default="i2v")
    ap.add_argument("--models",type=Path,required=True)
    ap.add_argument("--source",choices=("hf","mirrors"),default="hf")
    ap.add_argument("--backbone",choices=tuple(q.BACKBONES),default="int8")
    ap.add_argument("--encoder",choices=tuple(q.ENCODERS),default="nvfp4")
    ap.add_argument("--fetch",action="store_true",help="Transfer listed files. By using H3, its model license applies.")
    a=ap.parse_args()
    os.umask(0o077)
    root=a.models.expanduser().absolute()
    tasks=("i2v","r2v") if a.template=="both" else (a.template,)
    items={x["path"]:x for t in tasks for x in q.plan(t,a.backbone,a.encoder)["files"]}
    print("MiniMax H3 ·",a.template,a.backbone,a.encoder,len(items),"件",sum(x["bytes"] for x in items.values()),"bytes")
    print("请先阅读 templates/MiniMax-H3-COMMUNITY-LICENSE.txt。模型和输出另受许可及地区限制。")
    if not a.fetch:
        for row in items.values():
            print(row["path"],row["bytes"],row["url"])
        print("以上是计划。未联网或下载。")
        return
    try:
        import requests
        q.require(not root.is_symlink(), "模型根目录须为可信的实际目录")
        root.mkdir(mode=0o700,parents=True,exist_ok=True)
        entries={k:(v["bytes"],v["sha256"])for k,v in items.items()}
        status=check.inspect(root,entries,False)
        left=0
        for item in status["items"]:
            q.require(item["status"] in ("missing","size_only"),
                      "出现目录冲突、大小不一致或嵌套候选。请先查 check.py，再考虑 bind_models.py。")
            if item["status"]=="missing":
                row=items[item["path"]]
                _,part,offset,_=inspect_target(root,row)
                left+=row["bytes"]-offset
        q.require(shutil.disk_usage(root).free>=left+2*1024**3, "请核对剩余磁盘，下载后建议留至少 2 GiB")
        with requests.Session() as session:
            session.trust_env=False
            for row in sorted(items.values(),key=lambda x:x["bytes"]):
                fetch_one(root,row,a.source,session)
    except (ValueError,OSError) as exc:
        ap.error(str(exc))


if __name__=="__main__":
    main()
