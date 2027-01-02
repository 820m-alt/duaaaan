#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2027 820m-alt and contributors
"""Prepare one editable text brief via a local Studio director. Does not start or queue a video."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import runpy
import sys
import time


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--studio", type=Path, default=Path(__file__).resolve().parents[2]/"source/magi2-studio")
    ap.add_argument("--brief", type=Path, required=True, help="仅提供文字的 UTF-8 文件")
    ap.add_argument("--out", type=Path, required=True, help="新建一份 JSON 草稿")
    ap.add_argument("--model", help="本机服务已加载的模型名称，省略时只做规则拆分")
    ap.add_argument("--port", type=int, default=8080, help="仅限 127.0.0.1 的 OpenAI 兼容接口")
    ap.add_argument("--seconds", type=float, default=5)
    ap.add_argument("--image", action="store_true", help="提示助手有首帧。不读取或上传图片")
    ap.add_argument("--timeout", type=float, default=20)
    args = ap.parse_args(argv)
    os.umask(0o077)
    try:
        if not (1024 <= args.port <= 65535 and 0.1 <= args.timeout <= 60):
            ap.error("端口或超时无效")
        if not args.brief.is_file() or args.brief.stat().st_size > 32768:
            ap.error("请提供不超过 32 KiB 的本地纯文本文件")
        if os.path.lexists(args.out) or not args.out.parent.is_dir() or not os.access(args.out.parent, os.W_OK):
            ap.error("请选择可写目录里的新输出文件")
        director = runpy.run_path(str(args.studio/"backend/prompt_director.py"))
        text = args.brief.read_text(encoding="utf-8-sig").strip()
        start = time.perf_counter()
        draft = director["direct"](text, args.seconds, image=args.image,
            action="rewrite" if args.model else "local",
            endpoint=f"http://127.0.0.1:{args.port}/v1", model=args.model, timeout=args.timeout)
        result = dict(model=args.model, elapsed_s=round(time.perf_counter()-start,3),draft=draft)
        with args.out.open("x",encoding="utf-8") as fp:
            json.dump(result,fp,ensure_ascii=False,indent=2)
            fp.write("\n")
    except (ValueError,OSError) as exc:
        ap.error(str(exc))
    print("来源",draft["source"],"耗时",result["elapsed_s"],"秒")
    if args.model and draft["source"]!="llm":
        print("已回退为规则草稿，请检查服务或输出格式。",file=sys.stderr)
        return 1
    print("请查阅输出文件并核对镜头。未提交渲染任务。")
    return 0


if __name__=="__main__":
    sys.exit(main())
