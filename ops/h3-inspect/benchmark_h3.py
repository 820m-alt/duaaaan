#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright 2027 820m-alt and h3-inspect contributors
"""Run one supplied H3 sample against an independent, trusted local ComfyUI.
Without --run only describe the selected graph. No downloads or port changes.
"""
from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import math
import os
from pathlib import Path
import re
import statistics
import subprocess
import time
import uuid

HERE = Path(__file__).resolve().parent


def require(value, why):
    if not value:
        raise ValueError(why)


def profile(template: str, encoder_cpu: bool = False, megapixels: float = 0.4) -> dict:
    require(template in ("i2v", "r2v"), "仅支持 i2v 或 r2v")
    require(type(encoder_cpu) is bool and type(megapixels) in (float, int)
            and megapixels in (0.2, 0.4), "仅测试 0.2 或 0.4 MP")
    doc = json.loads((HERE / "examples" / f"h3-{template}.api.json").read_bytes())
    prompt = doc["prompt"]
    clip, = [n for n in prompt.values() if n["class_type"] == "CLIPLoader"]
    dims, = [n for n in prompt.values() if n["class_type"] == "ResolutionSelector"]
    require(clip["inputs"]["type"] == "minimax" and "92" in prompt,
            "请保留原生 H3 样例")
    if encoder_cpu:
        clip["inputs"]["device"] = "cpu"
    dims["inputs"]["megapixels"] = megapixels
    return doc


def summarize(events: list) -> dict:
    start, end, cached = None, None, None
    require(isinstance(events, list), "历史事件缺失")
    for pair in events:
        require(isinstance(pair, (tuple, list)) and len(pair) == 2
                and isinstance(pair[1], dict), "历史事件格式错误")
        event, fields = pair
        if event in ("execution_error", "execution_interrupted", "execution_cancelled", "execution_canceled"):
            raise ValueError("原生任务失败或取消")
        if event in ("execution_start", "execution_success"):
            ts = fields.get("timestamp")
            require(type(ts) in (int, float) and math.isfinite(ts), "无有效事件时间")
            if event == "execution_start":
                require(start is None and end is None, "重复开始事件")
                start = ts
            else:
                require(start is not None and ts > start and end is None, "结束事件顺序错误")
                end = ts
        if event == "execution_cached":
            require(start is not None and end is None and cached is None
                    and isinstance(fields.get("nodes"), list), "缓存记录不完整")
            cached = list(fields["nodes"])
    require(start is not None and end is not None and cached is not None, "缺少完整起止或缓存事件")
    return {"engine_s": round((end - start) / 1000, 3), "cached_nodes": cached}


def locate(base: Path, outputs: dict) -> Path:
    """Accept exactly one regular, local MP4 from the pinned output node."""
    root = Path(base)
    require(root.is_dir() and not root.is_symlink(), "请指定正确的独立工作区输出目录")
    node = outputs.get("92") if isinstance(outputs, dict) else None
    require(isinstance(node, dict), "没有找到 #92 输出")
    files = []
    for k in ("images", "gifs"):
        items = node.get(k, [])
        require(isinstance(items, list), "输出列表错误")
        files.extend(items)
    require(len(files) == 1 and isinstance(files[0], dict), "应只有一个输出")
    row = files[0]
    sub, name = row.get("subfolder", ""), row.get("filename")
    require(row.get("type") == "output" and isinstance(name, str) and isinstance(sub, str)
            and name.lower().endswith(".mp4") and "/" not in name, "仅接受输出 MP4")
    path = root
    for part in ([*sub.split("/"), name] if sub else [name]):
        require(part not in ("", ".", "..") and not re.search(r"[:\\\x00-\x1f]", part),
                "不合法的子目录或文件名")
        path = path / part
        require(not path.is_symlink(), "不跟随输出软链接")
    require(path.is_file() and path.resolve().is_relative_to(root.resolve()), "文件未找到")
    return path


def gpu():
    lines = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=name,driver_version,memory.total,memory.used",
         "--format=csv,noheader,nounits"], timeout=8, text=True).strip().splitlines()
    require(len(lines) == 1, "此测量要求 nvidia-smi 只报告一张卡")
    name, driver, total, used = (s.strip() for s in lines[0].split(","))
    return {"device": name, "driver": driver, "vram_total_mib": int(total)}, int(used)


def api(port, path, data=None):
    client = http.client.HTTPConnection("127.0.0.1", port, timeout=35)
    try:
        body = None if data is None else json.dumps(data).encode()
        client.request("POST" if body else "GET", "/api/" + path,
                       body=body, headers={"Content-Type": "application/json"})
        r = client.getresponse()
        if r.status != 200:
            raise ValueError(f"ComfyUI HTTP {r.status}。请在原生日志检查缺少的节点和文件。")
        return json.loads(r.read())
    finally:
        client.close()


