#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""僅將本版六份 Stream 畫布和四張首幀裝入指定的既有 MAGI_HOME。"""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import stat
import sys

CANVASES = Path("comfy/default/workflows/Stream Presets")
IMAGES = Path("input")
# No output path, executable code or other input is taken from a JSON document.
FILES = {
    "demo/input/boat.png": "6d1d3aac8fc5c095770d5fd69679f5ec2d7c5053e59172eb8833434b09233b88",
    "demo/input/snowline.png": "489cd3f386a01464999381e9ee3afd345356ef04a9e7d89ee430a6215a84e5b8",
    "demo/input/tea.png": "7282a2b2edaae37756f958c57ae447b877f9215aafd3f7a04e4755edcce18c7f",
    "follow/input/5fc47314203abd614aeef19884377c8f.png": "5fc47314203abd614aeef19884377c8f550ff26cc26887b05092dfd0962813ec",
    "demo/quick-s01-v1.ui.json": "39c2ec3b807be4e42bfe1b760433b08abf96f3655991fd2fef8631a16f084ed6",
    "demo/wide-s01-v1.ui.json": "3b4f62706b29c2a2c402628ae615844d5b953bb867b851086b9c61dd813a7ac5",
    "demo/rain-s01-v1.ui.json": "6370e03e321beb4f2ef3c26133236eccebc135f3078eefbc71321b7ab187de7a",
    "demo/tall-s01-v1.ui.json": "808da1f4fc7e0c8e64fb94d9aab36c2b7e17961853df95ea15b2792595722a4b",
    "demo/story-s01-v1.ui.json": "7730ca7d3b49a49796377ef912c0f547419a8f9c93c2cb29c5651bee2a360a18",
    "follow/next-s02-v1.ui.json": "2ab85f201f9fbeb6340a740bac0773ae06ad77fa9265032811420892ac629118",
}


def directory(path, *, missing_ok=False):
    for d in (*reversed(path.parents), path):
        if d.is_symlink() or (d.exists() and not d.is_dir()):
            raise ValueError(f"不是安全的實體目錄 {d}")
    if not missing_ok and not path.is_dir():
        raise ValueError(f"請指定已存在的目錄 {path}")


def verified(path, digest):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_size > (4 << 20):
        raise ValueError(f"拒絕連結、特殊檔或異常大小 {path}")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as f:
        if not os.path.samestat(info, os.fstat(fd)):
            raise ValueError(f"核查時檔案已變動 {path}")
        data = f.read((4 << 20) + 1)
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"來源版本不符或目的地同名衝突，請保留原檔並檢查 {path}")
    return data


def install(home, pack, dry_run=False):
    home, pack = (p.expanduser().absolute() for p in (home, pack))
    for p in (home, pack):
        if p == p.parent or ".." in p.parts:
            raise ValueError("請明確指定工作區與預設包目錄，勿用根目錄或上層跳轉")
        directory(p)
    if home == pack or any(home.is_relative_to(pack/d) for d in ("demo", "follow")):
        raise ValueError("請將工作區與預設來源分開")
    for sub in (CANVASES, IMAGES):
        if pack.is_relative_to(home/sub):
            raise ValueError("預設包不可在目的目錄內")
        directory(home/sub, missing_ok=True)

    # Check the complete set before creating directories or files.
    pending = {}
    for name, digest in FILES.items():
        src = pack/name
        directory(src.parent)
        data = verified(src, digest)
        dest = home/(IMAGES if src.suffix == ".png" else CANVASES)/src.name
        if os.path.lexists(dest):
            verified(dest, digest)
        else:
            pending[dest] = data

    if not dry_run:
        made = []
        try:
            for dest, data in pending.items():
                directory(dest.parent, missing_ok=True)
                dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                directory(dest.parent)
                with dest.open("xb") as out:
                    made.append((dest, os.fstat(out.fileno())))
                    out.write(data)
        except BaseException:
            for path, own in reversed(made):
                try:
                    if os.path.samestat(path.lstat(), own):
                        path.unlink()
                except OSError:
                    pass
            raise
    return [p.relative_to(home) for p in pending]


def supplied(value):
    if not value.strip():
        raise argparse.ArgumentTypeError("請指定目錄，不接受空字串")
    return Path(value)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--home", type=supplied, required=True, help="既有 MAGI_HOME，勿填 Studio 程式目錄")
    parser.add_argument("--pack", type=supplied, required=True, help="含 demo 和 follow 的預設包根目錄")
    parser.add_argument("--dry-run", action="store_true", help="只檢查，不寫入")
    args = parser.parse_args(argv)
    try:
        added = install(args.home, args.pack, args.dry_run)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"未完成。{exc}", file=sys.stderr)
        return 2
    for item in added:
        print(item)
    print("預計新增" if args.dry_run else "已新增", len(added), "件，既有相同", len(FILES)-len(added), "件。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
