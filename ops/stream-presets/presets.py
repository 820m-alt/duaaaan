#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""從本地 MAGI-2 Preview Stream 工程產生三種工作流。只寫新檔，不提交渲染。"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import runpy
import shutil
import sys
import tempfile
import uuid

HERE = Path(__file__).resolve().parent
TEMPLATES = {"quick": "06-snow-five", "wide": "06-snow-five", "rain": "07-rain-five",
             "tall": "03-portrait", "story": "06-snow-five"}
STORY = ("天剛亮，低機位順著雪林小徑向右移動，一隻赤狐在畫面左側緩步向右。"
         "一根覆雪的松枝從前景掠過，赤狐停在雪地腳印旁，耳朵微微轉動。"
         "鏡頭停穩，赤狐望向畫面右側，鼻尖冒出一小團白霧。"
         "環境聲：僅有細碎的踩雪聲和遠處的松濤，沒有對話、旁白或配樂。")


def check(condition, why):
    if not condition:
        raise ValueError(why)


def studio_path(chosen=None):
    if chosen:
        paths = [chosen]
    else:
        paths = [HERE.parent.parent / "source/magi2-studio",
                 Path.cwd() / "source/magi2-studio", Path.cwd()]
    for path in paths:
        if (path/"backend/graph.py").is_file() and (path/"examples/stream/06-snow-five.studio.json").is_file():
            return path.resolve(strict=True)
    raise ValueError("找不到包含 06 首幀範例的 Studio，請用 --studio 指定本機可信的 Studio 程式目錄。")


def activate(studio):
    sys.path.insert(0, str(studio))
    from backend import graph, editor, prompt_director
    check(all(Path(m.__file__).resolve().parent == studio/"backend" for m in (graph, editor, prompt_director)),
          "同一程序不能混用多個 Studio 版本")
    return graph, editor, prompt_director


def png(frame):
    from PIL import Image, ImageOps
    check(frame.is_file() and not frame.is_symlink() and frame.stat().st_size <= 16 << 20,
          "請指定不超過 16 MiB 的本機靜態圖，不能使用軟連結")
    with Image.open(frame, formats=("PNG", "JPEG", "WEBP")) as im:
        check(min(im.size) >= 16 and max(im.size) <= 8192 and im.width * im.height <= 16_000_000
              and not getattr(im, "is_animated", False), "圖片須符合 Studio 靜態首幀規格")
        clean = ImageOps.exif_transpose(im).convert("RGB")
        clean.info.clear()
        encoded = io.BytesIO()
        clean.save(encoded, format="PNG")
        return encoded.getvalue(), clean.size


def last_frame(studio, movie, dest):
    # Reuse the repository's ffprobe + ffmpeg exact decoded-pixel comparison.
    for tool in (HERE.parent/"shot-lanes/assemble.py", studio.parent.parent/"ops/shot-lanes/assemble.py"):
        if tool.is_file():
            return runpy.run_path(str(tool))["tail_only"](movie, dest)
    raise ValueError("缺少 ops/shot-lanes/assemble.py。亦可另取尾幀後用 --first-frame。")


def rendered(name, job, modules):
    graph, editor, _ = modules
    recipe = graph.Submission(request=job).model_dump(mode="json")
    prompt = graph.graph(job, "preset", "stream")
    prompt["14"]["inputs"]["filename_prefix"] = "PreviewStudio/" + name
    ui = editor.editable(job, prompt, "stream")
    # Keep the template's entire widget and link contract; assign a stable canvas ID.
    ui["id"] = str(uuid.uuid5(uuid.NAMESPACE_URL, json.dumps(prompt, sort_keys=True)))
    return {"studio": recipe, "api": {"prompt": prompt}, "ui": ui}