def inspect_video(path):
    import av
    import numpy as np
    with av.open(str(path)) as media:
        require(len(media.streams.video) == 1 and len(media.streams.audio) == 1, "音轨或视频轨缺失")
        video, audio = media.streams.video[0], media.streams.audio[0]
        rate = float(video.average_rate)
        first = None
        means, diffs = [], []
        samples, level = 0, 0.0
        for frame in media.decode(video=0, audio=0):
            if isinstance(frame, av.VideoFrame):
                y = frame.to_ndarray(format="gray").astype(np.int16)
                means.append(float(y.mean()))
                if first is not None:
                    diffs.append(float(np.abs(y-first).mean()))
                first = y
            elif isinstance(frame, av.AudioFrame):
                pcm = frame.to_ndarray()
                samples += frame.samples
                level = max(level, float(np.abs(pcm.astype(np.float32)).max()))
        require(len(means) == 124 and rate == 24.0 and samples > 0, "未解码到预期的音画")
        return {"width": video.width, "height": video.height, "fps": rate, "frames": len(means),
                "video_codec": video.codec_context.name, "audio_codec": audio.codec_context.name,
                "video_s": round(len(means)/rate, 4), "audio_hz": audio.rate,
                "audio_s": round(samples/audio.rate, 4), "audio_nonzero": level > 0,
                "mean_gray_range": [round(min(means), 3), round(max(means), 3)],
                "mean_abs_temporal_diff": round(float(np.mean(diffs)), 4),
                "bytes": path.stat().st_size, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def run(args, graph):
    import av
    import numpy
    require(args.output and args.output.is_dir() and args.record,
            "实测时请明确提供 --output 和全新 --record 路径")
    require(1 <= args.port <= 65535, "端口错误")
    require(0.5 <= args.interval <= 10 and 30 <= args.timeout <= 7200, "采样间隔或监测时限不合法")
    queue = api(args.port, "queue")
    require(queue.get("queue_running") == [] and queue.get("queue_pending") == [], "原生队列非空")
    stats = api(args.port, "system_stats")
    require("--cache-none" in stats["system"].get("argv", []), "请在独立空闲实例使用 --cache-none")
    require(len(stats["devices"]) == 1 and "cuda" in stats["devices"][0]["name"].lower(), "须使用一张 CUDA 实卡")
    device, idle = gpu()
    args.record.mkdir(mode=0o700, parents=True, exist_ok=False)
    data = args.record
    start = time.monotonic()
    response = api(args.port, "prompt", graph)
    job = str(uuid.UUID(response["prompt_id"]))
    (data/"job.id").write_text(job)
    print("已提交一次。退出监测不会取消队列，超时请先看原生历史。", flush=True)
    obs = []
    with (data/"gpu.tsv").open("x") as f:
        while True:
            sec = time.monotonic() - start
            require(sec <= args.timeout, "监测超时，请查原生队列，勿直接重提")
            _, usage = gpu()
            obs.append((sec, usage))
            print(round(sec, 3), usage, sep="\t", file=f, flush=True)
            if len(obs) % 30 == 1:
                print("监测秒数", round(sec, 1), "设备 MiB", usage, flush=True)
            history = api(args.port, "history/" + job).get(job)
            if history:
                break
            time.sleep(args.interval)
    wall = time.monotonic() - start
    status = history["status"]
    if status["status_str"] != "success":
        errors = [event[1] for event in status.get("messages", []) if event[0] == "execution_error"]
        if errors:
            marker = {k: str(errors[0].get(k, ""))[:128] for k in ("node_type", "exception_type")}
            (data/"failed.json").write_text(json.dumps(marker, indent=2))
            print(marker)
        raise ValueError("原生推理未成功，请检查实际故障阶段")
    events = summarize(status["messages"])
    require(not events["cached_nodes"], "已命中缓存，不纳入完整测速")
    file = locate(args.output, history["outputs"])
    video = inspect_video(file)
    result = {
        **device, **events, "wall_to_poll_s": round(wall, 3), "task": args.template,
        "encoder_device": "cpu" if args.encoder_cpu else "default", "mp": args.megapixels,
        "turbo_steps": 8 if args.template == "i2v" else 4, "seed": 3021 if args.template == "i2v" else 4032,
        "comfyui": stats["system"].get("comfyui_version"), "torch": stats["system"].get("pytorch_version"),
        "idle_mib": idle, "sampled_peak_mib": max([idle]+[v for _, v in obs]),
        "gpu_sample_count": len(obs), "cache_none": True,
        "poll_spacing_median_s": round(statistics.median(b[0]-a[0] for a,b in zip(obs, obs[1:])),3)
        if len(obs) > 1 else None, "media": video,
    }
    (data/"report.json").write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n")
    print(json.dumps(result, ensure_ascii=False))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--template", choices=("i2v", "r2v"), default="i2v")
    p.add_argument("--megapixels", type=float, choices=(0.2, 0.4), default=0.4)
    p.add_argument("--encoder-cpu", action="store_true")
    p.add_argument("--port", type=int, default=8188)
    p.add_argument("--record", type=Path, help="New private result directory, including prompt ID")
    p.add_argument("--output", type=Path, help="Actual ComfyUI output directory on this machine")
    p.add_argument("--bindings", type=Path, help="Only use a trusted mapping from bind_models.py")
    p.add_argument("--interval", type=float, default=0.9)
    p.add_argument("--timeout", type=int, default=1800)
    p.add_argument("--run", action="store_true", help="Submit one real job, paid on a metered GPU")
    a = p.parse_args()
    graph = profile(a.template, a.encoder_cpu, a.megapixels)
    if a.bindings:
        import bind_models
        graph = bind_models.remap(graph, json.loads(a.bindings.read_bytes()))
    if not a.run:
        print(a.template, len(graph["prompt"]), "nodes", a.megapixels, "MP",
              "encoder", "cpu" if a.encoder_cpu else "default", "仅检查图，未排队")
        return
    os.umask(0o077)
    run(a, graph)


if __name__ == "__main__":
    main()
