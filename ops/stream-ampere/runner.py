#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2027 820m-alt and contributors
"""私人 Ampere 入口。無參數只顯示操作說明，不會啟動 Studio。"""
from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path
import sys

COMMANDS = {
    "weights", "doctor", "validate", "gpu-check", "start", "serve", "status", "key",
    "stop", "history", "get", "probe", "run", "wait", "save", "cancel",
}
USAGE = """Ampere · 私人 Stream 工作區
  ampere weights --plan       查看權重需求（單獨用 weights 也只預覽）
  ampere weights --verify     驗證並重用已指定的本機來源
  ampere weights --download   明確要求下載缺件，另可加 --only adapter
  ampere doctor | validate | gpu-check
  ampere start [--safe] [--no-cache] | status | key | stop
  ampere start --director qwen2.5:1.5b [--director-port 11434]  選用本機分鏡助手
  ampere probe --wait | history | run --help
  ampere benchmark --tag 任務名 [--native]  執行 06 首幀實測，需先 start --no-cache
未指定命令不會啟動服務。stop 只停止本工作區服務，不關閉或釋放實例。"""


def weights(args, cache):
    # Rebuild the CLI from recognised options. In particular never accept a --root override.
    p = argparse.ArgumentParser(prog="ampere weights", allow_abbrev=False)
    modes = p.add_mutually_exclusive_group()
    for opt in ("plan", "verify", "download"):
        modes.add_argument("--" + opt, action="store_true")
    p.add_argument("--reuse", action="append", type=Path, default=[])
    p.add_argument("--link-cache", action="store_true")
    p.add_argument("--refiner", action="store_true")
    p.add_argument("--only", choices=("core","support","all","small","adapter"))
    p.add_argument("--source", choices=("hf","cn"))
    p.add_argument("--workers", type=int)
    p.add_argument("--retries", type=int)
    p.add_argument("--resume-min-blocks", type=int)
    a = p.parse_args(args)
    if a.link_cache and (a.verify or a.download or a.reuse):
        p.error("--link-cache 只可配合 --plan、--only 或 --refiner")
    opts = ["weights"]
    if a.plan or not (a.verify or a.download or a.link_cache):
        opts.append("--plan")
    if a.verify:
        opts.append("--verify")
    if a.link_cache:
        opts.append("--link-cache")
    if a.refiner:
        opts.append("--refiner")
    if a.verify or a.download:
        sources = ([Path(cache)] if cache else []) + a.reuse
        for src in sources:
            if not src.is_dir():
                raise ValueError("既有權重來源不可達，請檢查掛載")
            opts += ["--reuse", str(src.resolve(strict=True))]
    if a.resume_min_blocks is not None:
        if not a.download or a.only != "core" or a.refiner or a.reuse:
            p.error("--resume-min-blocks 需配合 --download --only core，且不接受 --reuse 或精修")
        opts = ["weights", "--resume-min-blocks", str(a.resume_min_blocks)]
    for name in ("only", "source", "workers", "retries"):
        if getattr(a, name) is not None:
            opts += ["--" + name, str(getattr(a, name))]
    return opts