def cases(args, studio, modules, custom):
    graph, _, director = modules
    selected = list(TEMPLATES) if args.preset == "kit" else [args.preset]
    for key in selected:
        source = studio / "examples/stream" / (TEMPLATES.get(key, "06-snow-five") + ".studio.json")
        if key == "rain" and not source.is_file():
            if args.preset == "kit":
                continue
            raise ValueError("此版缺少 07 紙舟範例，請使用當前倉庫")
        original = graph.Submission.model_validate_json(source.read_bytes()).request
        data = original.model_dump()
        data.update(steps=8, guidance_audio=1.0, guidance_video=1.0, negative="", story=None)
        if key == "quick":
            data.update(name="雪林赤狐 · 兩秒構圖", preset="draft", seconds=2.0)
        elif key == "tall":
            data.update(name="茶湯 · 直幅五秒", seconds=5.0)
        elif key == "story":
            data.update(name="雪林赤狐 · 三段動作", prompt=STORY)
        elif key == "next":
            data.update(name="尾幀接鏡", aspect=custom[1])
        if custom:
            data.update(image=custom[0])
            if key != "next":
                data.update(name="自訂首幀")
            if key in ("quick", "wide"):
                data.update(aspect=custom[1])
        if args.prompt is not None:
            data["prompt"] = args.prompt
        if args.seconds is not None:
            data["seconds"] = args.seconds
        if args.aspect:
            data["aspect"] = args.aspect
        if custom:
            check(custom[1] == data["aspect"], "原圖方向與畫幅不一致，請保留原畫幅或先裁剪")
            check(min(custom[2]) * (480 if data["preset"] == "draft" else 896) >= 32 * max(custom[2]),
                  "圖片比例過窄，無法作為此預設的首幀")
        warning = ""
        if key == "story" or args.story:
            draft = director.direct(data["prompt"], data["seconds"], image=True, action="local")
            data["story"] = draft["story"]
            warning = draft["warning"]
        seed = original.seed if args.seed is None else args.seed
        for variant in range(args.variants):
            data["seed"] = seed + (args.shot - 1) * 4 + variant
            title = data["name"]
            if args.shot > 1 or args.variants > 1:
                title += f" · 鏡{args.shot:02d} 版{variant+1}"
            name = f"{key}-s{args.shot:02d}-v{variant+1}"
            yield name, graph.Job.model_validate(dict(data, name=title)), warning


def write_file(path, obj):
    with path.open("x", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")


def publish_input(root, name, data):
    """Only an explicit input directory may receive one newly named, normalized PNG."""
    check(root.name == "input" and root.is_dir() and not root.is_symlink(),
          "--input-dir 需為已存在的 Studio 或 ComfyUI input 目錄")
    target = root / name
    if target.exists() or target.is_symlink():
        check(not target.is_symlink() and target.is_file() and target.stat().st_size == len(data)
              and target.read_bytes() == data, "input 內有同名但不同的檔案，未覆寫")
        return
    with tempfile.TemporaryDirectory(dir=root, prefix=".frame-") as tmp:
        new = Path(tmp) / name
        new.write_bytes(data)
        os.link(new, target)


def generate(args):
    studio = studio_path(args.studio)
    modules = activate(studio)
    out = args.out.expanduser().absolute()
    if args.input_dir:
        check(args.input_dir.name == "input" and args.input_dir.is_dir() and not args.input_dir.is_symlink(),
              "--input-dir 需為已存在的 Studio 或 ComfyUI input 目錄")
    check(out.name not in ("", ".", "..") and out.parent.is_dir(), "請使用已存在的父目錄")
    check(not os.path.lexists(out), "輸出目錄已存在，請選擇新名稱")
    rows, custom, tail_report = [], None, None
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".stream-presets-") as temp:
        stage = Path(temp)/"result"
        frames = stage/"input"
        frames.mkdir(parents=True)
        if args.tail or args.first_frame:
            original = args.first_frame
            if args.tail:
                original = Path(temp)/"end.png"
                tail_report = last_frame(studio, args.tail, original)
            pixels, size = png(original)
            image = hashlib.sha256(pixels).hexdigest()[:32]+".png"
            (frames/image).write_bytes(pixels)
            custom = (image, "tall" if size[1] > size[0] else "wide", size)
        for name, job, warning in cases(args, studio, modules, custom):
            if not custom:
                check(job.image in {"snowline.png", "tea.png", "boat.png"}, "內置首幀名稱不合法")
                if not (frames/job.image).exists():
                    shutil.copyfile(studio/"frontend/dist"/job.image, frames/job.image)
            for kind, data in rendered(name, job, modules).items():
                write_file(stage/f"{name}.{kind}.json", data)
            rows.append(dict(stem=name, title=job.name, image=job.image, width=job.base_size()[0],
                             height=job.base_size()[1], target_seconds=job.seconds, seed=job.seed,
                             story=bool(job.story), warning=warning))
        manifest = dict(edition="stream", base_steps=8, fps=12.5, submitted=False, shots=rows)
        if tail_report:
            manifest.update(tail=dict(source_frames=tail_report["source_frames"],
                                      rgb_identical=tail_report["rgb_identical"]))
        write_file(stage/"index.json", manifest)
        check(not os.path.lexists(out), "輸出目錄已出現，已停止")
        stage.rename(out)
    if args.input_dir:
        publish_input(args.input_dir, custom[0], pixels)
    return manifest


