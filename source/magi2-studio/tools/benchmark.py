"""Submit one trusted Studio recipe and retain independent, reproducible measurements.
This actually runs the selected model. It never shuts down the machine or changes billing.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import math
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

import requests

if __package__:
    from .exposure import Exposure
else:
    from exposure import Exposure

ROOT = Path(__file__).resolve().parents[1]
HOME = Path(os.getenv("MAGI_HOME", "/root/autodl-tmp/magi2"))
URL = f"http://127.0.0.1:{os.getenv('PORT', '6006')}"


def measurements(path):
    """Measure media content, independent of ComfyUI's success flag."""
    import av
    import numpy as np

    exposure = Exposure()
    with av.open(str(path)) as clip:
        video = clip.streams.video[0]
        frames = 0
        luma = []
        motion = []
        previous = None
        for frame in clip.decode(video=0):
            exposure.add(frame.to_ndarray(format="gray"))
            gray = frame.reformat(width=160, height=90, format="gray").to_ndarray().astype("float32")
            luma.append(float(np.std(gray)))
            if previous is not None:
                motion.append(float(np.abs(gray - previous).mean()))
            previous = gray
            frames += 1
        vcodec = video.codec_context.name
        fps = float(video.average_rate)
        width, height = video.width, video.height
        vsec = frames / fps
    with av.open(str(path)) as clip:
        audio = clip.streams.audio[0]
        acodec = audio.codec_context.name
        rate = audio.codec_context.sample_rate
        samples = 0
        energy = 0.0
        count = 0
        peak = 0.0
        for frame in clip.decode(audio=0):
            wave = frame.to_ndarray()
            scale = float(np.iinfo(wave.dtype).max) if np.issubdtype(wave.dtype, np.integer) else 1.0
            wave = wave.astype("float64") / scale
            energy += float((wave * wave).sum())
            peak = max(peak, float(np.abs(wave).max()))
            samples += frame.samples
            count += wave.size
        asec = samples / rate
    with path.open("rb") as fp:
        digest = hashlib.file_digest(fp, "sha256").hexdigest()
    return dict(
        bytes=path.stat().st_size,
        sha256=digest,
        video=vcodec,
        audio=acodec,
        width=width,
        height=height,
        frames=frames,
        fps=round(fps, 3),
        video_s=round(vsec, 3),
        audio_hz=rate,
        audio_s=round(asec, 3),
        delta_s=round(abs(vsec - asec), 3),
        avg_frame_stddev=round(sum(luma) / max(frames, 1), 3),
        avg_adjacent_diff=round(sum(motion) / max(len(motion), 1), 3),
        audio_rms_dbfs=round(10 * math.log10(max(energy / max(count, 1), 1e-14)), 2),
        audio_peak=round(peak, 5),
        exposure=exposure.result(),
    )


def gpu():
    try:
        r = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total,memory.used,utilization.gpu,driver_version",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=6,
            check=True,
        )
        rows = [line for line in r.stdout.splitlines() if line.strip()]
        name, total, used, load, driver = map(str.strip, rows[0].split(","))
        return {
            "visible_devices": len(rows),
            "name": name,
            "total_mib": int(total),
            "used_mib": int(used),
            "load_pct": int(load),
            "driver": driver,
        }
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return {}


def host_memory(base=Path("/sys/fs/cgroup")):
    """Container reading. Anonymous memory excludes disk-backed model pages."""
    try:
        values = dict(line.split() for line in (base / "memory.stat").read_text().splitlines())
        limit = (base / "memory.max").read_text().strip()
        return {
            "limit_mib": int(limit) // 2**20 if limit.isdigit() else None,
            "total_mib": int((base / "memory.current").read_text()) // 2**20,
            "anonymous_mib": int(values["anon"]) // 2**20,
            "file_mib": int(values["file"]) // 2**20,
        }
    except (OSError, ValueError, KeyError):
        return {}


@contextlib.contextmanager
def sampling(path):
    """One persistent monitor instead of launching a new NVIDIA process twice a second."""
    child = None
    with path.open("wb") as output:
        try:
            with contextlib.suppress(OSError):
                child = subprocess.Popen(
                    [
                        "nvidia-smi",
                        "--query-gpu=index,memory.used,utilization.gpu",
                        "--format=csv,noheader,nounits",
                        "--loop-ms=500",
                    ],
                    stdout=output,
                    stderr=subprocess.DEVNULL,
                    stdin=subprocess.DEVNULL,
                )
            yield
        finally:
            if child is not None and child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()


