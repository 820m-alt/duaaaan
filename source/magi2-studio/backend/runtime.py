from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from pathlib import Path

import httpx
import websockets

from .graph import STAGES
from .store import TERMINAL, Jobs

log = logging.getLogger("uvicorn.error")


def history_error(h):
    status = h.get("status") or {}
    for item in reversed(status.get("messages") or []):
        if isinstance(item, list) and len(item) > 1 and isinstance(item[1], dict):
            if item[0] == "execution_interrupted":
                return "canceled", "任务已中止"
            if item[0] == "execution_error":
                return "error", str(item[1].get("exception_message") or "节点执行出错")[:800]
    if status.get("status_str") == "error":
        return "error", "ComfyUI 返回错误，请查看 comfy.log"
    return None


def video_file(h, jid, root):
    expected = (root / "Studio").resolve()
    if expected.parent != root.resolve():
        return None
    # ComfyUI 0.46 SaveVideo returns images, VHS may return gifs.
    for out in (h.get("outputs") or {}).values():
        for key in ("images", "videos", "gifs"):
            for entry in out.get(key, []) or []:
                if not isinstance(entry, dict) or entry.get("type", "output") != "output":
                    continue
                name = entry.get("filename") or ""
                if not name.startswith(jid + "_") or Path(name).name != name or not name.endswith(".mp4"):
                    continue
                if entry.get("subfolder", "").strip("/") != "Studio":
                    continue
                path = (expected / name).resolve()
                if path.parent == expected and path.is_file() and path.stat().st_size > 0:
                    return path
    return None


def inspect_mp4(p):
    import av

    with av.open(str(p)) as container:
        if not container.streams.video or not container.streams.audio:
            raise ValueError("缺少视频或音轨，请检查 SaveVideo 和音频 VAE")
        video, audio = container.streams.video[0], container.streams.audio[0]
        first = next(container.decode(video), None)
        if first is None:
            raise ValueError("MP4 未能解码首帧")
        return dict(
            filename=p.name,
            bytes=p.stat().st_size,
            width=video.width,
            height=video.height,
            seconds=round((container.duration or 0) / av.time_base, 3),
            fps=round(float(video.average_rate or 0), 3),
            video=video.codec_context.name,
            audio=audio.codec_context.name,
            sample_rate=audio.codec_context.sample_rate,
            frames=video.frames,
        )


