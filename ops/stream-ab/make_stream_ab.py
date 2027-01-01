#!/usr/bin/env python3
"""離線建立 Stream 01 的 VAE 解碼對照圖。此工具不啟動引擎、不提交任務。"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import stat
import sys

SOURCE = Path("examples/stream/01-text-draft.api.json")
SHA256 = "066f67bbfec81621e52d2df36b7f02fe97e06f6df8bd6572d18e3868dcb0d2c5"
DEST = "PreviewStudio/AB"
CHECKS = {
    "9": ("SamplerCustomAdvanced", dict(noise=["8", 0], guider=["5", 0],
        sampler=["5", 1], sigmas=["5", 2], latent_image=["4", 0])),
    "10": ("VAELoader", dict(vae_name="wan2.2_vae.safetensors")),
    "11": ("VAEDecode", dict(samples=["9", 0], vae=["10", 0])),
    "13": ("CreateVideo", dict(images=["11", 0], audio=["12", 0], fps=["4", 1], codec="none")),
    "14": ("SaveVideo", {"video": ["13", 0], "filename_prefix": "PreviewStudio/01-text-draft",
                         "format": "mp4", "format.codec": "auto"}),
}


def read_template():
    for rel in (SOURCE, Path("source/magi2-studio") / SOURCE):
        if any(p.is_symlink() for p in (rel, *rel.parents)):
            raise ValueError("拒絕透過軟連結讀取範例")
        if rel.exists():
            info = rel.stat()
            if not stat.S_ISREG(info.st_mode) or info.st_size > 65536:
                raise ValueError("範例類型或大小異常")
            return rel.read_bytes()
    raise ValueError("請在 Studio 或交接倉庫根目錄執行，缺少 Stream 01 範例")


def build(raw, frame=12):
    if sha256(raw).hexdigest() != SHA256:
        raise ValueError("Stream 01 原件的 SHA-256 不符，拒絕改圖")
    if frame is not None and (type(frame) is not int or not 0 <= frame <= 24):
        raise ValueError("只允許零起算第 0 至 24 幀")
    graph = json.loads(raw)["prompt"]
    for key, (kind, inputs) in CHECKS.items():
        if graph.get(key) != {"class_type": kind, "inputs": inputs}:
            raise ValueError(f"原始節點 {key} 或接線不符")
    # Both decoders consume sampler output 0 directly. ImageFromBatch belongs
    # downstream of VAEDecode so temporal VAE context is the same on both sides.
    graph["31"] = {"class_type": "VAEComputeDtype", "inputs": {"vae": ["10", 0], "dtype": "fp32"}}
    graph["32"] = {"class_type": "VAEDecode", "inputs": {"samples": ["9", 0], "vae": ["31", 0]}}
    variant = "all" if frame is None else f"f{frame:02d}"
    graph["14"]["inputs"]["filename_prefix"] = f"{DEST}/A-video-{variant}"
    for decode, pick, save, label in (
        ("11", "33", "35", "A-default"), ("32", "34", "36", "B-fp32")
    ):
        src = [decode, 0]
        if frame is not None:
            graph[pick] = {"class_type": "ImageFromBatch", "inputs": {
                "image": src, "batch_index": frame, "length": 1}}
            src = [pick, 0]
        graph[save] = {"class_type": "SaveImage", "inputs": {
            "images": src, "filename_prefix": f"{DEST}/{label}-{variant}"}}
    return {"prompt": graph}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--frame", type=int, choices=range(25), default=12, metavar="0..24",
                       help="只存一對對照 PNG，預設 12，即第 13 幀")
    group.add_argument("--all-frames", action="store_true", help="對照全部 25 幀，合計 50 張 PNG")
    args = p.parse_args(argv)
    frame = None if args.all_frames else args.frame
    suffix = "all" if frame is None else f"f{frame:02d}"
    target = Path(f"stream-01-vae-ab-{suffix}.api.json")
    try:
        data = json.dumps(build(read_template(), frame), ensure_ascii=False, indent=2) + "\n"
        with target.open("x", encoding="utf-8") as out:
            out.write(data)
    except FileExistsError:
        print("同名檔案已存在，未覆寫。", file=sys.stderr)
        return 2
    except (OSError, ValueError) as exc:
        print(f"未產生工作流。{exc}", file=sys.stderr)
        return 1
    print(f"已產生 {target}，未提交 GPU 任務。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
