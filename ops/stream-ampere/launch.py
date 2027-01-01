#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2027 820m-alt and contributors
"""檢查現有 Stream，或以 --create 建立獨立 Ampere 入口。沒有任何下載或啟動操作。"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import runpy
import shlex
import shutil
import sys

HERE = Path(__file__).resolve().parent
DATA = Path("/root/autodl-tmp")
LEGACY = Path("/root/magi2-studio")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def locations(args):
    candidates = (HERE.parent.parent / "source/magi2-studio", Path.cwd() / "source/magi2-studio",
                  Path.cwd() / "magi2-studio-update", HERE.parent.parent / "magi2-studio-update",
                  Path.cwd(), args.legacy or LEGACY)
    app = args.studio or next((p for p in candidates if (p / "tools/prepare_nd24.py").is_file()), None)
    require(app, "找不到完整 Studio，請以 --studio 指定當前源碼目錄或已解壓的 RC4 更新包")
    app = app.resolve(strict=True)
    old = (args.legacy or (app if (app / "edition.txt").is_file() else LEGACY)).resolve(strict=True)
    comfy = (args.comfy or old.parent / "ComfyUI").resolve(strict=True)
    out = args.out or ((DATA if DATA.is_dir() else old.parent) / "ampere-private")
    require(".." not in out.parts and out.name not in ("", ".", ".."), "請使用全新的獨立目錄")
    out = out.parent.resolve(strict=True) / out.name
    require(not out.exists() and not out.is_symlink(), "目的地已存在，不會覆寫。若已建好請直接使用該目錄的 ampere")
    require(os.access(out.parent, os.W_OK | os.X_OK), "無法在指定父目錄建立工作區")
    cache = args.models or ((DATA / "magi2" if DATA.is_dir() else old / "runtime") / "models")
    if args.models is not None:
        require(cache.is_dir(), "--models 只能指定已存在的模型來源目錄")
    cache = cache.resolve(strict=True) if cache.is_dir() else None
    if cache:
        require(os.pathsep not in str(cache), "模型來源路徑不可含冒號")
    return app, old, comfy, cache, out


def inspect(app, old, comfy, cache, out, prep):
    nd = (comfy / "custom_nodes" / prep["PACK"]).resolve(strict=True)
    for src in (app, old, comfy, nd, cache, HERE):
        if src:
            require(not out.is_relative_to(src), "目的地不可放在既有程式、權重或工具目錄內")
    require((old / "edition.txt").read_text().strip() == "stream", "只支援已安裝的 Stream，請核對 --legacy")
    descriptor = old / ".venv/pyvenv.cfg"
    if descriptor.is_file():
        versions = [s.partition("=")[2].strip() for s in descriptor.read_text().splitlines()
                    if s.partition("=")[0].strip() in ("version", "version_info")]
        require(not versions or all(v.split(".")[:2] == ["3","12"] for v in versions),
                "請使用原有 Python 3.12 Stream 環境")
    for name in ("python", "python3"):
        exe = old / ".venv/bin" / name
        require(exe.is_file() and os.access(exe, os.X_OK), "舊版 Stream 虛擬環境不完整")
    for item in ("studio", "scripts/use_v1.sh", "tools/models.py", "tools/cli.py",
                 "frontend/dist/index.html", "resources/adapter.json", "resources/models-lite.json"):
        require((app / item).is_file(), f"缺少 {item}，請使用完整更新包或源碼")
    require(os.access(app / "studio", os.X_OK), "Studio 入口不可執行，請確認來源與掛載權限")
    require((HERE / "runner.py").is_file(), "請將 runner.py、prepare.py 與 launch.py 放在一起")
    require((nd / "assets/qwen35/tokenizer.json").is_file(), "缺少 ND 詞表")
    require(not any(p.is_symlink() for p in nd.rglob("*") if ".git" not in p.parts),
            "ND 源碼含內部連結，請核對固定版本")
    for name, digest in prep["PINS"].items():
        prep["check"](app / "tools" / name, digest)
    prep["check"](comfy / "main.py", prep["MAIN"])
    # Only run the pinned transform's in-memory checks. No imports from Comfy or Torch.
    runpy.run_path(str(app / "tools/prepare_nd24.py"))["render"](nd)
    adapter = json.loads((app / "resources/adapter.json").read_text())
    embedded = old / "resources/adapter/lora_v2_8nfe.pt"
    if embedded.is_file():
        prep["check"](embedded, "65e25c351713937f58d981e1a896ff8ebf6126b1f110046c0ffdc03a82d807cd")
    rows = [r for r in json.loads((app/"resources/models-lite.json").read_text()) if not r["refiner"]]
    if not embedded.is_file():
        rows.append(adapter)
    present = sum(1 for r in rows if cache and (cache / r["path"]).is_file()
                  and (cache / r["path"]).stat().st_size == r["bytes"])
    print(f"Stream 程式 {app}\n既有安裝 {old}\nComfyUI {comfy}\n只讀模型來源 {cache or '未指定'}")
    print(f"按檔名及長度找到 {present}/{len(rows)} 件，未重算模型雜湊。"
          f"內置 LoRA {'已校驗' if embedded.is_file() else '未發現，需外置檔'}。")
    print(f"新目錄 {out}，所在卷可用 {shutil.disk_usage(out.parent).free / 2**30:.2f} GiB。")


def create(app, old, comfy, cache, out, prep, port, engine_port):
    # Exclusive mkdir claims a private parent. prepare.stage only sees an absent child.
    out.mkdir(mode=0o700, exist_ok=False)
    runtime = out / "runtime"
    prep["stage"](app, old, comfy, runtime)
    for name in ("home", "home/models", "home/work", "home/cache", "exports"):
        (out / name).mkdir(mode=0o700)
    config = dict(base=str(out), app=str(app), cache=str(cache) if cache else None,
                  port=port, engine_port=engine_port)
    with (out / "settings.json").open("x", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)
    entry = out / "ampere"
    with entry.open("xb") as f:
        f.write((HERE / "runner.py").read_bytes())
    entry.chmod(0o700)
    print("已建立私人入口。未啟動服務、未下載權重。")
    print(shlex.quote(str(entry)), "weights --plan")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    ap.add_argument("--studio", type=Path, help="當前 Studio 或完整 RC4 更新目錄")
    ap.add_argument("--legacy", type=Path, help="已裝 Stream（含 .venv 和 edition.txt）")
    ap.add_argument("--comfy", type=Path, help="固定版 ComfyUI，預設在舊安裝旁")
    ap.add_argument("--models", type=Path, help="已有權重的只讀來源目錄")
    ap.add_argument("--out", type=Path, help="全新私人工作區，父目錄須存在")
    ap.add_argument("--port", type=int, default=6006)
    ap.add_argument("--engine-port", type=int, default=8188)
    ap.add_argument("--create", action="store_true", help="通過預檢後建立獨立入口")
    args = ap.parse_args(argv)
    try:
        require(1 <= args.port <= 65535 and 1 <= args.engine_port <= 65535
                and args.port != args.engine_port, "請指定兩個不同且有效的埠")
        prep = runpy.run_path(str(HERE / "prepare.py"))
        paths = locations(args)
        inspect(*paths, prep)
        if args.create:
            saved = os.umask(0o077)
            try:
                create(*paths, prep, args.port, args.engine_port)
            finally:
                os.umask(saved)
        else:
            print("僅完成離線預檢，未建置。確認上述路徑後，在相同命令加 --create。")
        return 0
    except (OSError, ValueError, KeyError, SyntaxError, RuntimeError) as exc:
        print(f"未完成。{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.exit(main())