def observed_samples(path: Path):
    points = []
    device = None
    for line in path.read_text(errors="replace").splitlines():
        fields = [v.strip() for v in line.split(",")]
        if len(fields) != 3 or not fields[0].isdigit() or not fields[1].isdigit():
            continue
        if device is None:
            device = fields[0]
        if fields[0] == device:
            points.append(int(fields[1]))
    return points


def stream_audit(history, pid, require_no_cache=False):
    """Check the pinned ComfyUI 0.46 history. Never persist raw history or model arguments."""
    status = history.get("status") or {}
    events = {}
    for entry in status.get("messages") or []:
        if isinstance(entry, list) and len(entry) == 2 and isinstance(entry[1], dict):
            label, data = entry
            if data.get("prompt_id") == pid:
                events[label] = data
    nodes = events.get("execution_cached", {}).get("nodes")
    start = events.get("execution_start", {}).get("timestamp")
    end = events.get("execution_success", {}).get("timestamp")
    if (
        status.get("completed") is not True
        or not isinstance(nodes, list)
        or not all(isinstance(n, (int, str)) and str(n).isdigit() for n in nodes)
        or not (type(start) is int and type(end) is int and end >= start > 0)
    ):
        return {"accepted": False, "reason": "missing_execution_evidence"}
    cached = sorted({str(node) for node in nodes}, key=int)
    # Stream graph: main sampler, VAE/audio decode, video creation/save, optional refiner.
    reused = [node for node in cached if node in {"9", "11", "12", "13", "14", "20"}]
    reason = "cached_generation" if reused else "cached_inputs" if cached and require_no_cache else ""
    return {
        "accepted": not reason,
        "reason": reason,
        "cached_nodes": cached,
        "cached_generation_nodes": reused,
        "engine_duration_s": round((end - start) / 1000, 3),
    }


def require_uncached_engine(query, edition):
    if edition != "stream":
        sys.exit("--require-no-cache 仅适用于 Stream 8-NFE")
    argv = query("/comfy/api/system_stats").get("system", {}).get("argv") or []
    if "--cache-none" not in argv or "--high-ram" in argv:
        sys.exit("未提交。请在空闲时停止服务，以 STUDIO_COMFY_CACHE_NONE=1 启动 Stream 后再测")


def native_submit(query, recipe):
    """Submit a parameter-checked graph via the separate native ComfyUI queue."""
    request = query("/api/recipe", json=recipe)
    graph = query("/api/workflow", json=request)
    pid = str(uuid.uuid4())
    jid = uuid.uuid4().hex
    graph["prompt"]["14"]["inputs"]["filename_prefix"] = "Studio/" + jid
    accepted = query("/comfy/api/prompt", json={**graph, "client_id": uuid.uuid4().hex, "prompt_id": pid})
    if accepted.get("prompt_id") != pid:
        raise RuntimeError("原生队列没有保留任务编号，请在原生历史核查，避免重复提交")
    return jid, pid, graph, request["request"]


