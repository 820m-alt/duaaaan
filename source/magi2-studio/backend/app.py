"""Authenticated, single-workspace Studio for the MAGI-2 Preview ComfyUI runtime."""

from __future__ import annotations

import asyncio
import contextlib
import fcntl
import io
import json
import os
import re
import secrets
import shutil
import sys
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

import httpx
from fastapi import (
    Depends,
    FastAPI,
    File,
    Header,
    HTTPException,
    Query,
    Request,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from tools import int4_mode
from tools.models import BUNDLED, EDITION, FILES, PAGED, inventory, job_inventory, mounted_candidates

from . import native_files, prompt_director, silent_video
from .editor import Drafts, editable
from .graph import Batch, Submission, graph, probe_graph
from .native import attach
from .runtime import Worker
from .store import TERMINAL, Jobs

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "frontend/dist"
HOME = Path(os.getenv("MAGI_HOME", ROOT / "runtime")).resolve()
STATE = HOME / "state"
INPUT = HOME / "input"
OUTPUT = HOME / "output"
WEIGHTS = Path(os.getenv("WEIGHTS_DIR", HOME / "models")).resolve()
COMFY_URL = os.getenv("COMFY_URL", "http://127.0.0.1:8188")
LOCAL = os.getenv("MAGI_LOCAL", "0") == "1"
MAX_UPLOAD = 16 * 1024 * 1024
VERSION = "1.1.0-rc.4"
assert EDITION in ("pro", "lite", "stream", "int8", "fitq", "24g")
for d in (INPUT, OUTPUT, STATE, HOME / "logs"):
    d.mkdir(parents=True, exist_ok=True)
TOKEN_PATH = STATE / "access.key"
if not TOKEN_PATH.exists():
    with os.fdopen(os.open(TOKEN_PATH, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as f:
        f.write(secrets.token_urlsafe(32) + "\n")
TOKEN = TOKEN_PATH.read_text().strip()
if len(TOKEN) < 30:
    raise RuntimeError("Studio access key is too short")
# A public workspace ID namespaces the browser's draft and cookie across rentals.
# The permanent operator key is never used as a cookie.
WORKSPACE_PATH = STATE / "workspace.id"
if not WORKSPACE_PATH.exists():
    with WORKSPACE_PATH.open("x") as f:
        f.write(uuid.uuid4().hex + "\n")
WORKSPACE = uuid.UUID(WORKSPACE_PATH.read_text().strip()).hex
COOKIE = "studio_sid_" + WORKSPACE
SESSION_LIFE = 24 * 60 * 60
SESSIONS: dict[str, float] = {}
for file in ("snowline.png", "boat.png", "tea.png"):
    if (DIST / file).exists() and not (INPUT / file).exists():
        shutil.copyfile(DIST / file, INPUT / file)
jobs = Jobs(STATE / "studio.sqlite3")
# No password or external endpoint is accepted from task parameters.
worker = Worker(jobs, COMFY_URL, OUTPUT, EDITION)
drafts = Drafts()
model_process = None
profile = {"status": {}, "time": 0.0}
status_lock = asyncio.Lock()
director_lock = asyncio.Lock()
DIRECTOR_ENDPOINT = os.getenv("STUDIO_DIRECTOR_ENDPOINT")
DIRECTOR_MODEL = os.getenv("STUDIO_DIRECTOR_MODEL")


@asynccontextmanager
async def lifespan(app):
    lock = (STATE / ".worker.lock").open("a")
    fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    tasks = (
        []
        if os.getenv("STUDIO_PORTAL") == "1"
        else [asyncio.create_task(worker.run()), asyncio.create_task(worker.events())]
    )
    try:
        yield
    finally:
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        if model_process and model_process.returncode is None:
            with contextlib.suppress(ProcessLookupError):
                model_process.terminate()
                await model_process.wait()
        await worker.client.aclose()
        lock.close()


app = FastAPI(
    title="MAGI-2 Preview Studio",
    version=VERSION,
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)


def correct_origin(request):
    origin = request.headers.get("origin")
    if not origin:
        return True
    try:
        u = urlsplit(origin)
        return (
            u.scheme in ("http", "https") and u.netloc.lower() == request.headers.get("host", "").lower()
        )
    except ValueError:
        return False


def allowed(request):
    if (
        LOCAL
        and request.client
        and request.client.host in ("127.0.0.1", "::1")
        and request.url.hostname in ("127.0.0.1", "localhost", "::1")
    ):
        return True
    raw = request.headers.get("authorization", "")
    if raw.startswith("Bearer "):
        return secrets.compare_digest(raw[7:].encode(), TOKEN.encode())
    sid = request.cookies.get(COOKIE)
    return bool(sid and SESSIONS.get(sid, 0) > time.monotonic())


@app.middleware("http")
async def guard(request: Request, call_next):
    if request.url.path.startswith("/api/"):
        if not correct_origin(request):
            return JSONResponse({"detail": "请求来源与服务地址不同"}, status_code=403)
        if request.url.path != "/api/session" and not allowed(request):
            return JSONResponse({"detail": "请使用启动终端的访问码登录"}, status_code=401)
        if request.method in ("POST", "PUT", "PATCH"):
            length = request.headers.get("content-length", "0")
            if not length.isdigit() or int(length) > MAX_UPLOAD + 65536:
                return JSONResponse({"detail": "文件或请求过大"}, status_code=413)
            if request.headers.get("transfer-encoding"):
                return JSONResponse({"detail": "请指定请求长度"}, status_code=411)
    response = await call_next(request)
    if request.url.path.startswith("/api/") or request.url.path == "/":
        response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    if request.url.path.startswith("/comfy/"):
        return response
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; media-src 'self' blob:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'self'"
    )
    return response


@app.get("/healthz")
def health():
    return {"ok": True, "version": VERSION}


class Login(BaseModel):
    key: str = Field(max_length=256)


@app.post("/api/session")
async def login(body: Login, request: Request):
    if not secrets.compare_digest(body.key.strip().encode(), TOKEN.encode()):
        raise HTTPException(401, "访问码不正确，请查看当前实例的启动终端")
    now = time.monotonic()
    for previous, deadline in list(SESSIONS.items()):
        if deadline <= now or previous == request.cookies.get(COOKIE):
            SESSIONS.pop(previous, None)
    while len(SESSIONS) >= 32:
        SESSIONS.pop(next(iter(SESSIONS)))
    session_id = secrets.token_urlsafe(32)
    SESSIONS[session_id] = now + SESSION_LIFE
    res = JSONResponse({"ok": True})
    res.set_cookie(
        COOKIE,
        session_id,
        max_age=SESSION_LIFE,
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https",
    )
    if request.cookies.get("studio_session") == TOKEN:
        res.delete_cookie("studio_session")
    return res


@app.delete("/api/session")
async def logout(request: Request):
    r = JSONResponse({"ok": True})
    SESSIONS.pop(request.cookies.get(COOKIE, ""), None)
    r.delete_cookie(COOKIE)
    if request.cookies.get("studio_session") == TOKEN:
        r.delete_cookie("studio_session")
    return r


def model_info():
    state = inventory(WEIGHTS)
    full = inventory(WEIGHTS, True)
    text = (
        inventory(WEIGHTS, files=[x for x in FILES if x["tier"] == "text"])
        if EDITION == "int8"
        else state
    )
    progress = {}
    try:
        progress = json.loads((WEIGHTS / ".progress.json").read_text())
    except (OSError, ValueError):
        pass
    downloading = False
    lock = WEIGHTS / ".fetch.lock"
    if lock.exists():
        try:
            with lock.open("r") as fp:
                fcntl.flock(fp.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            downloading = True
        except OSError:
            pass
    if not downloading and progress.get("stage") in ("下载", "校验", "校验已有模型"):
        progress.update(stage="暂停", mbps=0, remaining_seconds=None)
    try:
        free = shutil.disk_usage(WEIGHTS if WEIGHTS.exists() else WEIGHTS.parent).free
    except OSError:
        free = 0
    return {
        "base": state,
        "cache_candidates": list(mounted_candidates(WEIGHTS, FILES)),
        "text": text,
        "full": full,
        "progress": progress,
        "downloading": downloading,
        "free_bytes": free,
        "writable": os.getenv("MAGI_READONLY", "0") != "1"
        and os.access(WEIGHTS if WEIGHTS.exists() else WEIGHTS.parent, os.W_OK),
        "can_stop": bool(model_process and model_process.returncode is None),
    }


async def engine_info(refresh=False):
    async with status_lock:
        if not refresh and time.monotonic() - profile["time"] < 4:
            return profile["status"]
        info = dict(connected=False, registered=False, device=None, gpu_ok=False, comfy_version=None)
        if os.getenv("STUDIO_PORTAL") == "1":
            return info
        try:
            required = ["StudioAVProbe", "MAGI2Guider"]
            if EDITION == "stream":
                required.append("StudioPreviewEight")
            elif EDITION=="24g":
                required.extend(["StudioPreviewEight","StudioPreviewRoute24"])
            elif EDITION == "fitq":
                required.append("PreviewFITQLoader")
            elif EDITION == "int8":
                from .int8_graph import REQUIRED_NODES

                required = list(REQUIRED_NODES)
                if PAGED:
                    required.append(int4_mode.NODE)
            stats, *nodes = await asyncio.gather(
                worker.client.get("/system_stats", timeout=3.5),
                *(worker.client.get("/object_info/" + name, timeout=3.5) for name in required),
            )
            data = stats.raise_for_status().json()
            devs = data.get("devices", [])
            dev = next((v for v in devs if v.get("type") == "cuda"), devs[0] if devs else None)
            need = {"pro": 90, "lite": 28, "stream": 7, "int8": 28, "fitq": 7,"24g": 7}[EDITION]
            info.update(
                connected=True,
                registered=all(name in node.json() for name, node in zip(required, nodes, strict=True)),
                device=dev,
                comfy_version=data.get("system", {}).get("comfyui_version"),
                gpu_ok=bool(
                    dev and dev.get("type") == "cuda" and dev.get("vram_total", 0) >= need * 2**30
                ),
            )
        except (httpx.HTTPError, ValueError):
            pass
        profile.update(status=info, time=time.monotonic())
        return info


DEMO_DIR = ROOT / "resources/samples" / EDITION


def samples():
    rows = []
    for slug in ("snowline", "boat", "tea", "text"):
        try:
            path = DEMO_DIR / (slug + ".mp4")
            meta = json.loads((DEMO_DIR / (slug + ".json")).read_text())
            if (
                meta["edition"] == EDITION
                and not path.is_symlink()
                and path.stat().st_size == meta["media"]["bytes"]
            ):
                rows.append({"slug": slug, **meta})
        except (ValueError, KeyError, OSError):
            continue
    return rows


@app.get("/api/samples/{slug}")
def sample_clip(slug: str, download: bool = False):
    if slug not in [x["slug"] for x in samples()]:
        raise HTTPException(404, "未找到此样片")
    return FileResponse(
        DEMO_DIR / (slug + ".mp4"),
        media_type="video/mp4",
        filename=f"MAGI-2-{EDITION}-{slug}.mp4",
        content_disposition_type="attachment" if download else "inline",
    )


@app.get("/api/status")
@app.get("/api/comfy/status")
async def status():
    eng = await engine_info()
    models = await run_in_threadpool(model_info)
    s4_valid = int4_mode.verified(HOME) if PAGED else False
    ready = (
        eng["registered"] and eng["gpu_ok"] and not models["text"]["missing"] and (not PAGED or s4_valid)
    )
    return {
        **eng,
        "workspace": WORKSPACE,
        "director_rewrite": prompt_director.configured(DIRECTOR_ENDPOINT, DIRECTOR_MODEL),
        "expert_int4": PAGED,
        "int4_verified": s4_valid,
        "edition": EDITION,
        "bundled_adapter": BUNDLED,
        "sampling_steps":[8,16,32,50,100] if EDITION=="24g" else None,
        "nd_attention":os.getenv("STUDIO_ND_ATTN","stock") if EDITION=="24g" else None,
        "nd_text_memory":os.getenv("STUDIO_ND_QWEN_MEMORY","mmap") if EDITION=="24g" else None,
        "stream_allocator_cap_gib": os.getenv("STREAM_LIMIT_GIB") if EDITION == "stream" else os.getenv("MAGI24_LIMIT_GIB") if EDITION=="24g" else None,
        "stream_profile": os.getenv("MAGI2_VRAM") if EDITION in ("stream", "fitq","24g") else None,
        "fitq_allocator_cap_gib": os.getenv("FITQ_LIMIT_GIB") if EDITION == "fitq" else None,
        "fitq_fast": os.getenv("PREVIEW_FITQ_FAST") == "1" if EDITION == "fitq" else False,
        "version": VERSION,
        "models": models,
        "ready": ready,
        "ws": worker.ws_ready,
        "active": jobs.count(),
        "total": jobs.count(False),
        "local": LOCAL,
        "example": (INPUT / "snowline.png").is_file(),
        "samples": [] if PAGED else samples(),
    }


class FetchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["download", "verify", "link"] = "download"
    source: Literal["cn", "hf"] = "cn"
    refiner: bool = False
    text_only: bool = False


@app.post("/api/models")
async def start_fetch(body: FetchRequest):
    global model_process
    info = model_info()
    if not info["writable"]:
        raise HTTPException(403, "权重卷为只读，请在主机下载或校验")
    if jobs.count() or info["downloading"] or info["can_stop"]:
        raise HTTPException(409, "请等待现有任务结束")
    if body.text_only and EDITION != "int8":
        raise HTTPException(422, "仅 INT8 版可单独下载文生权重")
    if body.mode == "download":
        selected = [f for f in FILES if not body.text_only or f.get("tier") in ("text", "refiner")]
        budget = inventory(WEIGHTS, body.refiner, files=selected)
        gap = budget["required_free_bytes"] - info["free_bytes"]
        if gap > 0:
            raise HTTPException(
                409, f"磁盘还需至少 {gap / 1e9:.2f} GB 可用空间，已含 3 GiB 余量。未启动下载。"
            )
    WEIGHTS.mkdir(parents=True, exist_ok=True)
    args = [
        sys.executable,
        str(ROOT / "tools/models.py"),
        "--root",
        str(WEIGHTS),
        "--source",
        body.source,
    ]
    if body.refiner:
        args += ["--refiner"]
    if body.text_only:
        args += ["--only", "text"]
    if body.mode == "verify":
        args += ["--verify"]
    if body.mode == "link":
        args += ["--link-cache"]
    with (HOME / "logs/models.log").open("a") as log:
        model_process = await asyncio.create_subprocess_exec(*args, stdout=log, stderr=log)
    return {"started": True}


@app.post("/api/models/stop")
async def stop_fetch():
    if not model_process or model_process.returncode is not None:
        raise HTTPException(409, "此服务没有启动下载任务")
    model_process.terminate()
    await model_process.wait()
    return {"stopped": True}


def normalize(raw: bytes):
    filename = uuid.uuid4().hex + ".png"
    try:
        with Image.open(io.BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as im:
            if (
                im.width * im.height > 16_000_000
                or min(im.size) < 16
                or max(im.size) > 8192
                or getattr(im, "is_animated", False)
            ):
                raise ValueError
            frame = ImageOps.exif_transpose(im).convert("RGB")
            frame.info.clear()
            frame.save(INPUT / filename, format="PNG")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise HTTPException(
            422,
            "使用静态 PNG、JPEG 或 WebP，长边最多 8192 像素，总计不超过 1600 万像素",
        ) from None
    return {"name": filename, "width": frame.width, "height": frame.height}


@app.post("/api/upload/image")
async def upload_image(image: UploadFile = File(...)):
    raw = await image.read(MAX_UPLOAD + 1)
    await image.close()
    if len(raw) > MAX_UPLOAD:
        raise HTTPException(413, "首帧限 16 MB")
    return await run_in_threadpool(normalize, raw)


def valid_image(name):
    if not re.fullmatch(r"(?:[a-f0-9]{32}|snowline|boat|tea)\.png", name):
        return False
    path = INPUT / name
    return path.is_file() and not path.is_symlink()


@app.get("/api/inputs/{name}")
def preview_input(name: str):
    if not valid_image(name):
        raise HTTPException(404, "首帧文件不存在")
    return FileResponse(INPUT / name, media_type="image/png")


def compose(body, jid):
    job = body.request
    if EDITION=="24g" and job._auto_steps:
        job.steps=8
    if EDITION == "stream":
        if job._auto_steps:
            job.steps = 8
        job.guidance_video = job.guidance_audio = 1.0
        if job.preset != "refine":
            job.negative = ""
    if job.image and not valid_image(job.image):
        raise HTTPException(422, "找不到首帧，请重新上传")
    if job.image:
        with Image.open(INPUT / job.image) as im:
            if min(im.size) * max(job.base_size()) < 32 * max(im.size):
                raise HTTPException(
                    422, "首帧比例过窄，当前档位下短边不足 32 像素。请裁剪图片或提高生成档位。"
                )
    try:
        prompt = graph(job, jid, EDITION)
        return int4_mode.switch_graph(prompt) if PAGED else prompt
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


class DirectorRequest(BaseModel):
    """A draft never carries a file path, a model identifier, or a rendering job."""

    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    prompt: str = Field(min_length=1, max_length=prompt_director.MAX_PROMPT)
    seconds: float = Field(10, ge=1, le=10, multiple_of=0.5)
    image: bool = False
    language: Literal["auto", "zh", "zh-Hant", "en"] = "auto"
    action: Literal["local", "rewrite"] = "local"


@app.post("/api/director")
async def storyboard(body: DirectorRequest):
    """Return an editable preview, without submitting a job or changing the workspace."""
    if EDITION == "pro" and body.seconds != 10:
        raise HTTPException(422, "Pro 的片长固定为 10 秒")
    try:
        if body.action == "local":
            return await run_in_threadpool(prompt_director.direct, **body.model_dump())
        if not prompt_director.configured(DIRECTOR_ENDPOINT, DIRECTOR_MODEL):
            raise HTTPException(409, "未配置本机改写服务，请先使用规则拆分")
        if director_lock.locked():
            raise HTTPException(429, "本机模型正在改写，请稍后重试或使用规则拆分")
        async with director_lock:
            return await run_in_threadpool(
                prompt_director.direct,
                **body.model_dump(),
                endpoint=DIRECTOR_ENDPOINT,
                model=DIRECTOR_MODEL,
            )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/workflow")
def preview_graph(body: Submission):
    return {"prompt": compose(body, "export")}


@app.post("/api/editor")
async def to_editor(body: Submission):
    draft_id = uuid.uuid4().hex[:12]
    prompt = compose(body, "draft-" + draft_id)
    prompt["14"]["inputs"]["filename_prefix"] = "PreviewStudio/" + draft_id
    ui = editable(body.request, prompt, EDITION)
    identifier = drafts.put(ui)
    return {
        "url": "/comfy/?template=" + identifier + "&source=MAGI2Studio",
        "workflow": ui,
        "expires_in": drafts.lifetime,
        "seed": body.request.seed,
    }


@app.get("/comfy/api/workflow_templates/MAGI2Studio/{identifier}.json")
async def editor_template(identifier: str, request: Request):
    if (
        not correct_origin(request)
        or not allowed(request)
        or request.headers.get("sec-fetch-site") == "cross-site"
    ):
        raise HTTPException(401, "请先登录 Studio")
    data = drafts.get(identifier)
    if not data:
        raise HTTPException(404, "临时工作流已过期，请从 Studio 再次打开")
    return JSONResponse(data, headers={"Cache-Control": "private, no-store"})


def get_job(jid, full=False):
    job = jobs.one(jid, include_graph=full)
    if not job:
        raise HTTPException(404, "找不到该任务")
    return job


def result(job):
    return {
        "task_id": job["id"],
        "prompt_id": job["prompt_id"],
        "status": job["status"],
    }


@app.post("/api/recipe")
def validate_recipe(body: Submission):
    compose(body, "validate")
    return {"request": body.request.model_dump()}


def results(rows):
    tasks = [result(row) for row in rows]
    return {**tasks[0], "tasks": tasks, "count": len(tasks)}


@app.post("/api/tasks", status_code=202)
async def submit(body: Batch, idempotency_key: str | None = Header(None, max_length=96)):
    # Use the submitted fields before automatic seed generation for idempotence.
    spec = json.dumps(body.model_dump(exclude_unset=True), sort_keys=True)
    if body.request.seed is not None and getattr(body.request, "auto_seed", False):
        spec_data = json.loads(spec)
        spec_data["request"].pop("seed", None)
        spec = json.dumps(spec_data, sort_keys=True)
    eng = await engine_info()
    try:
        previous = jobs.replay(idempotency_key, spec)
        if previous:
            return results(previous)
        rows = []
        for entry in body.entries():
            jid = uuid.uuid4().hex
            workflow = compose(Submission(request=entry), jid)
            rows.append((jid, entry.model_dump(), workflow))
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    if not eng["connected"] or not eng["registered"]:
        raise HTTPException(503, "引擎未连接或缺少节点，请先运行环境自检")
    if not eng["gpu_ok"]:
        raise HTTPException(409, "需要合适的 NVIDIA GPU，请检查实例规格和开机模式")
    if PAGED and not int4_mode.verified(HOME):
        raise HTTPException(409, "INT4 分片缺失或已经改变。请重新执行 ./studio int4 verify")
    needed = job_inventory(WEIGHTS, body.request, EDITION)
    if needed["missing"]:
        raise HTTPException(409, f"还有 {len(needed['missing'])} 个权重文件待下载或校验")
    if shutil.disk_usage(OUTPUT).free < 1024**3:
        raise HTTPException(409, "结果盘空闲不足 1 GiB，请清理或扩容")
    try:
        submitted = jobs.batch(rows, idempotency_key or None, spec)
    except OverflowError as exc:
        raise HTTPException(429, "当前队列容不下整个批次，请减少数量或稍后再试") from exc
    worker.wake.set()
    return results(submitted)


@app.post("/api/probe", status_code=202)
async def probe():
    if not (await engine_info(True))["registered"]:
        raise HTTPException(503, "请确认 ComfyUI 和自检节点已启动。无卡下载模式只提供模型管理")
    if jobs.count():
        raise HTTPException(409, "请等队列空闲再运行自检")
    jid = uuid.uuid4().hex
    job = jobs.create(
        jid,
        "probe",
        {
            "name": "通道自检 · 色条",
            "prompt": "验证 MAGI 潜变量、静音音轨和 MP4 封装。此片段没有使用生成权重。",
        },
        probe_graph(jid, EDITION),
    )
    worker.wake.set()
    return result(job)


@app.get("/api/native-files")
def native_movies(request: Request, limit: int = Query(24, ge=1, le=60), offset: int = Query(0, ge=0)):
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "请从当前工作区访问")
    return native_files.list_files(OUTPUT, WORKSPACE, limit, offset)


class NativeMovieResponse(StreamingResponse):
    """Pin the verified descriptor through playback, even if the client aborts a seek."""

    def __init__(self, stream, start, stop, status_code, headers):
        self.stream = stream

        def chunks():
            pos = start
            while pos < stop:
                block = os.pread(stream.fileno(), min(stop - pos, 256 * 1024), pos)
                if not block:
                    break
                pos += len(block)
                yield block

        super().__init__(chunks(), status_code, headers, media_type="video/mp4")

    async def __call__(self, scope, receive, send):
        with self.stream:
            await super().__call__(scope, receive, send)


@app.api_route("/api/native-files/{key}", methods=["GET", "HEAD"])
def download_native_movie(request: Request, key: str, preview: bool = False):
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "请从当前工作区访问")
    result = native_files.find_file(OUTPUT, WORKSPACE, key)
    if result is None:
        raise HTTPException(404, "影片不存在或已改变，请刷新列表")
    stream, size = result
    with contextlib.ExitStack() as cleanup:
        cleanup.callback(stream.close)
        disposition = "inline" if preview else "attachment"
        etag = f'"{key}"'
        headers = {
            "Accept-Ranges": "bytes",
            "ETag": etag,
            "Cross-Origin-Resource-Policy": "same-origin",
            "Content-Disposition": f'{disposition}; filename="magi2-{key}.mp4"',
        }
        if request.method == "HEAD":
            headers["Content-Length"] = str(size)
            return Response(media_type="video/mp4", headers=headers)
        interval = None
        if request.headers.get("if-range", etag) == etag:
            try:
                interval = native_files.single_range(request.headers.getlist("range"), size)
            except ValueError:
                headers["Content-Range"] = f"bytes */{size}"
                return Response(status_code=416, headers=headers)
        start, stop = interval or (0, size)
        if interval:
            headers["Content-Range"] = f"bytes {start}-{stop - 1}/{size}"
        headers["Content-Length"] = str(stop - start)
        response = NativeMovieResponse(stream, start, stop, 206 if interval else 200, headers)
        cleanup.pop_all()  # The response now owns the descriptor.
        return response


@app.get("/api/tasks")
def listing(limit: int = Query(60, ge=1, le=100), offset: int = Query(0, ge=0)):
    return jobs.summary(limit, offset)


@app.get("/api/tasks/{jid}")
def detail(jid: str):
    return get_job(jid)


@app.get("/api/tasks/{jid}/workflow")
def saved_graph(jid: str):
    return {"prompt": get_job(jid, True)["graph"]}


@app.get("/api/tasks/{jid}/output")
def output(jid: str, download: bool = False):
    job = get_job(jid)
    if not job.get("media"):
        raise HTTPException(404, "此任务没有可用的视频")
    path = (OUTPUT / "Studio" / job["media"]["filename"]).resolve()
    if path.parent != OUTPUT / "Studio" or not path.is_file():
        raise HTTPException(410, "结果已移走或磁盘已释放，参数仍保留")
    name = f"MAGI-2-{'test' if job['kind'] == 'probe' else EDITION}-{jid[:8]}.mp4"
    return FileResponse(
        path,
        media_type="video/mp4",
        filename=name,
        content_disposition_type="attachment" if download else "inline",
    )


def silent_export(request: Request, jid: str):
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "请从当前工作区访问")
    with silent_video.export(OUTPUT, STATE, get_job(jid)) as prepared:
        yield prepared


@app.get("/api/tasks/{jid}/output/silent")
def silent_download(jid: str, prepared=Depends(silent_export)):
    stream, size = prepared
    headers = {
        "Content-Length": str(size),
        "Content-Disposition": f'attachment; filename="MAGI-2-{EDITION}-{jid[:8]}-silent.mp4"',
        "Cross-Origin-Resource-Policy": "same-origin",
    }
    return NativeMovieResponse(stream, 0, size, 200, headers)


@app.post("/api/tasks/{jid}/cancel")
async def cancel(jid: str):
    job = get_job(jid)
    if job["status"] in TERMINAL:
        return job
    try:
        return await worker.cancel(job)
    except httpx.HTTPError as exc:
        raise HTTPException(502, "引擎未确认取消，请查看队列") from exc


@app.delete("/api/tasks/{jid}")
def archive(jid: str):
    get_job(jid)
    if not jobs.archive(jid):
        raise HTTPException(409, "请先停止任务")
    return {"archived": jid, "files_deleted": False}


@app.websocket("/ws/progress")
async def ws_progress(ws: WebSocket):
    if not correct_origin(ws) or not allowed(ws):
        await ws.close(code=1008)
        return
    await ws.accept()
    seen = -1
    last = time.monotonic()
    try:
        while True:
            if seen != jobs.changed:
                seen = jobs.changed
                await ws.send_json(
                    {
                        "tasks": jobs.summary(),
                        "active": jobs.count(),
                        "total": jobs.count(False),
                    }
                )
                last = time.monotonic()
            elif time.monotonic() - last > 12:
                await ws.send_json({"ping": True})
                last = time.monotonic()
            try:
                msg = await asyncio.wait_for(ws.receive(), timeout=0.45)
                if msg["type"] == "websocket.disconnect":
                    break
            except TimeoutError:
                pass
    except (WebSocketDisconnect, RuntimeError):
        pass


attach(app, worker, allowed, correct_origin)

if DIST.exists():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="studio")