class Worker:
    def __init__(self, jobs: Jobs, url: str, outputs: Path, edition: str = "pro"):
        self.stages = STAGES
        if edition == "stream":
            self.stages = {**STAGES, "5": "加载 8-NFE 适配器与单分支引导"}
        if edition=="24g":
            self.stages={**STAGES,"5":"准备 24GB 采样模式"}
        if edition == "fitq":
            self.stages = {**STAGES, "1": "加载 FITQ 分层模型", "22": "整理显存供精修使用"}
        if edition == "int8":
            from .int8_graph import STAGES as int8_stages

            self.stages = int8_stages
            from tools.int4_mode import enabled

            if enabled():
                self.stages = {**self.stages, "1": "读取 G16 专家权重并核验分片"}
        self.jobs = jobs
        self.url = url.rstrip("/")
        self.api_url = self.url + ("/api" if edition == "int8" else "")
        self.outputs = outputs
        self.client_id = "studio-" + uuid.uuid4().hex
        self.ws_ready = False
        self.missing = {}
        self.wake = asyncio.Event()
        self.client = httpx.AsyncClient(base_url=self.api_url, timeout=12, trust_env=False)

    async def events(self):
        uri = self.api_url.replace("http", "ws", 1) + "/ws?clientId=" + self.client_id
        while True:
            try:
                async with websockets.connect(
                    uri,
                    open_timeout=6,
                    close_timeout=3,
                    max_size=32 * 1024**2,
                    proxy=None,
                ) as sock:
                    self.ws_ready = True
                    async for raw in sock:
                        if isinstance(raw, str):
                            msg = json.loads(raw)
                            self.apply(msg.get("type"), msg.get("data") or {})
            except (Exception,) as exc:
                log.debug("Engine progress channel: %s", type(exc).__name__)
            finally:
                self.ws_ready = False
            await asyncio.sleep(3)

    def apply(self, event, data):
        pid = data.get("prompt_id")
        if not pid:
            return
        job = self.jobs.one(pid=pid)
        if not job or job["status"] in TERMINAL or job["status"] == "canceling":
            return
        jid = job["id"]
        nid = str(data.get("node", ""))
        if event == "execution_start":
            self.jobs.update(jid, status="running", step="准备节点")
        elif event == "executing":
            if data.get("node") is None:
                self.jobs.update(jid, status="finalizing", step="核验输出")
                self.wake.set()
            else:
                self.jobs.update(jid, status="running", step=self.stages.get(nid, "执行节点 " + nid))
        elif event == "progress":
            value = int(data.get("value", 0))
            total = max(1, int(data.get("max", 1)))
            text = f"{self.stages.get(nid, '执行中')} · {value}/{total}"
            kwargs = {}
            if nid in ("9", "20", ""):
                ratio = min(1, max(0, value / total))
                refine = job["params"].get("preset") == "refine"
                lo, hi = (76, 96) if nid == "20" else (3, 76 if refine else 96)
                kwargs["progress"] = max(job["progress"], round(lo + (hi - lo) * ratio))
            self.jobs.update(jid, status="running", step=text, **kwargs)
        elif event == "execution_interrupted":
            self.jobs.update(jid, status="canceled", step="已中止")
        elif event == "execution_error":
            self.jobs.update(
                jid,
                status="error",
                step="运行失败",
                error=str(data.get("exception_message", "节点执行错误"))[:800],
            )
        elif event == "execution_success":
            self.jobs.update(jid, status="finalizing", step="核验输出", progress=99)
            self.wake.set()

    async def dispatch(self, job):
        jid = job["id"]
        self.jobs.update(jid, status="dispatching", step="提交至 ComfyUI", started=time.time())
        try:
            resp = await self.client.post(
                "/prompt",
                json={
                    "prompt": job["graph"],
                    "client_id": self.client_id,
                    "prompt_id": job["prompt_id"],
                },
                timeout=45,
            )
            if resp.status_code >= 400:
                detail = resp.text[:550]
                try:
                    data = resp.json()
                    detail = (
                        str(data.get("error", {}).get("message", ""))
                        + " "
                        + json.dumps(data.get("node_errors"), ensure_ascii=False)
                    )[:720]
                except (ValueError, AttributeError):
                    pass
                self.jobs.update(jid, status="error", step="节点校验失败", error=detail)
                return
            if resp.json().get("prompt_id") != job["prompt_id"]:
                self.jobs.update(
                    jid,
                    status="error",
                    step="服务版本不匹配",
                    error="ComfyUI 未采用指定的任务编号，检查固定版本",
                )
                return
            if self.jobs.one(jid)["status"] == "dispatching":
                self.jobs.update(jid, status="running", step="等待执行节点")
        except (httpx.ConnectError, httpx.ConnectTimeout):
            # A failed connection never sent /prompt. Keep this item queued while
            # the engine starts. Never retry read/write timeouts after submission.
            self.jobs.update(jid, status="queued", started=None, step="等待引擎连接")
        except (httpx.HTTPError, ValueError):
            # A timeout does not prove rejection. Reconcile by ID, never double-spend.
            self.jobs.update(jid, step="等待引擎确认，避免重复提交")

    async def reconcile(self, job):
        pid, jid = job["prompt_id"], job["id"]
        resp = await self.client.get("/history/" + pid)
        resp.raise_for_status()
        h = resp.json().get(pid)
        if h:
            self.missing.pop(pid, None)
            failure = history_error(h)
            if failure:
                state, detail = failure
                self.jobs.update(
                    jid,
                    status=state,
                    step="任务结束",
                    error=detail if state == "error" else "",
                )
                return
            if h.get("status", {}).get("completed"):
                path = video_file(h, jid, self.outputs)
                if not path:
                    self.jobs.update(
                        jid,
                        status="error",
                        step="输出丢失",
                        error="引擎已结束，但未找到该任务的 MP4，检查共享输出目录",
                    )
                    return
                try:
                    media = await asyncio.to_thread(inspect_mp4, path)
                except Exception as e:
                    self.jobs.update(jid, status="error", step="视频核验失败", error=str(e)[:360])
                    return
                self.jobs.update(jid, status="done", step="已封装音画，请预览", progress=100, media=media)
                return
        q = (await self.client.get("/queue")).raise_for_status().json()
        in_queue = any(
            len(e) > 1 and e[1] == pid for k in ("queue_pending", "queue_running") for e in q.get(k, [])
        )
        if in_queue:
            self.missing.pop(pid, None)
            if job["status"] == "dispatching":
                self.jobs.update(jid, status="running", step="引擎已接收")
            return
        missing_for = time.monotonic() - self.missing.setdefault(pid, time.monotonic())
        if job["status"] == "canceling" and missing_for > 2:
            self.jobs.update(jid, status="canceled", step="已中止")
        elif missing_for > 45:
            self.jobs.update(
                jid,
                status="error",
                step="任务中断",
                error="引擎重启或队列已丢失。未自动重跑，可手动复用参数",
            )

    async def cancel(self, job):
        if job["status"] == "queued":
            self.jobs.update(job["id"], status="canceled", step="已取消")
        elif job["status"] not in TERMINAL:
            res = await self.client.post(f"{self.url}/api/jobs/{job['prompt_id']}/cancel")
            if res.raise_for_status().json().get("cancelled"):
                self.jobs.update(job["id"], status="canceling", step="正在中止")
            else:
                await self.reconcile(job)
        self.wake.set()
        return self.jobs.one(job["id"])

    async def run(self):
        while True:
            self.wake.clear()
            try:
                current = self.jobs.next(True)
                if current:
                    await self.reconcile(current)
                elif queued := self.jobs.next(False):
                    await self.dispatch(queued)
            except (httpx.HTTPError, ValueError) as e:
                log.debug("Reconciling engine state: %s", type(e).__name__)
            except Exception:
                log.exception("Studio worker")
            try:
                await asyncio.wait_for(self.wake.wait(), timeout=2)
            except TimeoutError:
                pass
