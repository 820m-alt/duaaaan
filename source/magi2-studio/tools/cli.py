#!/usr/bin/env python3
"""Single-instance launcher and REST client. Commands resolve paths independently of cwd."""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOME = Path(os.getenv("MAGI_HOME", ROOT / "runtime")).resolve()
STATE = HOME / "state"
LOG = HOME / "logs"
MODELS = Path(os.getenv("WEIGHTS_DIR", HOME / "models")).resolve()
COMFY = Path(os.getenv("COMFY_DIR", ROOT.parent / "ComfyUI")).resolve()
EDITION = os.getenv("MAGI_EDITION", "pro")
PYTHON = sys.executable
PORT = int(os.getenv("PORT", "6006"))
ENGINE_PORT = int(os.getenv("COMFY_PORT", "8188"))
URL = f"http://127.0.0.1:{PORT}"
ENGINE = f"http://127.0.0.1:{ENGINE_PORT}"
PID_FILE = STATE / "process.json"
KEY = STATE / "access.key"


def standard_env():
    os.umask(0o077)
    for path in (
        STATE,
        LOG,
        HOME / "input",
        HOME / "output",
        HOME / "comfy",
        HOME / "cache",
        HOME / "work",
    ):
        path.mkdir(parents=True, exist_ok=True)
    if not MODELS.exists():
        MODELS.mkdir(parents=True, exist_ok=True)


