#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2027 820m-alt and contributors
"""从 MAGI-2 Preview Stream 06 生成多机位首帧或同图运镜的可编辑工作流。仅写新目录。"""
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
import math
import os
from pathlib import Path
import re
import struct
import sys
import tempfile
import uuid
import zlib

HERE = Path(__file__).resolve().parent
BASE = "06-snow-five"
BUILTINS = {"snowline.png", "tea.png", "boat.png"}
MAX_SEED = 2**53 - 1
MAX_IMAGE = 16 << 20
MOVES = (
    ("全景", "镜头保持平稳，保留首帧构图，展示主体轮廓和周围环境。"),
    ("推进", "镜头从首帧开始缓慢向前推进，逐渐突出主体的细节，最后停稳。"),
    ("横移", "镜头从首帧开始缓慢向右平移，主体保持在画面中，背景产生轻微视差。"),
    ("拉远", "镜头从首帧开始缓慢后退，带出周围环境，末尾保持稳定。"),
)
NODES = {
    "1": "UNETLoader", "2": "MAGI2TextEncode", "4": "EmptyMAGI2Latent",
    "5": "StudioPreviewEight", "8": "RandomNoise", "9": "SamplerCustomAdvanced",
    "10": "VAELoader", "11": "VAEDecode", "12": "MAGI2AudioDecode",
    "13": "CreateVideo", "14": "SaveVideo", "21": "LoadImage",
}


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def studio_path(chosen=None):
    candidates = [Path(chosen)] if chosen else [
        HERE.parent.parent / "source/magi2-studio", Path.cwd() / "source/magi2-studio", Path.cwd(),
    ]
    for root in candidates:
        folder = root / "examples/stream"
        if all((folder / f"{BASE}.{kind}.json").is_file() for kind in ("ui", "api", "studio")):
            return root.resolve(strict=True)
    raise ValueError("找不到 Stream 的 06 三份模板，请用 --studio 指定含 examples/stream 的 Studio 目录")


def templates(studio):
    # Only parse JSON. Do not import or execute anything from the requested installation.
    graphs = {}
    for kind in ("ui", "api", "studio"):
        file = studio / "examples/stream" / f"{BASE}.{kind}.json"
        check(not file.is_symlink() and file.stat().st_size <= 1 << 20, "模板路径或大小异常")
        graphs[kind] = json.loads(file.read_bytes())
    ui, api = graphs["ui"], graphs["api"]["prompt"]
    nodes = {str(n["id"]): n for n in ui["nodes"]}
    check(len(nodes) == len(ui["nodes"]) and
          {k: n["type"] for k, n in nodes.items()} == NODES ==
          {k: n["class_type"] for k, n in api.items()}, "模板节点与 Stream 06 不符")
    check(ui["extra"]["studio"]["edition"] == "stream" and
          all(n["mode"] == 0 for n in nodes.values()), "需要原版 Stream 06 画布")
    edges = {}
    for link, src, port, dst, slot, _ in ui["links"]:
        inlet = nodes[str(dst)]["inputs"][slot]
        check(link == inlet["link"] and link in nodes[str(src)]["outputs"][port]["links"],
              "画布连线损坏")
        edges[str(dst), inlet["name"]] = [str(src), port]
    api_edges = {(k, field): v for k, node in api.items()
                 for field, v in node["inputs"].items() if isinstance(v, list)}
    check(edges == api_edges and len(edges) == len(ui["links"]) == 16
          and edges["2", "image"] == ["21", 0] and edges["13", "fps"] == ["4", 1]
          and [edges["9", k] for k in ("guider", "sampler", "sigmas")] == [["5", i] for i in range(3)],
          "画布与 API 连线不一致")
    check(nodes["2"]["widgets_values"][2] == api["2"]["inputs"]["text_encoder"] ==
          "text_encoders/qwen3.5-27b-magi2-preview-nvfp4.safetensors", "需要配套的 27B 编码器")
    return graphs