def parse(argv=None):
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("--studio", type=Path, help="可信的 Studio 根目錄")
    p.add_argument("--out", type=Path, required=True, help="新的輸出目錄")
    p.add_argument("--preset", choices=("kit", *TEMPLATES, "next"), help="預設 kit，影片尾幀自動選 next")
    image = p.add_mutually_exclusive_group()
    image.add_argument("--first-frame", type=Path, help="本機靜態 PNG / JPEG / WebP")
    image.add_argument("--tail", type=Path, help="從上一鏡本機 H.264 MP4 提取最後一幀")
    p.add_argument("--input-dir", type=Path, help="另將自訂 PNG 以不可覆寫方式存入指定的 input")
    p.add_argument("--prompt", help="替換單組動作描述，接鏡時必填")
    p.add_argument("--story", action="store_true", help="用 Studio 離線規則整理三段動作")
    p.add_argument("--aspect", choices=("wide","tall"))
    p.add_argument("--seconds", type=float, help="目標秒數 1 至 10，間隔 0.5")
    p.add_argument("--shot", type=int, default=1, help="鏡號 1 至 999，每鏡預留四個種子")
    p.add_argument("--variants", type=int, default=1, choices=range(1,5), help="生成幾個候選配方")
    p.add_argument("--seed", type=int, help="第一鏡的基準種子")
    args = p.parse_args(argv)
    args.preset = args.preset or ("next" if args.tail else "wide" if args.first_frame else "kit")
    if not 1 <= args.shot <= 999 or (args.seed is not None and args.seed < 0):
        p.error("鏡號須在 1 至 999，種子須為非負整數")
    if args.preset == "kit" and any((args.tail,args.first_frame,args.prompt is not None,args.story,
                                     args.aspect,args.seconds is not None)):
        p.error("自訂首幀、提示或時長時請指定單一預設")
    if args.preset == "next" and not (args.tail or args.first_frame):
        p.error("接鏡需要上一鏡影片或尾幀")
    if (args.first_frame or args.tail) and not (args.prompt or "").strip():
        p.error("自訂首幀或續接需要寫出下一段動作")
    if args.input_dir and not (args.first_frame or args.tail):
        p.error("只為外部首幀提供 --input-dir")
    return args


def main(argv=None):
    try:
        args = parse(argv)
        result = generate(args)
    except (OSError, ValueError, ImportError, KeyError, RuntimeError, SyntaxError) as exc:
        print(f"未完成。{exc}", file=sys.stderr)
        return 1
    for item in result["shots"]:
        print(item["stem"], item["title"], f"{item['width']}×{item['height']}",
              f"{item['target_seconds']:g}s", f"seed={item['seed']}")
        if item["warning"]:
            print(item["warning"], file=sys.stderr)
    print("每組已生成 Studio 配方、原生畫布與 API 工作流。尚未提交推理。")
    return 0


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.exit(main())