def command(base, cfg, argv):
    app = Path(cfg["app"])
    cache = cfg["cache"]
    home, runtime = base / "home", base / "runtime"
    for path in (base, home, home/"models", home/"work", home/"cache", runtime,
                 runtime/"ComfyUI", base/"exports"):
        if not path.is_dir() or path.is_symlink():
            raise ValueError("私人目錄不完整或已改為連結，請先核對")
    if str(base) != cfg["base"] or base.stat().st_uid != os.geteuid() or base.stat().st_mode & 0o077:
        raise ValueError("入口只供原擁有者在原私人目錄使用")
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("MAGI_", "MAGI2_", "STUDIO_", "STREAM_", "COMFY_"))
           and k not in ("PYTHONPATH","PYTHONHOME","BASH_ENV","ENV","NODE_DIR")}
    env.update(STUDIO_LEGACY_ROOT=str(runtime), STUDIO_WEB_VENV=str(runtime/".venv"),
               COMFY_DIR=str(runtime/"ComfyUI"), MAGI_HOME=str(home), WEIGHTS_DIR=str(home/"models"),
               MAGI_EDITION="stream", MAGI_READONLY="1", OMP_NUM_THREADS="8",
               PYTHONDONTWRITEBYTECODE="1", TMPDIR=str(home/"work"), XDG_CACHE_HOME=str(home/"cache"),
               PORT=str(cfg["port"]), COMFY_PORT=str(cfg["engine_port"]))
    if cache:
        env["STUDIO_MODEL_CACHE"] = cache
    cmd, args = argv[0], list(argv[1:])
    if cmd == "benchmark":
        p = argparse.ArgumentParser(prog="ampere benchmark", allow_abbrev=False)
        p.add_argument("--tag", required=True)
        p.add_argument("--native", action="store_true")
        opt = p.parse_args(args)
        if not opt.tag.replace("-", "").replace("_", "").isalnum():
            p.error("任務名只接受文字、數字、底線或連字號")
        return [str(runtime/".venv/bin/python"), str(app/"tools/benchmark.py"),
                str(app/"examples/stream/06-snow-five.studio.json"), "--require-no-cache",
                "--tag", opt.tag] + (["--native"] if opt.native else []), env
    if cmd not in COMMANDS:
        raise ValueError("不支援此命令。請執行 ampere --help")
    if cmd == "weights":
        opts = weights(args, cache)
    else:
        if cmd in ("start", "serve"):
            p = argparse.ArgumentParser(prog="ampere " + cmd, add_help=False, allow_abbrev=False)
            p.add_argument("--safe", action="store_true")
            p.add_argument("--no-cache", action="store_true")
            p.add_argument("--director")
            p.add_argument("--director-port", type=int)
            options, args = p.parse_known_args(args)
            if options.no_cache:
                env["STUDIO_COMFY_CACHE_NONE"] = "1"
            if options.safe:
                env["STREAM_SAFE"] = "1"
            if options.director is not None:
                model = options.director
                port = 11434 if options.director_port is None else options.director_port
                if (not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._:/+\-]{0,127}", model)
                        or ".." in model or "//" in model):
                    raise ValueError("只接受本機服務實際模型名，不接受 URL")
                if port in (cfg["port"], cfg["engine_port"]) or not 1 <= port <= 65535:
                    raise ValueError("分鏡助手必須使用另一個有效連接埠")
                env.update(STUDIO_DIRECTOR_ENDPOINT=f"http://127.0.0.1:{port}/v1",
                           STUDIO_DIRECTOR_MODEL=model)
            elif options.director_port is not None:
                raise ValueError("有 --director-port 時也要指定 --director 模型名")
        if cmd in ("run", "probe", "save", "wait"):
            # Studio uses exclusive creation for output files. Keep them below exports/.
            for i, arg in enumerate(args):
                key, sep, value = arg.partition("=")
                if key.startswith("--") and ("--save".startswith(key) or "--export".startswith(key)):
                    value = value if sep else (args[i+1] if i+1 < len(args) else "")
                    if not value or value in (".", "..") or Path(value).name != value:
                        raise ValueError("--save / --export 請只給檔名，結果存入私人 exports 目錄")
        opts = [cmd, *args]
    # Match use_v1.sh's final environment. Keep cwd private even on export/save.
    return ["/bin/bash", str(app/"studio"), *opts], env


def main(argv):
    if not argv or argv[0] in ("--help", "-h"):
        print(USAGE)
        return 0
    try:
        base = Path(__file__).resolve().parent
        cfg = json.loads((base/"settings.json").read_text())
        call, env = command(base, cfg, argv)
        os.umask(0o077)
        os.chdir(base/"exports")
        os.execve(call[0], call, env)
    except (OSError, ValueError, KeyError, TypeError) as err:
        print(f"未執行。{err}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
