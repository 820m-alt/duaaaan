# SPDX-License-Identifier: MIT
# Copyright 2027 820m-alt and contributors
"""Optional ComfyUI entry point, installed as custom_nodes/duaaaan_h3/__init__.py."""
import asyncio
import os

from aiohttp import web
import folder_paths
import nodes
from server import PromptServer

from . import desk

WEB_DIRECTORY = "./web"
NODE_CLASS_MAPPINGS = {}
routes = PromptServer.instance.routes


@routes.get("/duaaaan-h3/{filename}")
async def editor_file(request):
    name = request.match_info["filename"]
    if name not in desk.ASSETS:
        raise web.HTTPNotFound()
    data, kind = desk.asset(name)
    return web.Response(body=data, headers={**desk.HEADERS, "Content-Type": kind})


@routes.post("/duaaaan-h3/action")
async def change(request):
    if not desk.accept(request.headers.get("Origin"), request.host,
                       request.headers.get("X-H3-Desk"), request.content_type):
        raise web.HTTPForbidden()
    if not request.content_length or request.content_length > desk.LIMIT:
        raise web.HTTPRequestEntityTooLarge(max_size=desk.LIMIT, actual_size=request.content_length or 0)
    raw = await request.content.readexactly(request.content_length)
    # Only the operator can configure the optional fixed loopback port.
    llm_port = None
    if request.remote in {"127.0.0.1", "::1"}:
        try:
            llm_port = desk.port(os.getenv("H3_DESK_LLM_PORT", ""))
        except (ValueError, desk.argparse.ArgumentTypeError):
            pass
    status, body = await asyncio.to_thread(desk.response, raw, folder_paths.models_dir,
                                           set(nodes.NODE_CLASS_MAPPINGS), llm_port,
                                           os.getenv("H3_DESK_BINDINGS"))
    return web.Response(status=status, body=body, headers=desk.HEADERS, content_type="application/json")