def png(path, target_width):
    """Validate PNG chunk framing, CRCs and Studio size constraints, without re-encoding."""
    check(path.is_file() and not path.is_symlink() and path.suffix.lower() == ".png",
          "请提供本机静态 PNG 文件，不能使用软链接")
    check(path.stat().st_size <= MAX_IMAGE, "首帧超过 16 MiB")
    data = path.read_bytes()
    check(data.startswith(b"\x89PNG\r\n\x1a\n"), "PNG 签名无效")
    pos, pixels, ended = 8, 0, False
    while pos + 12 <= len(data):
        length, tag = struct.unpack_from(">I4s", data, pos)
        end = pos + 8 + length
        check(end + 4 <= len(data) and zlib.crc32(data[pos + 4:end]) == struct.unpack_from(">I", data, end)[0],
              "PNG 文件截断或校验失败")
        check(tag not in (b"acTL", b"fcTL", b"fdAT"), "不支持动画 PNG，请提取静态帧")
        if pos == 8:
            check(tag == b"IHDR" and length == 13, "缺少 PNG 图像头")
            w, h = struct.unpack_from(">II", data, pos + 8)
            check(min(w, h) >= 16 and max(w, h) <= 8192 and w * h <= 16_000_000,
                  "首帧尺寸超出 Studio 限制")
            check(min(w, h) * target_width >= 32 * max(w, h), "首帧比例过窄，请先裁剪")
        else:
            check(tag != b"IHDR", "重复的 PNG 图像头")
        if tag == b"IDAT":
            pixels += length
        pos = end + 4
        if tag == b"IEND":
            ended = length == 0
            break
    check(ended and pixels and pos == len(data), "PNG 缺少图像数据或结束标记")
    return data


def images(paths, studio, input_dir, target_width):
    if input_dir is not None:
        check(input_dir.is_dir() and not input_dir.is_symlink(), "--input-dir 需指向已存在的本机输入目录")
    items = [Path(p) for p in (paths or ["snowline.png"])]
    if len(items) == 1 and not items[0].is_symlink() and items[0].is_dir():
        items = sorted((p for p in items[0].iterdir() if p.suffix.lower() == ".png"),
                       key=lambda p: (p.name.casefold(), p.name))
    check(1 <= len(items) <= 4, "请指定 1 至 4 张静态 PNG，目录按文件名排序")
    result = []
    for item in items:
        bare = len(item.parts) == 1
        known = bool(bare and re.fullmatch(r"(?:[a-f0-9]{32}|snowline|boat|tea)\.png", item.name))
        if bare and input_dir is not None and os.path.lexists(input_dir / item):
            path = input_dir / item
        elif bare and item.name in BUILTINS:
            path = studio / "frontend/dist" / item
            if not path.exists():
                path = studio / "frontend/public" / item
        else:
            path = item
        data = png(path, target_width)
        digest = hashlib.sha256(data).hexdigest()
        name = item.name if known else digest[:32] + ".png"
        if input_dir is not None and os.path.lexists(input_dir / name):
            other = input_dir / name
            check(not other.is_symlink() and other.is_file() and other.stat().st_size == len(data)
                  and other.read_bytes() == data, "工作区存在同名异内容首帧，请勿覆盖")
        result.append((name, digest, data))
    return result


def render(base, row, prompt, draft):
    graphs = deepcopy(base)
    ui, api, job = graphs["ui"], graphs["api"]["prompt"], graphs["studio"]["request"]
    widgets = {n["id"]: n["widgets_values"] for n in ui["nodes"]}
    w, h, seed = row["width"], row["height"], row["seed"]
    image, seconds = row["image"], row["target_seconds"]
    prefix = "PreviewStudio/" + row["stem"]
    job.update(prompt=prompt, image=image, name=row["title"], steps=8, seed=seed,
               seconds=seconds, preset="draft" if draft else "standard", aspect="wide",
               guidance_video=1.0, guidance_audio=1.0, story=None, negative="")
    api["2"]["inputs"].update(text=prompt, width=w, height=h)
    api["4"]["inputs"].update(width=w, height=h, batch_size=1, seconds=seconds)
    api["8"]["inputs"]["noise_seed"] = seed
    api["21"]["inputs"]["image"] = image
    api["14"]["inputs"]["filename_prefix"] = prefix
    widgets[2][0] = prompt
    widgets[2][3:5] = [w, h]
    widgets[4][:] = [w, h, 1, seconds]
    widgets[8][:] = [seed, "fixed"]
    widgets[21][0] = image
    widgets[14][0] = prefix
    ui["extra"]["studio"]["name"] = row["title"]
    ui["id"] = str(uuid.uuid5(uuid.NAMESPACE_URL, json.dumps(api, sort_keys=True)))
    return graphs


def write(path, data):
    with path.open("x", encoding="utf-8") as dest:
        json.dump(data, dest, ensure_ascii=False, indent=2, allow_nan=False)
        dest.write("\n")