def credentials():
    if not KEY.exists():
        with os.fdopen(os.open(KEY, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as f:
            f.write(secrets.token_urlsafe(32) + "\n")
    token = KEY.read_text().strip()
    if len(token) < 30:
        raise RuntimeError("访问码格式不正确")
    return token


def session():
    import requests

    s = requests.Session()
    s.trust_env = False
    if not KEY.exists():
        raise RuntimeError("找不到访问码，请先启动 Studio")
    s.headers.update({"Authorization": "Bearer " + credentials()})
    return s


def call(method, endpoint, **options):
    with session() as s:
        r = s.request(method, URL + endpoint, timeout=45, **options)
        if not r.ok:
            detail = r.json().get("detail", r.text[:300])
            raise RuntimeError(str(detail))
        return r.json()


def live():
    try:
        info = json.loads(PID_FILE.read_text())
        pid = info["pid"]
        if pid < 2:
            return None
        args = Path(f"/proc/{pid}/cmdline").read_bytes().decode().split("\0")
        if str(Path(__file__).resolve()) in args and "serve" in args:
            return info
    except (OSError, KeyError, ValueError):
        pass
    return None


def available(port):
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("127.0.0.1", port))
        except OSError as exc:
            raise RuntimeError(f"端口 {port} 已占用，请检查已有服务，不会终止其他进程") from exc


def reachable(url):
    import requests

    try:
        with requests.Session() as s:
            s.trust_env = False
            return s.get(url, timeout=2).ok
    except requests.RequestException:
        return False


def gpu_present():
    if not shutil.which("nvidia-smi"):
        return False
    p = subprocess.run(
        ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
        capture_output=True,
        text=True,
        timeout=12,
    )
    return p.returncode == 0 and bool(p.stdout.strip()) and "No devices" not in p.stdout


def engine_args(cpu):
    node = (
        COMFY
        / "custom_nodes"
        / ("comfyui-magi2-native" if EDITION == "pro" else "comfyui-nd-magi2-offload")
    )
    if EDITION != "int8":
        if not (COMFY / "main.py").is_file() or not (node / "__init__.py").exists():
            raise RuntimeError("缺少 ComfyUI 或 MAGI 节点，请先执行 ./studio setup")
        if not (COMFY / "custom_nodes/studio_probe.py").exists():
            raise RuntimeError("缺少自检节点，请先执行 ./studio setup")
    # Each runtime uses separate data directories. No weights are copied into the image.
    preset_dir = HOME / "comfy/default/workflows/MAGI-2 Studio"
    preset_dir.mkdir(parents=True, exist_ok=True)
    template_titles = {
        "00": "环境自检（免权重，先运行本项）",
        "01": "文生视频 · 试跑",
        "02": "图生视频 · 雨夜纸舟",
        "03": "竖屏商品 · 一盏新茶",
        "04": "高分辨率精修（需额外模型）",
        "05": "图生视频 · 雪林寻踪",
        "06": "首帧起步 · 雪林赤狐 · 5 秒",
        "07": "夜雨纸舟 · 标准横屏 · 5 秒",
    }
    for preset in (ROOT / "examples" / EDITION).glob("*.ui.json"):
        num = preset.name[:2]
        dest = preset_dir / f"{num}-{template_titles[num]}.json"
        if not dest.exists():
            if EDITION == "int8" and os.getenv("STUDIO_INT4") == "1" and num != "00":
                from int4_mode import switch_canvas

                data = switch_canvas(json.loads(preset.read_text()))
                dest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
            else:
                shutil.copyfile(preset, dest)
    if EDITION == "int8":
        from int8_launcher import arguments

        return arguments(ROOT, HOME, MODELS, ENGINE_PORT, cpu)
    paths = {
        "studio": {
            "base_path": str(MODELS),
            "is_default": True,
            "diffusion_models": "diffusion_models",
            "vae": "vae",
            "text_encoders": "text_encoders",
        }
    }
    # JSON is also valid YAML. It preserves paths with whitespace or punctuation.
    paths_file = STATE / "paths.yaml"
    paths_file.write_text(json.dumps(paths))
    args = [
        PYTHON,
        str(COMFY / "main.py"),
        "--offline",
        "--listen",
        "127.0.0.1",
        "--port",
        str(ENGINE_PORT),
        "--disable-auto-launch",
        "--disable-dynamic-vram",
        "--disable-metadata",
        "--user-directory",
        str(HOME / "comfy"),
        "--temp-directory",
        str(HOME / "work"),
        "--input-directory",
        str(HOME / "input"),
        "--output-directory",
        str(HOME / "output"),
        "--extra-model-paths-config",
        str(paths_file),
    ]
    # Only for repeated measurements. Normal Studio sessions keep Comfy's default cache.
    if EDITION == "stream" and os.getenv("STUDIO_COMFY_CACHE_NONE") == "1":
        args.append("--cache-none")
    if cpu:
        args.append("--cpu")
    return args


def terminate(child):
    if child is None or child.poll() is not None:
        return
    child.terminate()
    try:
        child.wait(timeout=22)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait(timeout=6)


def serve(args):
    lock = (STATE / "launcher.lock").open("a")
    try:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError as exc:
        raise RuntimeError("当前目录已有服务在运行") from exc
    if not (ROOT / "frontend/dist/index.html").exists():
        raise RuntimeError("缺少前端资源。请在 frontend 内执行 npm ci 和 npm run build")
    if args.web and os.getenv("MAGI_LOCAL") == "1":
        raise RuntimeError("MAGI_LOCAL 仅限本地开发，不能配合 --web")
    if PORT == ENGINE_PORT:
        raise ValueError("Studio 与引擎端口必须不同")
    available(PORT)
    if not args.portal:
        available(ENGINE_PORT)
    credentials()
    portal = args.portal or (not args.cpu and not gpu_present())
    env = {
        **os.environ,
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONUNBUFFERED": "1",
        "MAGI_HOME": str(HOME),
        "WEIGHTS_DIR": str(MODELS),
        "MAGI2_CKPT_ROOT": str(MODELS / "magi2"),
        "COMFY_URL": ENGINE,
        "XDG_CACHE_HOME": str(HOME / "cache"),
        "HF_HOME": str(HOME / "cache/hf"),
        "TORCH_HOME": str(HOME / "cache/torch"),
        "TRITON_CACHE_DIR": str(HOME / "cache/triton"),
        "TORCHINDUCTOR_CACHE_DIR": str(HOME / "cache/inductor"),
        "HF_HUB_OFFLINE": "1",
        "HF_HUB_DISABLE_TELEMETRY": "1",
        "DO_NOT_TRACK": "1",
        "MAGI_EDITION": EDITION,
        "PYTORCH_ALLOC_CONF": "expandable_segments:True",
        "MAGI2_LAYER_OFFLOAD": "1" if EDITION in ("lite", "stream", "fitq","24g") else "0",
    }
    env.pop("PYTORCH_CUDA_ALLOC_CONF", None)
    if portal:
        env["STUDIO_PORTAL"] = "1"
    extra_flags = []
    if EDITION in ("stream", "fitq","24g"):
        from nd_profiles import profile

        distilled = EDITION == "stream"
        limit_name = {"24g":"MAGI24_LIMIT_GIB","stream":"STREAM_LIMIT_GIB","fitq":"FITQ_LIMIT_GIB"}[EDITION]
        if distilled:
            env["MAGI2_COMFY_EXACT_TIMESTEP"] = "1"
        elif EDITION=="24g":
            env["MAGI2_COMFY_EXACT_TIMESTEP"]="0"
            env.setdefault("STUDIO_ND_QWEN_MEMORY","mmap")
            env.setdefault("STUDIO_ND_SPLIT","auto")
            env.setdefault("STUDIO_ND_ATTN","stock")
            env.setdefault("STUDIO_ND_QWEN_STATES","stock")
        else:
            env["FITQ_CACHE_DIR"] = str(HOME / "cache/fitq")
            env["FITQ_USE_CTYPES"] = "1"
        if not portal and not args.cpu:
            vram = subprocess.check_output(
                ["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"], text=True
            ).splitlines()
            total = min(float(n) / 1024 for n in vram)
            cap = float(os.getenv(limit_name, str(total)))
            if not 7 <= cap <= total + 0.01:
                raise ValueError(limit_name + " 必须介于 7 与当前显卡总显存之间")
            settings = profile(
                min(total, cap), os.environ.get("MAGI24_SAFE" if EDITION=="24g" else EDITION.upper()+"_SAFE") == "1", distilled=distilled
            )
            env.update(settings["env"])
            extra_flags = [v for v in settings["comfy_args"] if v != "--disable-dynamic-vram"]
            print(
                EDITION + " 档位",
                settings["nd_profile"],
                "注意力分块阈值",
                settings["attention_chunk_tokens"],
                flush=True,
            )
        if not portal:
            runtime = Path(os.getenv("STUDIO_LEGACY_ROOT", ROOT)) / "stream_runtime"
            if not (runtime / "inference/pipeline/audio_decoder.py").exists():
                raise RuntimeError("缺少低显存兼容文件，请先安装对应版本")
            env["MAGI2_FORK_DIR"] = str(runtime)
    engine = api = None
    exiting = False

    def stop_handler(*_):
        nonlocal exiting
        exiting = True

    signal.signal(signal.SIGTERM, stop_handler)
    signal.signal(signal.SIGINT, stop_handler)
    details = {
        "pid": os.getpid(),
        "port": PORT,
        "mode": "portal" if portal else "cpu" if args.cpu else "gpu",
        "edition": EDITION,
        "web": args.web,
    }
    try:
        if not portal:
            launch = engine_args(args.cpu) + extra_flags
            engine_env = env
            engine_cwd = COMFY
            if EDITION == "int8":
                from int8_launcher import environment

                engine_env = environment(env)
                engine_cwd = HOME / "engine-int8"
            with (LOG / "comfy.log").open("a") as out:
                engine = subprocess.Popen(
                    launch, cwd=engine_cwd, env=engine_env, stdout=out, stderr=subprocess.STDOUT
                )
        with (LOG / "studio.log").open("a") as out:
            api = subprocess.Popen(
                [
                    PYTHON,
                    "-m",
                    "uvicorn",
                    "backend.app:app",
                    "--host",
                    "0.0.0.0" if args.web else "127.0.0.1",
                    "--port",
                    str(PORT),
                    "--no-access-log",
                    "--no-server-header",
                    "--ws-max-size",
                    "16384",
                ],
                cwd=ROOT,
                env=env,
                stdout=out,
                stderr=subprocess.STDOUT,
            )
        PID_FILE.write_text(json.dumps(details))
        print(f"Studio {EDITION} · {details['mode']} · {URL} · 日志 {LOG}", flush=True)
        while not exiting:
            if api.poll() is not None:
                raise RuntimeError("Studio 服务退出，请查看 " + str(LOG / "studio.log"))
            if engine and engine.poll() is not None:
                raise RuntimeError("ComfyUI 服务退出，请查看 " + str(LOG / "comfy.log"))
            time.sleep(0.5)
    finally:
        terminate(api)
        terminate(engine)
        PID_FILE.unlink(missing_ok=True)
        lock.close()


def banner(info):
    print(f"Studio {info['edition']} · {info['mode']} · 端口 {info['port']}")
    if info["web"]:
        print("通过受限的 AutoDL 自定义服务或可信 HTTPS 反向代理打开 Studio。")
    else:
        print(f"SSH 转发后浏览 http://127.0.0.1:{info['port']}/")
    print("使用 ./studio key 在当前终端查看专属访问码。不要复制给其他用户。")
    if info["mode"] == "portal":
        print("当前仅开启模型管理和工作流编辑，切换到 GPU 后请重新启动。")


def start(args):
    if found := live():
        banner(found)
        if found["web"] != args.web:
            print("服务已经运行。切换访问模式请先执行 ./studio stop。")
        return
    cmd = [PYTHON, str(Path(__file__).resolve()), "serve"]
    for flag in ("cpu", "web", "portal"):
        if getattr(args, flag):
            cmd.append("--" + flag)
    with (LOG / "launcher.log").open("a") as log:
        child = subprocess.Popen(
            cmd,
            cwd=ROOT,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    for _ in range(150):
        if child.poll() is not None:
            raise RuntimeError("启动失败，查看 " + str(LOG / "launcher.log"))
        details = live()
        if details and details["pid"] == child.pid and reachable(URL + "/healthz"):
            banner(details)
            if details["mode"] != "portal":
                print("引擎正在独立加载。运行 ./studio status 查看节点就绪状态。")
            return
        time.sleep(0.4)
    raise RuntimeError("Studio 未及时就绪，请查看 " + str(LOG / "studio.log"))


def stop(force):
    info = live()
    if not info:
        print("未检测到此实例的 Studio 进程")
        return
    if not force:
        state = call("GET", "/api/status")
        if (info.get("mode") != "portal" and state["active"]) or state["models"]["can_stop"]:
            raise RuntimeError("存在活动任务。先结束任务或明确指定 ./studio stop --force")
        if info.get("mode") != "portal":
            try:
                queue = call(
                    "GET", "/comfy/api/queue" if info.get("edition") == "int8" else "/comfy/queue"
                )
            except (OSError, ValueError, RuntimeError) as exc:
                raise RuntimeError(
                    "无法确认原生队列是否空闲，请稍后重试或明确指定 ./studio stop --force"
                ) from exc
            if queue.get("queue_running") or queue.get("queue_pending"):
                raise RuntimeError("原生 ComfyUI 仍有任务，请等待完成或明确指定 ./studio stop --force")
    os.kill(info["pid"], signal.SIGTERM)
    for _ in range(125):
        if not live():
            print("Studio 和附属 ComfyUI 已停止，实例计费仍需在平台关机。")
            return
        time.sleep(0.4)
    raise RuntimeError("请查看 launcher.log 检查停止进度")


def emit(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=2), flush=True)


def check_id(jid):
    if len(jid) != 32 or not all(c in "0123456789abcdef" for c in jid):
        raise ValueError("任务编号应为 32 位小写十六进制字符串")
    return jid


def fetch_result(jid, path):
    jid = check_id(jid)
    path = Path(path or (jid + ".mp4"))
    with session() as s, s.get(URL + "/api/tasks/" + jid + "/output", stream=True, timeout=90) as r:
        r.raise_for_status()
        with path.open("xb") as f:
            for data in r.iter_content(1024 * 1024):
                f.write(data)
    print("已保存", path)


def wait_result(jid, save=None):
    check_id(jid)
    last = None
    while True:
        j = call("GET", "/api/tasks/" + jid)
        label = f"{j['status']} · {j['step']} · {j['progress']}%"
        if label != last:
            print(label, flush=True)
            last = label
        if j["status"] == "done":
            emit(j["media"])
            if save:
                fetch_result(jid, save)
            return
        if j["status"] in ("error", "canceled"):
            raise RuntimeError(j["error"] or j["status"])
        time.sleep(2)


def await_engine():
    info = live()
    if not info or info["mode"] == "portal":
        return
    for attempt in range(90):
        state = call("GET", "/api/status")
        if state["registered"]:
            return
        if state["connected"]:
            raise RuntimeError("ComfyUI 已连接但节点未注册，请查看 " + str(LOG / "comfy.log"))
        if not live():
            raise RuntimeError("启动器已停止，请查看 " + str(LOG / "launcher.log"))
        if attempt % 8 == 0:
            print("引擎加载中，将自动等待注册…", flush=True)
        time.sleep(2)
    raise RuntimeError("等待引擎超时，请查看 " + str(LOG / "comfy.log"))


def main():
    parser = argparse.ArgumentParser(
        prog="./studio",
        description="MAGI-2 Preview Studio · ./studio weights --help 查看下载选项，./studio validate 校验工作流",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("serve", "start"):
        p = sub.add_parser(name, help="前台运行" if name == "serve" else "后台启动")
        p.add_argument(
            "--web", action="store_true", help="监听所有接口，只在受限网关或容器端口映射下使用"
        )
        mode = p.add_mutually_exclusive_group()
        mode.add_argument("--portal", action="store_true", help="只启动编辑与下载界面")
        mode.add_argument("--cpu", action="store_true", help="CPU 通道自检，不能执行 MAGI-2 生成")
    sub.add_parser("stop", help="停止本站进程").add_argument("--force", action="store_true")
    for name in ("key", "status", "history", "doctor"):
        sub.add_parser(name)
    for name in ("run", "probe"):
        p = sub.add_parser(name)
        if name == "run":
            p.add_argument("--prompt", required=True)
            p.add_argument("--name", default="")
            p.add_argument(
                "--copies", type=int, choices=range(1, 5), default=1, help="提交 1 到 4 个连续种子的任务"
            )
            p.add_argument("--image", type=Path)
            p.add_argument("--preset", choices=["draft", "standard", "refine"], default="draft")
            p.add_argument("--aspect", choices=["wide", "tall"], default="wide")
            p.add_argument("--seed", type=int)
            p.add_argument("--steps", type=int)
            p.add_argument("--negative", default="")
            p.add_argument("--encoder", choices=["cpu", "gpu"], default="gpu")
            p.add_argument("--seconds", type=float, default=10)
            p.add_argument("--guidance-video", type=float, default=5)
            p.add_argument("--guidance-audio", type=float, default=7)
            p.add_argument("--export", type=Path, help="仅导出 ComfyUI API 工作流文件")
        p.add_argument("--wait", action="store_true")
        p.add_argument("--save", type=Path)
    for name in ("get", "wait", "cancel", "save"):
        p = sub.add_parser(name)
        p.add_argument("id", type=check_id)
        if name in ("save", "wait"):
            p.add_argument("--save", type=Path)
    args = parser.parse_args()
    cmd = args.command
    standard_env()
    if cmd == "serve":
        serve(args)
    elif cmd == "start":
        start(args)
    elif cmd == "key":
        if not KEY.exists():
            raise RuntimeError("尚未启动服务")
        print(credentials())
    elif cmd == "stop":
        stop(args.force)
    elif cmd == "doctor":
        print("Python", sys.version.split()[0], "·", EDITION, "·", HOME)
        for d in (MODELS, HOME / "output"):
            print(d, "空闲 %.2f GB" % (shutil.disk_usage(d).free / 1e9))
        if gpu_present():
            subprocess.run(
                [
                    "nvidia-smi",
                    "--query-gpu=name,memory.total,memory.free,driver_version,compute_cap",
                    "--format=csv",
                ],
                check=True,
            )
        else:
            print("未检测到 NVIDIA GPU，适合准备权重")
        from models import inventory

        emit(inventory(MODELS))
    elif cmd == "status":
        emit(call("GET", "/api/status"))
    elif cmd == "history":
        emit(call("GET", "/api/tasks"))
    elif cmd == "get":
        emit(call("GET", "/api/tasks/" + args.id))
    elif cmd == "cancel":
        emit(call("POST", "/api/tasks/" + args.id + "/cancel"))
    elif cmd == "wait":
        wait_result(args.id, args.save)
    elif cmd == "save":
        fetch_result(args.id, args.save)
    elif cmd in ("probe", "run"):
        if cmd == "probe" or not args.export:
            await_engine()
        if cmd == "run":
            if EDITION in ("stream","24g") and args.steps is None:
                args.steps = 8
            data = {
                k: v
                for k, v in vars(args).items()
                if k not in ("command", "save", "wait", "export", "image", "copies")
            }
            if args.image:
                with args.image.open("rb") as f:
                    data["image"] = call(
                        "POST", "/api/upload/image", files={"image": (args.image.name, f)}
                    )["name"]
            if args.export:
                body = call("POST", "/api/workflow", json={"request": data})
                with args.export.open("x") as out:
                    json.dump(body, out, ensure_ascii=False, indent=2)
                print(args.export)
                return
            task = call(
                "POST",
                "/api/tasks",
                json={"request": data, "copies": args.copies},
                headers={"Idempotency-Key": secrets.token_hex(16)},
            )
        else:
            task = call("POST", "/api/probe")
        emit(task)
        if args.wait or args.save:
            items = task.get("tasks", [task])
            for i, j in enumerate(items):
                dest = args.save
                if dest and len(items) > 1:
                    dest = dest.with_name(dest.stem + "-" + str(i + 1) + dest.suffix)
                wait_result(j["task_id"], dest)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        sys.exit(f"Studio · {exc}")
