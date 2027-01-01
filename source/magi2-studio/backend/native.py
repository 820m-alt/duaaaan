"""Serve the stock ComfyUI web app under /comfy/ on the authenticated Studio origin.
The browser only talks to this origin. The target is the launcher's private loopback engine.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
from urllib.parse import urlsplit

import httpx
import websockets
from fastapi import HTTPException, Request, WebSocket
from fastapi.responses import RedirectResponse, StreamingResponse
from starlette.background import BackgroundTask

# The Studio cookie and Bearer value are never forwarded to the node backend.
FORWARD = {
    "content-length",
    "content-type",
    "accept",
    "accept-language",
    "range",
    "if-none-match",
    "if-range",
    "if-modified-since",
    "cache-control",
    "comfy-user",
}
RETURN = {
    "content-type",
    "content-length",
    "content-encoding",
    "content-range",
    "accept-ranges",
    "content-disposition",
    "cache-control",
    "etag",
    "last-modified",
    "content-security-policy",
    "cross-origin-opener-policy",
    "cross-origin-embedder-policy",
    "cross-origin-resource-policy",
    "vary",
}


def attach(app, worker, allowed, correct_origin):
    endpoint = urlsplit(worker.url)
    if (
        endpoint.scheme != "http"
        or endpoint.hostname not in ("127.0.0.1", "localhost", "::1")
        or endpoint.path not in ("", "/")
    ):
        raise RuntimeError("COMFY_URL must reference the private local engine")
    root = httpx.URL(worker.url)

    def authorized(req):
        return correct_origin(req) and req.headers.get("sec-fetch-site") != "cross-site" and allowed(req)

    @app.get("/comfy")
    async def slash():
        return RedirectResponse("/comfy/", 307)

    @app.api_route(
        "/comfy/{resource:path}", methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]
    )
    async def proxy(resource: str, request: Request):
        if not authorized(request):
            if resource == "" and request.method == "GET":
                return RedirectResponse("/", 303)
            raise HTTPException(401, "请先登录 Studio")
        if os.getenv("STUDIO_PORTAL") == "1":
            raise HTTPException(503, "仅模型管理模式。请在 GPU 模式启动引擎")
        if (
            any(s in (".", "..") for s in resource.split("/"))
            or resource.startswith("/")
            or "\\" in resource
            or "\x00" in resource
        ):
            raise HTTPException(400, "路径无效")
        raw = request.scope["raw_path"]
        if not raw.startswith(b"/comfy/"):
            raise HTTPException(400, "路径前缀无效")
        query = request.scope.get("query_string", b"")
        target = root.copy_with(raw_path=raw[6:] + (b"?" + query if query else b""))
        headers = {k: v for k, v in request.headers.items() if k.lower() in FORWARD}
        headers["accept-encoding"] = "identity"
        size = headers.get("content-length", "0")
        if not size.isdigit() or int(size) > 100 * 1024 * 1024 + 65536:
            raise HTTPException(413, "超过原生界面上传限制")
        if request.headers.get("transfer-encoding"):
            raise HTTPException(411, "请使用带长度的上传")
        stream = request.stream() if int(size) > 0 else None
        req = worker.client.build_request(
            request.method,
            target,
            headers=headers,
            content=stream,
            timeout=httpx.Timeout(180.0, connect=5.0),
        )
        try:
            response = await worker.client.send(req, stream=True, follow_redirects=False)
        except httpx.HTTPError as exc:
            raise HTTPException(503, "原生引擎正在启动或不可用，请返回创作台检查状态") from exc
        safe = {k: v for k, v in response.headers.items() if k.lower() in RETURN}
        if "location" in response.headers:
            redirect = urlsplit(response.headers["location"])
            if redirect.netloc or redirect.scheme:
                await response.aclose()
                raise HTTPException(502, "不允许跳转到外部站点")
            safe["location"] = (
                "/comfy/" + redirect.path.lstrip("/") + ("?" + redirect.query if redirect.query else "")
            )
        if not resource or resource.startswith(("api/", "view", "userdata", "history")):
            safe["cache-control"] = "no-store"
        return StreamingResponse(
            response.aiter_raw(),
            status_code=response.status_code,
            headers=safe,
            background=BackgroundTask(response.aclose),
        )

    @app.websocket("/comfy/ws")
    async def native_socket(browser: WebSocket):
        if not authorized(browser) or os.getenv("STUDIO_PORTAL") == "1":
            await browser.close(code=1008)
            return
        q = browser.scope.get("query_string", b"").decode("ascii", "strict")
        if len(q) > 2048:
            await browser.close(code=1008)
            return
        url = worker.url.replace("http://", "ws://", 1) + "/ws" + ("?" + q if q else "")
        try:
            async with websockets.connect(
                url, proxy=None, open_timeout=6, close_timeout=3, max_size=32 * 1024 * 1024
            ) as upstream:
                await browser.accept()

                async def to_engine():
                    while True:
                        msg = await browser.receive()
                        if msg["type"] == "websocket.disconnect":
                            return
                        await upstream.send(
                            msg.get("text") if msg.get("text") is not None else msg.get("bytes", b"")
                        )

                async def to_view():
                    async for packet in upstream:
                        if isinstance(packet, bytes):
                            await browser.send_bytes(packet)
                        else:
                            await browser.send_text(packet)

                pipes = {asyncio.create_task(to_engine()), asyncio.create_task(to_view())}
                try:
                    await asyncio.wait(pipes, return_when=asyncio.FIRST_COMPLETED)
                finally:
                    for task in pipes:
                        task.cancel()
                    await asyncio.gather(*pipes, return_exceptions=True)
                with contextlib.suppress(RuntimeError, OSError):
                    await browser.close()
        except (OSError, websockets.WebSocketException, TimeoutError):
            with contextlib.suppress(RuntimeError):
                await browser.close(code=1011)