def generate(args):
    out = args.out.expanduser().absolute()
    check(out.name not in ("", ".", "..") and out.parent.is_dir() and not os.path.lexists(out),
          "--out 必须是现有父目录下的新目录")
    studio = studio_path(args.studio)
    base = templates(studio)
    w, h = (480, 272) if args.draft else (896, 512)
    seconds = args.seconds if args.seconds is not None else (2.0 if args.draft else 5.0)
    check(math.isfinite(seconds) and 1 <= seconds <= 10 and seconds * 2 == int(seconds * 2),
          "目标时长为 1 到 10 秒，步长 0.5 秒")
    frames = images(args.images, studio, args.input_dir, w)
    prompts = args.prompts
    count = len(frames) if len(frames) > 1 else len(prompts) if prompts else len(MOVES)
    check(1 <= count <= 4 and (not prompts or len(prompts) == count),
          "单图可配 1 至 4 条提示，多图须每图一条或全部使用预设")
    check(0 <= args.seed <= MAX_SEED - count + 1, "连续种子超出安全范围")
    subject = args.subject.strip()
    check(subject and len(subject) <= 500, "主体须为 1 至 500 字")
    entries = []
    with tempfile.TemporaryDirectory(prefix=".angles-", dir=out.parent) as tmp:
        stage = Path(tmp) / "result"
        assets = stage / "input"
        assets.mkdir(parents=True)
        for i in range(count):
            name, digest, data = frames[0 if len(frames) == 1 else i]
            target = assets / name
            if not target.exists():
                with target.open("xb") as dest:
                    dest.write(data)
            else:
                check(target.read_bytes() == data, "首帧文件名冲突")
            title, camera = MOVES[i]
            if prompts:
                prompt = prompts[i].strip()
                title = "自定义"
            else:
                prompt = (f"以首帧中的{subject}为主体，保持原有外观、色彩与光照。{camera}"
                          "动作轻微自然，保持单一连续镜头。仅保留环境声，无人声、无旁白、无配乐。")
            check(prompt and len(prompt) <= 5000 and "\x00" not in prompt, "每镜提示词须为 1 至 5000 字")
            stem = f"angle-{i+1:02d}"
            row = dict(stem=stem, title=f"镜头 {i+1:02d} · {title}", image=name, image_sha256=digest,
                       seed=args.seed+i, width=w, height=h, target_seconds=seconds)
            for kind, graph in render(base, row, prompt, args.draft).items():
                write(stage / f"{stem}.{kind}.json", graph)
            entries.append(row)
        index = dict(edition="stream", base_steps=8, fps=12.5, submitted=False,
                     unique_images=len({r["image_sha256"] for r in entries}), shots=entries,
                     note="每镜独立使用一张首帧。运镜提示不保证还原未拍摄的视角，结果需人工复核。")
        write(stage / "index.json", index)
        check(not os.path.lexists(out), "输出目录已出现，请换新名称")
        stage.rename(out)
    return index


def parse(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--studio", type=Path, help="本机 Studio 代码目录，包含 examples/stream")
    parser.add_argument("--out", type=Path, required=True, help="新建的输出目录")
    parser.add_argument("--images", nargs="+", help="1–4 张 PNG 或一个 PNG 目录；默认 snowline.png，也可用 tea.png、boat.png")
    parser.add_argument("--input-dir", type=Path, help="只读查找已有 Studio 首帧的目录")
    parser.add_argument("--subject", default="主要对象", help="用于默认中文运镜提示的主体描述")
    parser.add_argument("--prompts", nargs="+", help="按顺序提供完整提示词，覆盖默认文案和主体描述")
    parser.add_argument("--seed", type=int, default=3160, help="首镜种子，后续每镜递增 1")
    parser.add_argument("--seconds", type=float, help="每镜目标时长，标准默认 5 秒，草稿默认 2 秒")
    parser.add_argument("--draft", action="store_true", help="改用 480×272，默认 896×512")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse(argv)
    try:
        index = generate(args)
    except (OSError, KeyError, IndexError, TypeError, ValueError) as exc:
        print(f"未生成工作流。{exc}", file=sys.stderr)
        return 1
    for row in index["shots"]:
        print(row["stem"], row["image"], f"{row['width']}×{row['height']}",
              f"{row['target_seconds']:g}s", f"seed={row['seed']}")
    print(index["note"])
    print("仅生成工作流，未排队。将 input 内所需 PNG 放入目标工作区，切勿覆盖同名文件。")
    print("首帧按原字节复制，可能带有个人元数据。分享前请检查。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
