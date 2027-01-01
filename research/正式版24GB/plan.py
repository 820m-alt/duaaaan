#!/usr/bin/env python3
"""MAGI-2 482B personal-workspace preparation. No network, installation or inference.

No third-party runtime, original workflow, checkpoint or license acceptance is bundled.
The build operation reads two templates from an independently obtained, licensed checkout.
"""

from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import json
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
DB = json.loads((BASE / "sources.json").read_text(encoding="utf-8"))
PROFILES = DB["profiles"]
SIZES = {"540p": (896, 512), "720p": (1280, 720)}
DEFAULT_PROMPT = "一把黄色雨伞下，蓝色纸船沿石板路的浅水慢慢漂动。镜头贴近水面平稳跟随。雨点敲打伞面，远处传来两声鸟鸣，全程没有音乐和旁白。"
LOCAL_NOTE = (
    "仅限已获得相应许可的本地使用。工具不联网，不会下载、同意条款、启动服务或提交推理。"
)


def fingerprint(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def records(profile):
    config = PROFILES[profile]
    entries = [r for key in config["groups"] for r in DB["groups"][key]]
    if (
        len({r["path"] for r in entries}) != len(entries)
        or sum(r["bytes"] for r in entries) != config["bytes"]
    ):
        raise ValueError("来源清单重复或总字节数不符")
    return entries


def model_url(record):
    return "https://huggingface.co/{repo}/resolve/{revision}/{file}".format(**record)


def print_catalog():
    print(LOCAL_NOTE)
    for name, cfg in PROFILES.items():
        print(
            f"{name:14} {cfg['bytes'] / 1e9:7.2f} GB  {cfg['bytes'] / 2**30:6.2f} GiB  {len(records(name)):2d} 个源文件  {cfg['evidence']}"
        )
    print(
        "以上仅计算文生视频所需的源文件。框架、缓存、可选首帧编码器和 TELA 音频转换副本另计。"
    )


def report_files(profile):
    for item in records(profile):
        print(item["path"], item["bytes"], item["sha256"], model_url(item), sep="\t")


def read_int(path):
    try:
        return int(Path(path).read_text().strip())
    except (ValueError, OSError):
        return None


def ram_info():
    try:
        values = {
            line.split(":")[0]: int(line.split()[1]) * 1024
            for line in Path("/proc/meminfo").read_text().splitlines()
            if line.startswith(("MemTotal:", "MemAvailable:"))
        }
    except (OSError, IndexError, ValueError):
        return None, None
    total, available = values.get("MemTotal"), values.get("MemAvailable")
    for cgroup in (Path("/sys/fs/cgroup"), Path("/sys/fs/cgroup/memory")):
        cap = read_int(cgroup / "memory.max") or read_int(
            cgroup / "memory.limit_in_bytes"
        )
        used = read_int(cgroup / "memory.current") or read_int(
            cgroup / "memory.usage_in_bytes"
        )
        if cap and total and cap < total:
            total = cap
            if available and used is not None:
                available = min(available, max(0, cap - used))
    return total, available


def check_gpu(profile, gpu_id):
    """Optional local read-only inspection of one selected NVIDIA GPU."""
    args = [
        "nvidia-smi",
        "-i",
        str(gpu_id),
        "--query-gpu=name,memory.total,memory.free,compute_cap,driver_version",
        "--format=csv,noheader,nounits",
    ]
    if gpu_id < 0:
        raise ValueError("GPU 编号必须为非负整数")
    run = subprocess.run(args, capture_output=True, text=True, timeout=10, check=True)
    rows = list(csv.reader(run.stdout.splitlines(), skipinitialspace=True))
    if len(rows) != 1 or len(rows[0]) != 5:
        raise ValueError("无法确定唯一 GPU 或读取计算能力")
    name, size, free, cc, driver = rows[0]
    sm = round(float(cc) * 10)
    print(
        f"GPU {gpu_id}  {name}  {int(size) / 1024:.2f} GiB  空闲 {int(free) / 1024:.2f} GiB  SM{sm}  驱动 {driver}"
    )
    issues = []
    if profile == "tela-nvfp4" and sm not in (120, 121):
        issues.append(
            "此 NVFP4 配置只按上游验证的 SM120 和 SM121 放行，RTX 3090 和 4090 请选其他配置"
        )
    if profile.startswith("tela-") and sm not in (86, 89, 90, 120, 121):
        issues.append("所选 TELA 文件的模型卡没有明确列出本机架构")
    if profile.startswith("mamad") and int(driver.split(".")[0]) < 580:
        issues.append("Mamad 2.9.7 要求 NVIDIA 驱动 580 或更新")
    if profile.startswith("turbo-") and int(size) < 12_000:
        issues.append("Alisson 节点作者建议目标显存至少 12 GB")
    if profile.startswith("mamad") and int(size) < 7_500:
        issues.append("Mamad 节点作者目标显存至少 8 GB")
    if sm < 80:
        issues.append("本指南没有该旧架构的支持依据")
    if int(size) < 23 * 1024:
        print(
            "提醒：显存少于本指南的 24 GB 目标，低显存测试数据需按具体型号和步数核对。"
        )
    for issue in issues:
        print("需核对", issue)
    return not issues


def check(profile, root, size_only=False, gpu_id=None):
    cfg = PROFILES[profile]
    root = Path(root).resolve()
    if not root.is_dir():
        raise ValueError("请指定已有的 models 目录")
    total, avail = ram_info()
    if total is not None and avail is not None:
        print(f"主存上限约 {total / 2**30:.1f} GiB，当前可用约 {avail / 2**30:.1f} GiB")
    gpu_ok = check_gpu(profile, gpu_id) if gpu_id is not None else True
    errors, missing_size = 0, 0
    for entry in records(profile):
        path = root / entry["path"]
        status = "大小一致" if size_only else "SHA-256 一致"
        if not path.is_file():
            missing_size += entry["bytes"]
            status = "缺少"
        elif path.stat().st_size != entry["bytes"]:
            status = "大小异常"
        elif not size_only and fingerprint(path) != entry["sha256"]:
            status = "摘要不符"
        if status in ("缺少", "大小异常", "摘要不符"):
            errors += 1
        print(status, entry["path"], flush=True)
    if cfg["engine"] == "tela":
        converted = root / "vae/ear_vae_44k.safetensors"
        if not converted.is_file() or converted.stat().st_size <= 8:
            print("缺少转换后的 EAR safetensors。请见 ear_convert.py。")
            errors += 1
        elif size_only:
            print("找到本地 EAR 转换副本，未核对摘要")
        else:
            from ear_convert import verify_converted

            verify_converted(converted)
            print("已核对本地 EAR 转换记录与文件摘要")
    space = shutil.disk_usage(root).free
    print(
        f"缺失源文件 {missing_size / 1e9:.2f} GB，当前文件系统空闲 {space / 1e9:.2f} GB。"
    )
    print(
        f"新建工作区建议预留约 {cfg['free_gb_target']} GB 模型及缓存空间，另计环境和视频输出。"
    )
    if missing_size > space:
        print(
            "警告：此文件系统的容量不足以容纳所有缺失源文件。若使用多个挂载点，请按实际位置分别核对。"
        )
    print(
        "仅检查了大小，未校验内容。"
        if size_only
        else f"待解决文件问题 {errors} 项。此检查不运行模型。"
    )
    return 0 if errors == 0 and gpu_ok else 1


def settings(raw):
    if not isinstance(raw, dict):
        raise TypeError("每条任务必须为一个 JSON 对象")
    extra = set(raw) - {"prompt", "seed", "seconds", "fps", "size", "portrait"}
    if extra:
        raise ValueError(f"不支持的任务参数 {sorted(extra)}")
    text = raw.get("prompt")
    if not isinstance(text, str) or not text.strip() or "\x00" in text:
        raise ValueError("提示词不能为空或含空字符")
    seed = raw.get("seed", 42)
    if type(seed) is not int or not 1 <= seed <= 2**32 - 1:
        raise ValueError("为保证各后端使用同一种子，请填写 1 至 4294967295 的整数")
    seconds, fps = raw.get("seconds", 5), raw.get("fps", 12.5)
    if (
        type(seconds) not in (float, int)
        or not 1 <= seconds <= 30
        or int(2 * seconds) != 2 * seconds
    ):
        raise ValueError("此文生预设使用 1 至 30 秒、间隔 0.5 秒")
    if type(fps) not in (float, int) or fps not in (12.5, 25):
        raise ValueError("仅提供 12.5 或 25 fps")
    size, portrait = raw.get("size", "540p"), raw.get("portrait", False)
    if not isinstance(size, str) or size not in SIZES or type(portrait) is not bool:
        raise ValueError("尺寸使用 540p 或 720p，portrait 是布尔值")
    w, h = SIZES[size][::-1] if portrait else SIZES[size]
    return {
        "prompt": text.strip(),
        "seed": seed,
        "seconds": float(seconds),
        "fps": float(fps),
        "size": size,
        "portrait": portrait,
        "width": w,
        "height": h,
    }


def read_templates(profile, node_dir):
    engine = PROFILES[profile]["engine"]
    if engine == "tela":
        raise ValueError("TELA 使用独立命令，请用 tela 子命令")
    desc = DB["engines"][engine]
    result = {}
    for mode in ("api", "ui"):
        path = Path(node_dir) / desc[mode]
        raw = path.read_bytes().replace(b"\r\n", b"\n")
        if hashlib.sha256(raw).hexdigest() != desc[mode + "_sha256"]:
            raise ValueError(
                f"{path.name} 与已核对版本不一致，请检查仓库版本 {desc['revision']}。原文件未更改。"
            )
        result[mode] = json.loads(raw)
    return result


def compose(profile, templates, job, label):
    cfg = PROFILES[profile]
    active = DB["groups"][cfg["groups"][0]][0]["file"]
    text_model = DB["groups"]["text27"][0]["file"]
    api, ui = copy.deepcopy(templates["api"]), copy.deepcopy(templates["ui"])
    widgets = {
        n["id"]: n["widgets_values"] for n in ui["nodes"] if "widgets_values" in n
    }
    w, h, seconds, fps = (job[k] for k in ("width", "height", "seconds", "fps"))
    prefix = f"video/MAGI-2/{label}"
    prompt, seed = job["prompt"], job["seed"]
    api["2"]["inputs"].update(text_encoder=text_model, prompt=prompt)
    widgets[2][:2] = [text_model, prompt]
    api["3"]["inputs"].update(width=w, height=h, seconds=seconds, fps=fps, batch_size=1)
    widgets[3][:4] = [w, h, seconds, fps]
    if cfg["engine"] == "mamad":
        api["1"]["inputs"].update(
            experts=active,
            trunk="auto",
            ram_gb=0,
            trunk_layers=-1,
            card_gb=-1.0,
            ssd_gb_s=0.0,
            read_ahead="auto",
            self_test=True,
            min_bits="auto",
            trunk_from_ssd="auto",
        )
        widgets[1][0] = active
        api["5"]["inputs"].update(
            seed=seed,
            steps=16,
            sampler_name="euler",
            scheduler="simple",
            denoise=1.0,
            quality="balanced",
        )
        widgets[5][:7] = [seed, "fixed", 16, "euler", "simple", 1.0, "balanced"]
        # Keep the full Wan decoder on all cards for this comparison.
        api["7"]["inputs"]["decoding"] = "same as before"
        widgets[7][4] = "same as before"
        image, video, output = 7, 8, 9
    elif cfg["engine"] == "alisson":
        api["1"]["inputs"].update(
            model=active, ram_gb=0.0, vram_preset="Auto (Detect GPU)"
        )
        widgets[1][0] = active
        api["4"]["inputs"].update(
            seed=seed,
            steps=16,
            sampler_name="euler",
            scheduler="magi2_shifted",
            speed_mode="Exact",
            top_k=8,
            video_shift=7.0,
            audio_shift=3.0,
            attention_backend="Default",
            grow="Off",
        )
        widgets[4][:11] = [
            seed,
            "fixed",
            16,
            "euler",
            "magi2_shifted",
            "Exact",
            True,
            8,
            7.0,
            3.0,
            "Default",
        ]
        api["5"]["inputs"].update(
            video_decoder="turbo_vae", audio_decoder="ear_vae", tile_size=512
        )
        widgets[5][:3] = ["turbo_vae", "ear_vae", 512]
        image, video, output = 5, 6, 7
    else:
        raise ValueError("此模板仅用于 ComfyUI")
    widgets[video][0] = fps
    api[str(output)]["inputs"]["filename_prefix"] = widgets[output][0] = prefix
    api[str(output)]["inputs"].update({"format": "mp4", "format.codec": "auto"})
    for n in ui["nodes"]:
        if n["type"] == "MarkdownNote":
            n["widgets_values"] = [
                f"本机个人配置 · {profile} · {w}×{h} · {fps:g} fps · 16 步。请核对实际加载文件与输出音轨。"
            ]
    if cfg["engine"] == "alisson":
        # Expose only ordinary input widgets. The vendor still owns its template.
        ui.setdefault("extra", {})["linearData"] = {
            "inputs": [
                [2, "prompt"],
                [3, "width"],
                [3, "height"],
                [3, "seconds"],
                [3, "fps"],
                [4, "seed"],
                [4, "steps"],
            ],
            "outputs": [output],
        }
    ui.setdefault("extra", {})["local_482b"] = {
        "source": DB["engines"][cfg["engine"]]["revision"],
        "modified": "Model selection, prompts, 16 steps, dimensions, decoder and output name set locally.",
        "profile": profile,
    }
    inp = api[str(video)]["inputs"]
    if (
        inp["images"] != [str(image), 0]
        or inp["audio"] != [str(image), 1]
        or inp["fps"] != [str(image), 2]
    ):
        raise ValueError("音画输出连接与预期不符")
    validate_links(ui, api)
    return {"prompt": api, "extra_data": {"extra_pnginfo": {"workflow": ui}}}, ui


def validate_links(ui, api):
    edges = {e[0]: e for e in ui["links"]}
    graph = {str(n["id"]): n for n in ui["nodes"]}
    for key, entry in api.items():
        n = graph[key]
        if n["type"] != entry["class_type"]:
            raise ValueError(f"节点类型不一致 {key}")
        links = {}
        for slot in n.get("inputs", []):
            if slot.get("link") is None:
                continue
            e = edges[slot["link"]]
            if str(e[3]) != key:
                raise ValueError("画布输入连接错误")
            links[slot["name"]] = [str(e[1]), e[2]]
        expected = {k: v for k, v in entry["inputs"].items() if isinstance(v, list)}
        if links != expected:
            raise ValueError(f"原生画布与 API 的输入连接不符，节点 {key}")


def object_info_check(graph, info):
    """Read a user-exported local /object_info response without contacting ComfyUI."""
    for node in graph.values():
        kind = node["class_type"]
        if kind not in info:
            raise ValueError(f"缺少已注册节点 {kind}")
        inputs = info[kind].get("input", {})
        required = inputs.get("required", {})
        absent = set(required) - set(node["inputs"])
        if absent:
            raise ValueError(f"{kind} 缺少当前版本要求的参数 {sorted(absent)}")
        declared = {**required, **inputs.get("optional", {})}
        for name, value in node["inputs"].items():
            field = declared.get(name)
            if not field or isinstance(value, list):
                continue
            accepted = field[0] if isinstance(field[0], list) else None
            opts = field[1] if len(field) > 1 and isinstance(field[1], dict) else {}
            if accepted is None and field[0] == "COMBO":
                accepted = opts.get("options")
            if type(value) in (int, float):
                if type(opts.get("min")) in (int, float) and value < opts["min"]:
                    raise ValueError(f"{kind}.{name} 低于节点允许值")
                if type(opts.get("max")) in (int, float) and value > opts["max"]:
                    raise ValueError(f"{kind}.{name} 高于节点允许值")
            if (
                isinstance(accepted, list)
                and all(type(v) in (str, int, float, bool) for v in accepted)
                and value not in accepted
            ):
                raise ValueError(
                    f"{kind}.{name} 未列出所选值 {value!r}。请检查模型目录或节点版本。"
                )


def write_json(path, obj):
    with path.open("x", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")


def parse_jobs(args):
    base = {
        "size": args.size,
        "portrait": args.portrait,
        "seconds": args.seconds,
        "fps": args.fps,
        "seed": args.seed,
    }
    if getattr(args, "queue_file", None):
        lines = args.queue_file.read_text(encoding="utf-8-sig").splitlines()
        source = []
        for i, line in enumerate(lines, 1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
                if not isinstance(item, dict):
                    raise TypeError("每行必须为 JSON 对象")
                source.append(
                    settings({**base, "seed": args.seed + len(source), **item})
                )
            except (TypeError, ValueError) as e:
                raise ValueError(f"任务列表第 {i} 行有误。{e}") from e
        if not source:
            raise ValueError("任务列表为空")
    else:
        prompt = (
            args.prompt_file.read_text(encoding="utf-8-sig")
            if args.prompt_file
            else DEFAULT_PROMPT
        )
        source = [settings(dict(base, prompt=prompt))]
    if args.tokenizer:
        from tokenizers import Tokenizer

        tokenizer = Tokenizer.from_file(str(args.tokenizer))
        for index, job in enumerate(source, 1):
            count = len(tokenizer.encode(job["prompt"], add_special_tokens=False).ids)
            print(f"任务 {index} 的裸文本有 {count} tokens，实际输入还会包含模板。")
            if count > 16384:
                raise ValueError("裸文本已超过官方提示词上限 16,384 tokens")
    return source


def build(args):
    templates = read_templates(args.profile, args.node_dir)
    info = (
        json.loads(args.object_info.read_text(encoding="utf-8"))
        if args.object_info
        else None
    )
    rows = []
    for i, job in enumerate(parse_jobs(args), 1):
        label = f"{args.profile}-{job['width']}x{job['height']}-s{job['seed']}-{i:03d}"
        api, ui = compose(args.profile, templates, job, label)
        if info is not None:
            object_info_check(api["prompt"], info)
        rows.append((label, api, ui))
    if args.out.exists():
        raise ValueError("输出目录已存在，请指定新的目录。未覆盖任何原文件。")
    args.out.mkdir(mode=0o700, parents=True)
    for label, api, ui in rows:
        write_json(args.out / (label + ".api.json"), api)
        write_json(args.out / (label + ".ui.json"), ui)
    write_json(args.out / "queue.json", [f"{label}.api.json" for label, _, _ in rows])
    print(f"已在 {args.out} 写入 {len(rows)} 组个人工作流。尚未提交任务。")


def tela_command(profile, root, job, vram, ram, output, dry=True):
    if PROFILES[profile]["engine"] != "tela":
        raise ValueError("tela 子命令只接受 TELA 配置")
    if not (1 <= vram <= 192 and 1 <= ram <= 4096):
        raise ValueError("请按可用内存设置正整数预算。")
    if output.suffix.lower() != ".mp4":
        raise ValueError("此配置输出 MP4。")
    if job["prompt"].startswith("@"):
        raise ValueError("此工具按纯文本传递提示词，不能以 @ 开头。")
    paths = {item["file"]: root / item["path"] for item in records(profile)}
    # Pass absolute paths. Use the config belonging to the DiT, not the video decoder.
    dit_index = paths["model.safetensors.index.json"]
    cmd = ["tela", "render", "--offline"]
    if dry:
        cmd.append("--dry-run")
    cmd.extend(
        [
            "--checkpoint",
            str(dit_index),
            "--dit-config",
            str(dit_index.parent / "config.json"),
            "--text-encoder",
            str(paths["qwen3.5_27b_w4a8_int.safetensors"]),
            "--tokenizer",
            str(paths["tokenizer.json"]),
            "--turbo-vae",
            str(paths["model.safetensors"]),
            "--audio-vae",
            str(root / "vae/ear_vae_44k.safetensors"),
            "--audio-latent-stats",
            str(paths["audio_latent_stats.safetensors"]),
            "--resolution",
            job["size"],
            "--aspect-ratio",
            "9:16" if job["portrait"] else "16:9",
            "--fps",
            str(job["fps"]),
            "--seconds",
            str(job["seconds"]),
            "--steps",
            "16",
            "--seed",
            str(job["seed"]),
            "--sampler",
            "euler",
            "--shift",
            "7",
            "--audio-shift",
            "3",
            "--spark",
            "on",
            "--vram-budget",
            str(vram) + "gb",
            "--ram-budget",
            str(ram) + "gb",
            "--prompt",
            job["prompt"],
            "-o",
            str(output),
        ]
    )
    return cmd


def generation_options(parser, queue=False):
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--prompt-file", type=Path, help="UTF-8 提示词文件")
    if queue:
        group.add_argument(
            "--queue-file", type=Path, help="每行一个任务对象的 JSONL 文件"
        )
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--seconds", type=float, default=5)
    parser.add_argument("--fps", type=float, choices=[12.5, 25], default=12.5)
    parser.add_argument("--size", choices=tuple(SIZES), default="540p")
    parser.add_argument("--portrait", action="store_true")
    parser.add_argument(
        "--tokenizer",
        type=Path,
        help="可选的 Qwen3.5-27B tokenizer.json，需已安装 tokenizers",
    )


def main():
    parser = argparse.ArgumentParser(description=LOCAL_NOTE)
    sub = parser.add_subparsers(dest="action")
    sub.add_parser("catalog", help="显示方案及源文件容量")
    listing = sub.add_parser("files", help="输出路径、字节数、SHA-256 和固定版本链接")
    listing.add_argument("profile", choices=tuple(PROFILES))
    probe = sub.add_parser("check", help="核对本地文件 SHA-256 和可用空间")
    probe.add_argument("profile", choices=tuple(PROFILES))
    probe.add_argument("--models", type=Path, required=True, help="指向模型根目录")
    probe.add_argument(
        "--size-only", action="store_true", help="仅快速检查大小，不能替代摘要验证"
    )
    probe.add_argument(
        "--gpu", type=int, help="可选，调用一次本机 nvidia-smi 查询指定序号"
    )
    workflow = sub.add_parser("build", help="从个人合法取得的节点目录生成本机工作流")
    workflow.add_argument(
        "profile", choices=[p for p, c in PROFILES.items() if c["engine"] != "tela"]
    )
    workflow.add_argument(
        "--node-dir", type=Path, required=True, help="所选节点包的本机仓库目录"
    )
    workflow.add_argument(
        "--out", type=Path, required=True, help="新建的个人工作流目录"
    )
    workflow.add_argument(
        "--object-info", type=Path, help="可选，本机 ComfyUI 的 /object_info 导出文件"
    )
    generation_options(workflow, True)
    tela = sub.add_parser("tela", help="只打印 TELA 命令，默认包含 --dry-run")
    tela.add_argument("profile", choices=("tela-exl3", "tela-nvfp4"))
    tela.add_argument("--models", type=Path, required=True)
    tela.add_argument("--output", type=Path, default=Path("local-magi2.mp4"))
    tela.add_argument(
        "--vram-gb", type=int, default=20, help="起始预算建议，24 GB 卡先留出余量"
    )
    tela.add_argument(
        "--ram-gb", type=int, default=40, help="仅为本地调试建议，请按主机可用内存调整"
    )
    tela.add_argument(
        "--show-render", action="store_true", help="改为打印渲染命令，仍不会执行"
    )
    generation_options(tela)
    args = parser.parse_args()
    try:
        if args.action in (None, "catalog"):
            print_catalog()
        elif args.action == "files":
            report_files(args.profile)
        elif args.action == "check":
            return check(args.profile, args.models, args.size_only, args.gpu)
        elif args.action == "build":
            build(args)
        elif args.action == "tela":
            job = parse_jobs(args)[0]
            command = tela_command(
                args.profile,
                args.models.resolve(),
                job,
                args.vram_gb,
                args.ram_gb,
                args.output.resolve(),
                not args.show_render,
            )
            print(
                "仅输出命令。手工执行实际渲染前，先核对许可、显存、磁盘与音频文件格式。",
                file=sys.stderr,
            )
            print(shlex.join(command))
    except (
        ValueError,
        TypeError,
        ImportError,
        KeyError,
        OSError,
        subprocess.SubprocessError,
    ) as e:
        print("准备失败", e, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