def native_result(query, jid, pid, params, submitted, output, clock=time.time):
    """Timestamps use native execution events where available."""
    history = query("/comfy/api/history/" + pid).get(pid)
    if not history:
        return {"status": "running", "step": "原生 ComfyUI 处理中", "progress": 0}
    sys.path.insert(0, str(ROOT))
    from backend.runtime import history_error, video_file

    problem = history_error(history)
    if problem:
        return {"status": problem[0], "error": problem[1], "progress": 0, "step": "原生任务中止"}
    path = video_file(history, jid, output)
    if not path:
        return {"status": "error", "error": "原生历史缺少对应的 MP4", "step": "核验失败", "progress": 0}
    events = {
        entry[0]: entry[1].get("timestamp")
        for entry in history.get("status", {}).get("messages", [])
        if isinstance(entry, list) and len(entry) > 1 and isinstance(entry[1], dict)
    }
    start = events.get("execution_start")
    end = events.get("execution_success")
    measured = all(isinstance(t, (float, int)) and t > 1e12 for t in (start, end)) and end >= start
    return {
        "status": "done",
        "step": "原生任务已完成",
        "progress": 100,
        "params": params,
        "started": start / 1000 if measured else submitted,
        "finished": end / 1000 if measured else clock(),
        "timing": "native_events" if measured else "submit_to_poll",
        "media": {"filename": path.name},
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("recipe", type=Path, help="One Studio .studio.json recipe")
    ap.add_argument("--out", type=Path, default=HOME / "benchmarks")
    ap.add_argument("--tag", default="")
    ap.add_argument("--seed", type=int, help="仅覆盖本次请求种子，原文件不变")
    ap.add_argument("--require-no-cache", action="store_true", help="要求单卡 Stream 以 --cache-none 启动")
    ap.add_argument("--max-wait-s", type=int, default=0, help="监测时限，超时不会取消队列中的任务")
    ap.add_argument(
        "--native",
        action="store_true",
        help="通过受保护的 ComfyUI /api/prompt 直接提交，结果记入原生历史",
    )
    args = ap.parse_args()
    # A missing codec dependency must fail before submitting a paid job.
    from importlib.util import find_spec

    if any(find_spec(name) is None for name in ("av", "numpy")):
        sys.exit("请使用安装了 av 和 numpy 的 Studio 推理环境")
    if not args.recipe.exists():
        sys.exit("Recipe not found")
    recipe = json.loads(args.recipe.read_text())
    if set(recipe) != {"request"}:
        sys.exit("Expected exactly one Studio recipe")
    if args.max_wait_s < 0:
        ap.error("--max-wait-s must be nonnegative")
    if args.seed is not None:
        if not 0 <= args.seed <= 9007199254740991:
            ap.error("Seed outside supported range")
        recipe["request"]["seed"] = args.seed
    with requests.Session() as s:
        s.trust_env = False
        s.headers["Authorization"] = "Bearer " + (HOME / "state/access.key").read_text().strip()

        def query(path, **kw):
            response = s.request("POST" if kw else "GET", URL + path, timeout=60, **kw)
            if not response.ok:
                sys.exit(f"{response.status_code} " + response.text[:300])
            return response.json()

        env = query("/api/status")
        if not env["ready"] or env["active"]:
            sys.exit("Expected idle GPU, verified base files and healthy engine")
        native_queue = query("/comfy/api/queue")
        if native_queue.get("queue_running") or native_queue.get("queue_pending"):
            sys.exit("请先等原生画布作业完成")
        if args.native:
            info = env["models"]
            if recipe["request"].get("preset") == "refine" and info["full"]["missing"]:
                sys.exit("请先核对精修模型清单")
            if recipe["request"].get("image") and info["base"]["missing"]:
                sys.exit("请先准备首帧图生的所有模型")
        if args.require_no_cache:
            require_uncached_engine(query, env["edition"])
        first = gpu()
        if args.require_no_cache and first.get("visible_devices") != 1:
            sys.exit("未提交。严格测试需要 nvidia-smi 正确报告一张 GPU")
        tag = args.tag or args.recipe.name.split(".")[0]
        if not tag.replace("-", "").replace("_", "").isalnum():
            sys.exit("Use a short local label")
        dest = args.out / (env["edition"] + ("-native-" if args.native else "-") + tag)
        dest.mkdir(parents=True, exist_ok=False)
        start = time.monotonic()
        submitted = time.time()
        if args.native:
            jid, pid, workflow, params = native_submit(query, recipe)
        else:
            receipt = query("/api/tasks", json=recipe, headers={"Idempotency-Key": uuid.uuid4().hex})
            jid = receipt["task_id"]
            pid = receipt["prompt_id"]
        (dest / "prompt.id").write_text(pid + "\n")
        (dest / "task.id").write_text(jid + "\n")
        print("Task", jid, env["edition"], tag, flush=True)
        peak = first.get("used_mib", 0)
        last = None
        memory = host_memory()
        peak_anon = memory.get("anonymous_mib", 0)
        peak_cgroup = memory.get("total_mib", 0)
        recording = dest / "device.csv"
        with (dest / "trace.jsonl").open("w") as log, sampling(recording):
            while True:
                if args.max_wait_s and time.monotonic() - start >= args.max_wait_s:
                    sys.exit("监测超时。任务未自动取消，请按 task.id 或 prompt.id 核对队列，避免重复提交")
                try:
                    current = (
                        native_result(query, jid, pid, params, submitted, HOME / "output")
                        if args.native
                        else query("/api/tasks/" + jid)
                    )
                except (requests.RequestException, ValueError) as exc:
                    print("Status retry", type(exc).__name__, flush=True)
                    time.sleep(4)
                    continue
                dt = round(time.monotonic() - start, 1)
                point = gpu()
                ram = host_memory()
                peak_anon = max(peak_anon, ram.get("anonymous_mib", 0))
                peak_cgroup = max(peak_cgroup, ram.get("total_mib", 0))
                peak = max(peak, point.get("used_mib", 0))
                state = (current["status"], current["step"], current["progress"])
                log.write(
                    json.dumps({"t": dt, "state": state, "gpu": point, "ram": ram}, ensure_ascii=False)
                    + "\n"
                )
                log.flush()
                if state != last:
                    print(dt, *state, peak, "MiB", flush=True)
                    last = state
                if state[0] in ("error", "canceled"):
                    sys.exit(current["error"] or state[0])
                if state[0] == "done":
                    break
                time.sleep(2)
        elapsed = time.monotonic() - start
        audit = None
        if env["edition"] == "stream":
            history = query("/comfy/api/history/" + pid).get(pid) or {}
            audit = stream_audit(history, pid, args.require_no_cache)
        filename = current["media"]["filename"]
        src = HOME / "output/Studio" / filename
        metrics = measurements(src)
        points = observed_samples(recording)
        peak = max(peak, max(points, default=0))
        profile = {
            "edition": env["edition"],
            "interface": "ComfyUI" if args.native else "Studio",
            "timing": current.get("timing", "studio_events"),
            "cache_audit": audit,
            "require_no_cache": args.require_no_cache,
            "wall_to_poll_s": round(elapsed, 3),
            "output_relative": "output/Studio/" + filename,
            "storage_mode": "int4-g16" if env.get("expert_int4") else env["edition"],
            "version": env["version"],
            "comfy_version": env["comfy_version"],
            "duration_s": round(current["finished"] - current["started"], 2),
            "gpu": first.get("name"),
            "peak_device_used_mib": peak,
            "driver": first.get("driver"),
            "sample_interval_s": 0.5 if len(points) > 1 else 2,
            "gpu_samples": len(points),
            "total_device_mib": first.get("total_mib"),
            "idle_device_used_mib": first.get("used_mib"),
            "allocator_limit_gib": env.get("stream_allocator_cap_gib")
            or env.get("fitq_allocator_cap_gib"),
            "layer_profile": env.get("stream_profile"),
            "host_ram_limit_mib": memory.get("limit_mib"),
            "host_peak_anon_mib": peak_anon or None,
            "host_peak_with_cache_mib": peak_cgroup or None,
            "params": current["params"],
            "media": metrics,
        }
        (dest / "report.json").write_text(json.dumps(profile, ensure_ascii=False, indent=2) + "\n")
        (dest / "workflow.api.json").write_text(
            json.dumps(
                workflow if args.native else query("/api/tasks/" + jid + "/workflow"),
                ensure_ascii=False,
                indent=2,
            )
            + "\n"
        )
        print(
            json.dumps({k: v for k, v in profile.items() if k != "params"}, ensure_ascii=False),
            flush=True,
        )
        if audit is not None and not audit["accepted"]:
            sys.exit("不计入完整生成测速。请检查 report.json 中的 cache_audit 与原生历史")
        if metrics["exposure"]["review_flag"]:
            sys.exit("Review required: " + metrics["exposure"]["review_flag"] + ". Retaining diagnostic report.")
        if (
            metrics["frames"] < 2
            or metrics["avg_frame_stddev"] < 1.0
            or metrics["audio_peak"] <= 0.00001
            or metrics["avg_adjacent_diff"] <= 0.02
        ):
            sys.exit("Check content manually. Missing movement, contrast or audio.")
        print("MEASURED", dest, flush=True)


if __name__ == "__main__":
    main()
