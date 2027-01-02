#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright 2027 820m-alt and h3-inspect contributors
"""Local H3 canvas editor. Does not download, load or queue a model."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

if __package__:
    from . import builder, check, prompt_helper, bind_models, quant_profiles
else:
    import builder, check, prompt_helper, bind_models, quant_profiles

HERE = Path(__file__).resolve().parent
LIMIT = 64 * 1024
QUICK_FILES=("ui/quick.html","ui/quick.css","ui/quick.js","examples/h3-i2v.api.json","examples/h3-boat.png")
QUICK_HASHES={
    "baseline.json":"b89df0c8daa3293a8cf66c41f563e80bc32a92575b2abdaf658265ab4647a639",
    "boat.png":"b85be4dee46967781461ced93b71af5065c552bf47481f5a6a1386cad8a88116",
}
ASSETS = {
    "quick.html": ("ui/quick.html","text/html"),
    "quick.css": ("ui/quick.css","text/css"),
    "quick.js": ("ui/quick.js","text/javascript"),
    "boat.png": ("examples/h3-boat.png","image/png"),
    "baseline.json": ("examples/h3-i2v.api.json","application/json"),
    "index.html": ("ui/index.html", "text/html"),
    "desk.css": ("ui/desk.css", "text/css"),
    "desk.js": ("ui/desk.js", "text/javascript"),
    "license.txt": ("templates/MiniMax-H3-COMMUNITY-LICENSE.txt", "text/plain"),
}
HEADERS = {
    "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; frame-ancestors 'self'; object-src 'none'; base-uri 'none'",
}


def asset(name):
    path, mime = ASSETS[name]
    data=(HERE/path).read_bytes()
    if name in QUICK_HASHES and hashlib.sha256(data).hexdigest()!=QUICK_HASHES[name]:
        raise ValueError("24 GB 示例已变更，请使用完整发布包")
    return data, mime if mime=="image/png" else mime+"; charset=utf-8"


def required(graph):
    sub = graph.get("definitions", {}).get("subgraphs", [])
    hidden = {s["id"] for s in sub} | {"MarkdownNote", "Note", "Reroute"}
    return {n["type"] for group in [graph, *sub] for n in group["nodes"]} - hidden


def selected_files(template, root, bindings=None, *, entries=None):
    current = check.manifest(template) if entries is None else entries
    if not bindings:
        return {}
    if root is None:
        raise ValueError("启用绑定清单时须同时设置模型目录")
    data = json.loads(Path(bindings).read_bytes())
    if not isinstance(data, dict):
        raise ValueError("绑定清单格式错误")
    selection = {}
    for key, (size, digest) in current.items():
        target = data.get(key)
        if target is None:
            continue
        if bind_models.parts(key)[0] != bind_models.parts(target)[0]:
            raise ValueError("模型类别与模板不符")
        if check.inspect_one(Path(root) / target, size, digest, False) != "size_only":
            raise ValueError("已绑定的文件有变化，请重新校验清单")
        selection[key] = target
    return selection


def inspect_paths(template, root, bindings=None, *, entries=None):
    # Size only. Avoid recursively reading unrelated models or enumerating the host.
    items = []
    for key, (size, digest) in (check.manifest(template) if entries is None else entries).items():
        key = (bindings or {}).get(key, key)
        state = check.inspect_one(Path(root) / key, size, digest, verify=False)
        items.append({"path": key, "bytes": size, "status": state})
    return {"items": items, "total_bytes": sum(x["bytes"] for x in items)}


def decode(raw):
    try:
        if not 0 < len(raw) <= LIMIT:
            raise ValueError
        doc = json.loads(raw.decode("utf-8"))
        if not isinstance(doc, dict):
            raise ValueError
        return doc
    except (ValueError, RecursionError):
        raise ValueError("请提交 64 KiB 以内的 JSON 对象") from None


def dispatch(doc, models=None, registry=None, llm_port=None, bindings=None):
    action = doc.get("action")
    if action == "compose":
        if doc.keys() - {"action", "subject", "action_text", "camera", "sound", "model"}:
            raise ValueError("文字助手仅接受四段文案和模型名")
        model = doc.get("model", "")
        if model and not llm_port:
            raise ValueError("本机助手未配置。请选择离线整理")
        prompt = prompt_helper.compose(
            doc.get("subject", ""), doc.get("action_text", ""), doc.get("camera", ""),
            doc.get("sound", ""), model=model, port=llm_port)
        return {"prompt": prompt}
    if doc.keys() - {"action", "template", "options", "backbone", "encoder"} or action not in ("build", "status"):
        raise ValueError("未知编辑操作")
    name = doc.get("template")
    graph = builder.build(name, doc.get("options", {}))
    entries, changes = quant_profiles.choose(name, doc.get("backbone", "int8"), doc.get("encoder", "nvfp4"))
    if changes:
        graph = quant_profiles.remap(graph, changes)
    selected = selected_files(name, models, bindings, entries=entries)
    if selected:
        graph = bind_models.remap(graph, selected)
    if action == "build":
        return {"workflow": graph}
    return {
        "connected": registry is not None, "llm": bool(llm_port),
        "quick24": registry is not None and os.getenv("H3_DESK_QUICK24")=="1" and not bindings,
        "models": inspect_paths(name, models, selected, entries=entries) if models else None,
        "disk_bytes": sum(x[0] for x in entries.values()), "reference_pair": not bool(changes),
        "missing_nodes": sorted(required(graph).difference(registry)) if registry is not None else None,
    }


def response(body, models, registry, llm_port, bindings=None):
    try:
        data = dispatch(decode(body), models, registry, llm_port, bindings)
        return 200, json.dumps(data, ensure_ascii=False, allow_nan=False).encode()
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError) as exc:
        # Never return absolute paths, raw requests or exception traces.
        message = str(exc) if type(exc) is ValueError else "请检查输入与完整的原版模板"
        return 400, json.dumps({"error": message}, ensure_ascii=True).encode()


def accept(origin, host, marker, kind):
    return (marker == "1" and kind.partition(";")[0].strip().lower() == "application/json"
            and origin in {"http://" + host, "https://" + host})


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def deliver(self, status, body, kind="application/json; charset=utf-8"):
        self.send_response(status)
        for k, v in HEADERS.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Type", kind)
        self.end_headers()
        self.wfile.write(body)

    def host(self):
        name = self.headers.get("Host", "")
        return name if name in (f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}") else ""

    def do_GET(self):
        name = urlsplit(self.path).path.removeprefix("/") or "index.html"
        if not self.host() or name not in ASSETS:
            return self.deliver(404, b"{}")
        self.deliver(200, *asset(name))

    def do_POST(self):
        h = self.headers
        if self.path != "/action" or not self.host() or not accept(
                h.get("Origin"), self.host(), h.get("X-H3-Desk"), h.get("Content-Type", "")):
            return self.deliver(403, b"{}")
        try:
            size = int(h.get("Content-Length", "0"))
        except ValueError:
            size = 0
        if not 0 < size <= LIMIT or h.get("Transfer-Encoding"):
            return self.deliver(413, b"{}")
        self.deliver(*response(self.rfile.read(size), self.server.models, None, self.server.llm_port, getattr(self.server, "bindings", None)))


def install(engine, *, workspace=None):
    """Only install into a new directory. Existing add-ons are never replaced."""
    engine = Path(engine).expanduser().resolve(strict=True)
    custom = (workspace if workspace is not None else engine) / "custom_nodes"
    if not (engine / "main.py").is_file() or not custom.is_dir() or custom.is_symlink():
        raise ValueError("请指定已安装的 ComfyUI 根目录，custom_nodes 须为实际目录")
    dest = custom / "duaaaan_h3"
    for template in ("i2v", "r2v"):
        builder.build(template, {})
        check.manifest(template)
    names = ["desk.py", "quant_profiles.py", "quantizations.json", "bind_models.py", "builder.py", "check.py", "prompt_helper.py", "web/bridge.js",
             "LICENSE", "NOTICE", "addon.py", "HARDWARE.md", "README.md", "DESK.md", "GPU.md",
             "ui/index.html", "ui/desk.css", "ui/desk.js"]
    names += list(QUICK_FILES)
    for key in QUICK_HASHES:
        asset(key)
    names += ["templates/" + name for name in (
        "video_minimax_h3_i2v.json", "video_minimax_h3_r2v.json", "models-and-source.json",
        "MiniMax-H3-COMMUNITY-LICENSE.txt", "NOTICE", "LICENSE", "README.md", "SHA256SUMS.txt")]
    for name in names:
        f = HERE / name
        if not f.is_file() or f.is_symlink():
            raise ValueError("缺少可信安装文件 " + name)
    if os.path.lexists(dest):
        raise ValueError("已存在 duaaaan_h3。请保留原目录，安装器不覆盖文件")
    dest.mkdir()
    try:
        # __init__ is written last so a partially copied add-on cannot register.
        for name in sorted(names, key=lambda n: n == "addon.py"):
            target = dest / ("__init__.py" if name == "addon.py" else name)
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as f:
                f.write((HERE / name).read_bytes())
    except Exception:
        # The directory may be in use by another process. Do not delete it.
        raise RuntimeError("安装被中断。请检查新建的 custom_nodes/duaaaan_h3 目录") from None
    return dest


def port(s):
    n = int(s)
    if not 1024 <= n <= 65535:
        raise argparse.ArgumentTypeError("请指定 1024 至 65535 的端口")
    return n


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    cp = ap.add_subparsers(dest="command", required=True)
    i = cp.add_parser("install", help="安装至新的 custom_nodes/duaaaan_h3 目录")
    i.add_argument("--comfy", type=Path, required=True)
    s = cp.add_parser("serve", help="在 127.0.0.1 启动独立编辑器")
    s.add_argument("--models", type=Path)
    s.add_argument("--bindings", type=Path, help="Operator-controlled bindings.json from bind_models.py")
    s.add_argument("--port", type=port, default=8778)
    s.add_argument("--llm-port", type=port)
    a = ap.parse_args()
    try:
        if a.command == "install":
            print("已安装", install(a.comfy), "。请重启 ComfyUI 并刷新网页。")
            return
        if a.models and not a.models.is_dir():
            ap.error("请指定现有 models 目录")
        for k in ASSETS:
            asset(k)
        with ThreadingHTTPServer(("127.0.0.1", a.port), Handler) as server:
            server.models, server.llm_port = a.models, a.llm_port
            server.bindings = a.bindings
            print(f"MiniMax H3 工作流编辑器 http://127.0.0.1:{a.port}/  · Ctrl+C 停止", flush=True)
            server.serve_forever()
    except (RuntimeError, ValueError, OSError) as exc:
        ap.error(str(exc))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
