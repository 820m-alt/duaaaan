"""Pinned downloads or local verification. Only the named public files are requested."""

import argparse
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODELS = Path(os.getenv("INT8_HOME", ROOT / "runtime")) / "models"
TIERS = ("text", "image", "refiner")


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as file:
        while b := file.read(2**22):
            h.update(b)
    return h.hexdigest()


def items(tier):
    return [
        f
        for f in json.loads((ROOT / "models-int8.json").read_text())
        if TIERS.index(f["tier"]) <= TIERS.index(tier)
    ]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("operation", choices=["plan", "fetch", "verify"])
    p.add_argument("tier", nargs="?", default="text", choices=TIERS)
    args = p.parse_args()
    entries = items(args.tier)
    missing = 0
    for e in entries:
        dest = MODELS / e["path"]
        ok = dest.is_file() and dest.stat().st_size == e["bytes"]
        print(("大小匹配" if ok else "缺少或大小不符"), e["path"])
        if not ok:
            missing += e["bytes"]
    total = sum(e["bytes"] for e in entries)
    print(
        f"{len(entries)} 个文件 · {total} 字节 · {total / 10**9:.2f} GB · 缺少 {missing / 10**9:.2f} GB"
    )
    if args.operation == "plan":
        return
    if args.operation == "fetch":
        import fcntl

        from huggingface_hub import hf_hub_download

        MODELS.mkdir(parents=True, exist_ok=True)
        lock = (MODELS / ".int8-fetch.lock").open("a")
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        partial = MODELS / ".int8-fetch"
        partial.mkdir(exist_ok=True)
        if (
            shutil.disk_usage(MODELS).free
            + sum(
                f.stat().st_blocks * 512
                for f in partial.rglob("*.incomplete")
                if f.is_file()
            )
            < missing + 3 * 2**30
        ):
            sys.exit("可用空间不足，至少另留 3 GiB 校验与缓存余量。")
    for e in entries:
        dest = MODELS / e["path"]
        source = dest
        if not dest.exists() and args.operation == "fetch":
            location = partial / e["repo"].replace("/", "--")
            print("下载", e["path"], flush=True)
            source = Path(
                hf_hub_download(
                    repo_id=e["repo"],
                    revision=e["revision"],
                    filename=e["file"],
                    local_dir=str(location),
                    token=False,
                )
            )
        if (
            not source.is_file()
            or source.stat().st_size != e["bytes"]
            or sha(source) != e["sha256"]
        ):
            sys.exit(f"缺少文件或 SHA-256 不符，未覆盖文件。请检查 {source}")
        if source != dest:
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.exists() or dest.is_symlink():
                sys.exit(f"拒绝覆盖 {dest}")
            source.rename(dest)
        print("SHA-256 OK", e["path"], flush=True)
    index = next(
        MODELS / i["path"] for i in entries if i["path"].endswith(".index.json")
    )
    mapping = json.loads(index.read_text())["weight_map"]
    expected = {
        Path(i["path"]).name for i in entries if "-of-00003.safetensors" in i["path"]
    }
    if len(mapping) != 2695 or set(mapping.values()) != expected:
        sys.exit("分片索引与清单不一致")
    print("清单与索引校验完成")


if __name__ == "__main__":
    main()
