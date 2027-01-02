#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright 2027 820m-alt and contributors
"""Keep H3 inputs, outputs, history and custom nodes separate from an existing ComfyUI."""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys

import desk

HERE = Path(__file__).resolve().parent
SAMPLES = ("h3-lake.png", "h3-boat.png")
ADDON = "duaaaan_h3"


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(path):
    return hashlib.sha256(path.read_bytes()).digest()


def verify(home):
    # Check every installed program/asset that the launcher relies on.
    root = home / "custom_nodes" / ADDON
    names = ["__init__.py", "quant_profiles.py", "quantizations.json", "builder.py", "desk.py", "check.py", "bind_models.py", "prompt_helper.py",
             "web/bridge.js", "ui/index.html", "ui/desk.css", "ui/desk.js",
             "templates/models-and-source.json", "templates/video_minimax_h3_i2v.json",
             "templates/video_minimax_h3_r2v.json"]
    names += list(desk.QUICK_FILES)
    for name in names:
        target = root / name
        source = HERE / ("addon.py" if name == "__init__.py" else name)
        check(target.is_file() and not target.is_symlink() and target.stat().st_size == source.stat().st_size
              and digest(target) == digest(source), f"不一致的扩展文件 {name}。指定新工作区并重新初始化")
    for key in desk.QUICK_HASHES:
        desk.asset(key)
    for sub in ("custom_nodes","input","user","output","temp"):
        path=home/sub
        check(path.is_dir() and not path.is_symlink(),"工作区子目录不可重定向 " + sub)
    check(not (home/"temp/temp").is_symlink(), "请使用独立的临时目录")
    for sample in SAMPLES:
        target = home / "input" / sample
        source = HERE / "examples" / sample
        check(target.is_file() and not target.is_symlink() and target.stat().st_size == source.stat().st_size
              and digest(target) == digest(source), "示例输入缺失或已改变，请保留原文件并新建工作区")


def create(home, engine):
    check(not os.path.lexists(home), "--setup 只接受不存在的新工作区。打开旧工作区时去掉此参数")
    home.mkdir(mode=0o700, parents=True)
    for part in ("custom_nodes", "input", "output", "temp", "user"):
        (home / part).mkdir(mode=0o700)
    desk.install(engine, workspace=home)
    for sample in SAMPLES:
        with (home / "input" / sample).open("xb") as f:
            f.write((HERE / "examples" / sample).read_bytes())
    verify(home)


def paths(engine, home, models):
    engine = Path(engine).expanduser().resolve(strict=True)
    check((engine / "main.py").is_file() and (engine / "comfy" / "cli_args.py").is_file(),
          "--comfy 需要可信的完整 ComfyUI 安装目录")
    models = Path(models).expanduser().resolve(strict=True)
    check(models.is_dir(), "--models 指向已有的 models 目录")
    home = Path(home).expanduser().absolute()
    check(".." not in home.parts and not home.is_symlink(), "工作区路径不能含 .. 或指向软链接")
    home = home.resolve()
    for item in (engine, models, HERE):
        check(not item.is_relative_to(home) and not home.is_relative_to(item),
              "使用独立目录。工作区不能与程序、ComfyUI 或模型目录相互包含")
    return engine, home, models


def command(engine, home, models, port, mode, reserve):
    check(type(port) is int and 1024 <= port <= 65535, "端口应在 1024 至 65535 之间")
    check(mode in {"default", "pytorch", "lowvram", "cpu-check"}, "模式错误")
    check(0 <= reserve <= 16, "预留显存参数错误")
    opts = [sys.executable, "-B", str(engine / "main.py"),
            "--listen", "127.0.0.1", "--port", str(port), "--offline", "--disable-auto-launch",
            "--base-directory", str(home), "--models-directory", str(models),
            "--temp-directory", str(home / "temp"), "--cache-none"]
    if mode == "cpu-check":
        opts += ["--cpu", "--disable-dynamic-vram"]
    else:
        opts += ["--reserve-vram", str(reserve)]
        if mode in ("pytorch", "lowvram"):
            opts += ["--use-pytorch-cross-attention"]
        if mode == "lowvram":
            opts += ["--disable-dynamic-vram", "--lowvram", "--disable-async-offload"]
    opts += ["--disable-all-custom-nodes", "--whitelist-custom-nodes", ADDON]
    return opts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--comfy", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--models", type=Path, required=True)
    parser.add_argument("--port", type=int, default=18762)
    parser.add_argument("--mode", choices=("default", "pytorch", "lowvram", "cpu-check"), default="default")
    parser.add_argument("--reserve", type=float, default=2.0)
    parser.add_argument("--setup", action="store_true", help="Create an additional workspace. Never replaces one.")
    parser.add_argument("--run", action="store_true", help="Start a local ComfyUI process, never submit a job")
    a = parser.parse_args()
    os.umask(0o077)
    try:
        engine, home, models = paths(a.comfy, a.workspace, a.models)
        cmd = command(engine, home, models, a.port, a.mode, a.reserve)
        supported = (engine/"comfy/cli_args.py").read_text(encoding="utf-8")
        for option in cmd:
            if option.startswith("--"):
                check(option in supported, "当前 ComfyUI 未找到开关 " + option)
        if a.setup:
            create(home, engine)
            print("已初始化独立工作区")
        if not a.run:
            print("检查通过，未启动，未提交任务。运行时使用同一套参数，去掉 --setup，增加 --run")
            return
        verify(home)
        with socket.socket() as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("127.0.0.1", a.port))
            s.listen(1)
        if a.mode != "cpu-check":
            check(shutil.which("nvidia-smi"), "未发现 NVIDIA 工具。无卡只做管理或使用 cpu-check")
            cards = subprocess.check_output(["nvidia-smi", "--query-gpu=name,memory.total",
                                              "--format=csv,noheader"], timeout=12, text=True).strip()
            check(bool(cards), "没有可见的 NVIDIA 显卡")
            print(cards)
        print(f"独立 ComfyUI 地址 http://127.0.0.1:{a.port}/  模式 {a.mode}。未自动排队。", flush=True)
        os.chdir(engine)
        os.environ.update(PYTHONDONTWRITEBYTECODE="1", HF_HUB_OFFLINE="1")
        os.execv(sys.executable, cmd)
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
