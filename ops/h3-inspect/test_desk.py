# SPDX-License-Identifier: MIT
# Copyright 2027 820m-alt and h3-inspect contributors
"""Offline contract tests for desk.py. Use only temporary files and an IPv4 loopback peer."""

import argparse
import http.client
import json
from pathlib import Path
import shutil
import tempfile
import threading
import unittest
from unittest.mock import patch

import desk


def encode(doc):
    return json.dumps(doc, ensure_ascii=False).encode("utf-8")


STATUS = {"action": "status", "template": "i2v"}
COMPOSE = {"action": "compose", "subject": "纸船", "action_text": "靠岸"}


class DispatchTests(unittest.TestCase):
    def test_build_both_real_templates(self):
        for template, node, field in (("i2v", 105, "prompt"), ("r2v", 138, "value")):
            with self.subTest(template=template):
                doc = {"action": "build", "template": template,
                       "options": {"prompt": "纸船靠岸。", "image": "boat.png", "seed": 42}}
                code, raw = desk.response(encode(doc), None, None, None)
                self.assertEqual(code, 200)
                self.assertEqual(set(json.loads(raw)), {"workflow"})
                graph = json.loads(raw)["workflow"]
                widgets = {n["id"]: n.get("widgets_values_named") for n in graph["nodes"]}
                self.assertEqual(widgets[node][field], "纸船靠岸。")
                self.assertEqual(widgets[114 if template == "i2v" else 137]["image"], "boat.png")
                self.assertIn("SaveVideo", desk.required(graph))

    def test_registry_uses_inner_nodes_not_subgraph_identifiers(self):
        graph = desk.builder.build("i2v", {})
        required = desk.required(graph)
        self.assertIn("MiniMaxH3ImageToVideo", required)
        self.assertIn("RandomNoise", required)
        self.assertFalse(required & {"Note", "MarkdownNote", "Reroute"})
        self.assertFalse(required & {g["id"] for g in graph["definitions"]["subgraphs"]})
        subset = required - {"RandomNoise", "MiniMaxH3ImageToVideo"}
        status = desk.dispatch(STATUS, registry=subset, llm_port=8080)
        self.assertTrue(status["connected"])
        self.assertTrue(status["llm"])
        self.assertEqual(status["missing_nodes"], ["MiniMaxH3ImageToVideo", "RandomNoise"])
        self.assertEqual(desk.dispatch(STATUS, registry=required)["missing_nodes"], [])
        self.assertEqual(desk.dispatch(STATUS, registry=set())["missing_nodes"], sorted(required))

    def test_unconfigured_and_empty_model_directory_are_distinct(self):
        status = desk.dispatch(STATUS)
        self.assertFalse(status["connected"])
        self.assertFalse(status["llm"])
        self.assertIsNone(status["missing_nodes"])
        self.assertIsNone(status["models"])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for template in ("i2v", "r2v"):
                expected = desk.check.manifest(template)
                results = desk.dispatch({**STATUS, "template": template}, models=root)["models"]
                items = results["items"]
                self.assertEqual(len(items), 6)
                self.assertEqual({r["path"] for r in items}, set(expected))
                self.assertTrue(all(r["status"] == "missing" for r in items))
                self.assertEqual(results["total_bytes"], sum(size for size, _ in expected.values()))
                self.assertNotIn(str(root), str(results))
            self.assertEqual(list(root.iterdir()), [])

    def test_model_status_checks_only_named_paths_and_lengths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "sub").mkdir()
            (root / "sub" / "good").write_bytes(b"abc")
            (root / "sub" / "tiny").write_bytes(b"a")
            (root / "sub" / "folder").mkdir()
            (root / "irrelevant").write_bytes(b"ignored")
            fake = {"sub/" + k: (3, "0" * 64) for k in ("good", "tiny", "folder", "absent")}
            with patch.object(desk.check, "manifest", return_value=fake), \
                 patch.object(Path, "open", side_effect=AssertionError("unexpected file read")):
                got = desk.inspect_paths("i2v", root)
            self.assertEqual(got["total_bytes"], 12)
            self.assertEqual({r["path"]: r["status"] for r in got["items"]}, {
                "sub/good": "size_only", "sub/tiny": "wrong_size",
                "sub/folder": "not_regular", "sub/absent": "missing",
            })

    def test_offline_and_explicit_helper(self):
        with patch.object(desk.prompt_helper, "_post", side_effect=AssertionError("unexpected HTTP")):
            self.assertEqual(desk.dispatch(COMPOSE, llm_port=8080), {"prompt": "纸船靠岸。"})
            code, body = desk.response(encode({**COMPOSE, "model": "qwen3:8b"}), None, None, None)
            self.assertEqual(code, 400)
            self.assertIn("未配置", json.loads(body)["error"])
        with patch.object(desk.prompt_helper, "compose", return_value="纸船轻触岸边。") as compose:
            result = desk.dispatch({**COMPOSE, "camera": "固定", "sound": "雨声", "model": "qwen3:8b"},
                                   llm_port=9411)
            compose.assert_called_once_with("纸船", "靠岸", "固定", "雨声", model="qwen3:8b", port=9411)
            self.assertEqual(result, {"prompt": "纸船轻触岸边。"})

    def test_action_and_field_allowlists(self):
        invalid = [
            {}, {"action": "queue"}, {"action": "install"}, {"action": ["status"]},
            {**STATUS, "template": "../i2v"}, {**STATUS, "template": "unknown"},
            {**STATUS, "models": "/fake"}, {**STATUS, "registry": []}, {**STATUS, "options": []},
            {**STATUS, "action": "build", "options": {"image": "../other.png"}},
            {**STATUS, "action": "build", "options": {"image2": "other.png"}},
            {**STATUS, "action": "build", "options": {"nodes": []}},
            {**STATUS, "action": "build", "options": {"duration": True}},
            {**COMPOSE, "action_text": None},
        ]
        for field in ("port", "llm_port", "host", "endpoint", "api_key", "image", "options", "template"):
            invalid.append({**COMPOSE, field: "private-test-value"})
        with patch.object(desk.prompt_helper, "_post", side_effect=AssertionError("unexpected HTTP")):
            for doc in invalid:
                with self.subTest(field=list(doc)):
                    status, body = desk.response(encode(doc), None, None, 8080)
                    self.assertEqual(status, 400)
                    self.assertEqual(set(json.loads(body)), {"error"})
                    self.assertNotIn(b"private-test-value", body)

    def test_decode_boundaries_and_safe_errors(self):
        self.assertEqual(desk.decode(b"{}" + b" " * (desk.LIMIT - 2)), {})
        for raw in (b"", b"\xff", b"[]", b"null", b'"secret"', b"{", b"{}" + b" " * desk.LIMIT):
            status, result = desk.response(raw, None, None, None)
            self.assertEqual(status, 400)
            self.assertEqual(set(json.loads(result)), {"error"})
            self.assertNotIn(b"secret", result)
        with patch.object(desk.builder, "build", side_effect=OSError("/private/test-location")):
            status, result = desk.response(encode(STATUS), None, None, None)
            self.assertEqual(status, 400)
            self.assertNotIn(b"test-location", result)
            self.assertNotIn(b"Traceback", result)

    def test_port_bounds(self):
        for port in (1024, 8778, 65535):
            self.assertEqual(desk.port(str(port)), port)
        for value in ("0", "22", "-1", "65536", "1.2", "not-a-port"):
            with self.assertRaises((argparse.ArgumentTypeError, ValueError)):
                desk.port(value)


class TemporaryBundle(unittest.TestCase):
    """Prepare UI placeholders in an isolated copy, even if the real UI is still being built."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.source = self.root / "package"
        self.source.mkdir()
        for name in ("desk.py", "quant_profiles.py", "quantizations.json", "addon.py", "bind_models.py", "builder.py", "prompt_helper.py", "check.py", "LICENSE",
                     "NOTICE", "README.md", "DESK.md", "GPU.md", "HARDWARE.md", "web/bridge.js"):
            target = self.source / name
            target.parent.mkdir(exist_ok=True)
            shutil.copyfile(desk.HERE / name, target)
        shutil.copytree(desk.HERE / "templates", self.source / "templates")
        (self.source / "ui").mkdir()
        for name in desk.QUICK_FILES:
            target=self.source/name
            target.parent.mkdir(exist_ok=True)
            shutil.copyfile(desk.HERE/name,target)
        for name in ("index.html", "desk.js", "desk.css"):
            (self.source / "ui" / name).write_bytes(("test-" + name).encode())
        for module, attr, path in ((desk, "HERE", self.source), (desk.builder, "HERE", self.source),
                                   (desk.check, "BASE", self.source / "templates")):
            mock = patch.object(module, attr, path)
            mock.start()
            self.addCleanup(mock.stop)


class HttpTests(TemporaryBundle):
    def setUp(self):
        super().setUp()
        self.server = desk.ThreadingHTTPServer(("127.0.0.1", 0), desk.Handler)
        self.server.models = self.root / "empty"
        self.server.models.mkdir()
        self.server.llm_port = None
        self.host = "127.0.0.1:" + str(self.server.server_port)
        self.thread = threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True)
        self.thread.start()
        self.addCleanup(self.close_peer)

    def close_peer(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def send(self, method="POST", path="/action", body=None, **overrides):
        headers = {"Host": self.host}
        if method == "POST":
            headers.update({"Origin": "http://" + self.host, "Content-Type": "application/json; charset=utf-8",
                            "X-H3-Desk": "1"})
            if body is None:
                body = encode(STATUS)
        headers.update(overrides)
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)
        try:
            conn.request(method, path, body, {k: v for k, v in headers.items() if v is not None})
            with conn.getresponse() as response:
                data = response.read()
                self.assertEqual(int(response.getheader("Content-Length")), len(data))
                self.assertIsNone(response.getheader("Access-Control-Allow-Origin"))
                for key, expected in desk.HEADERS.items():
                    self.assertEqual(response.getheader(key), expected)
                return response.status, data, response.getheader("Content-Type")
        finally:
            conn.close()

    def test_same_origin_and_standalone_status(self):
        code, body, mime = self.send()
        self.assertEqual(code, 200)
        self.assertTrue(mime.startswith("application/json"))
        data = json.loads(body)
        self.assertFalse(data["connected"])
        self.assertFalse(data["llm"])
        self.assertEqual(len(data["models"]["items"]), 6)
        self.assertNotIn(str(self.root), body.decode())
        alt = f"localhost:{self.server.server_port}"
        code, body, _ = self.send(body=encode(COMPOSE), Host=alt, Origin="http://" + alt)
        self.assertEqual((code, json.loads(body)), (200, {"prompt": "纸船靠岸。"}))
        self.assertTrue(desk.accept("https://server.test", "server.test", "1", "application/json"))

    def test_host_origin_marker_and_mime_are_required(self):
        bad_host = f"untrusted.example:{self.server.server_port}"
        for headers in (
            {"Host": bad_host, "Origin": "http://" + bad_host},
            {"Host": "localhost:0", "Origin": "http://localhost:0"},
            {"Origin": None}, {"Origin": "null"}, {"Origin": "http://" + self.host + ".invalid"},
            {"Origin": f"http://localhost:{self.server.server_port}"},
            {"Origin": "file://"}, {"X-H3-Desk": "0"}, {"X-H3-Desk": None},
            {"Content-Type": None}, {"Content-Type": "text/plain"},
        ):
            with self.subTest(headers=headers):
                self.assertEqual(self.send(**headers)[0], 403)
        for path in ("/", "/action?x=1", "/queue", "/prompt", "/install"):
            with self.subTest(path=path):
                self.assertEqual(self.send(path=path)[0], 403)

    def test_invalid_body_and_helper_disabled(self):
        for headers in ({"Content-Length": "0"}, {"Content-Length": "-1"},
                        {"Content-Length": "oops"}, {"Content-Length": str(desk.LIMIT + 1)},
                        {"Transfer-Encoding": "chunked", "Content-Length": "2"}):
            with self.subTest(headers=headers):
                self.assertEqual(self.send(body=b"{}", **headers)[0], 413)
        self.assertEqual(self.send(body=b"[]")[0], 400)
        self.assertEqual(self.send(body=encode({**COMPOSE, "model": "qwen3:8b"}))[0], 400)
        self.assertEqual(self.send(body=encode({**COMPOSE, "port": 4444}))[0], 400)
        body = encode(COMPOSE)
        self.assertEqual(self.send(body=body.ljust(desk.LIMIT))[0], 200)

    def test_static_allowlist_and_no_filesystem_access(self):
        for route, mime in (("/", "text/html"), ("/index.html?version=1", "text/html"),
                            ("/desk.css", "text/css"), ("/desk.js", "text/javascript"),
                            ("/license.txt", "text/plain")):
            code, raw, kind = self.send("GET", route)
            self.assertEqual(code, 200)
            self.assertTrue(kind.startswith(mime))
            self.assertTrue(raw)
        for route in ("/desk.py", "/../desk.py", "/%2e%2e/desk.py", "/models", "/action", "/ui/index.html"):
            self.assertEqual(self.send("GET", route)[0], 404)
        self.assertEqual(self.send("GET", "/", Host="example.invalid")[0], 404)


class InstallTests(TemporaryBundle):
    def setUp(self):
        super().setUp()
        self.engine = self.root / "engine"
        self.engine.mkdir()
        (self.engine / "main.py").write_text("# synthetic engine\n", encoding="utf-8")
        self.custom = self.engine / "custom_nodes"
        self.custom.mkdir()
        self.dest = self.custom / "duaaaan_h3"

    def link(self, path, target, directory=False):
        try:
            path.symlink_to(target, target_is_directory=directory)
        except (NotImplementedError, OSError) as exc:
            self.skipTest(f"symlink not available: {exc}")

    def test_install_only_release_files_and_never_overwrite(self):
        (self.source / "private.txt").write_bytes(b"private")
        original = self.custom / "other.py"
        original.write_bytes(b"existing")
        self.assertEqual(desk.install(self.engine), self.dest)
        self.assertEqual((self.dest / "__init__.py").read_bytes(), (self.source / "addon.py").read_bytes())
        for name in ("desk.py", "ui/index.html", "web/bridge.js", "templates/LICENSE",
                     "templates/MiniMax-H3-COMMUNITY-LICENSE.txt", "NOTICE", "templates/models-and-source.json"):
            self.assertEqual((self.dest / name).read_bytes(), (self.source / name).read_bytes())
        self.assertFalse((self.dest / "private.txt").exists())
        self.assertFalse((self.dest / "addon.py").exists())
        (self.dest / "desk.py").write_bytes(b"local changes")
        with self.assertRaises(ValueError):
            desk.install(self.engine)
        self.assertEqual((self.dest / "desk.py").read_bytes(), b"local changes")
        self.assertEqual(original.read_bytes(), b"existing")

    def test_existing_file_or_dangling_symlink_blocks_install(self):
        self.dest.write_bytes(b"existing")
        with self.assertRaises(ValueError):
            desk.install(self.engine)
        self.assertEqual(self.dest.read_bytes(), b"existing")
        self.dest.unlink()
        self.link(self.dest, self.root / "missing", directory=True)
        with self.assertRaises(ValueError):
            desk.install(self.engine)
        self.assertTrue(self.dest.is_symlink())
        self.assertFalse((self.root / "missing").exists())

    def test_no_install_without_real_comfy_structure(self):
        (self.engine / "main.py").unlink()
        with self.assertRaises(ValueError):
            desk.install(self.engine)
        (self.engine / "main.py").touch()
        self.custom.rmdir()
        with self.assertRaises(ValueError):
            desk.install(self.engine)
        redirected = self.root / "redirected"
        redirected.mkdir()
        self.link(self.custom, redirected, directory=True)
        with self.assertRaises(ValueError):
            desk.install(self.engine)
        self.assertEqual(list(redirected.iterdir()), [])

    def test_untrusted_or_missing_source_stops_before_copy(self):
        source = self.source / "ui/desk.js"
        source.unlink()
        with self.assertRaises(ValueError):
            desk.install(self.engine)
        self.assertFalse(self.dest.exists())
        self.link(source, self.source / "builder.py")
        with self.assertRaises(ValueError):
            desk.install(self.engine)
        self.assertFalse(self.dest.exists())

    def test_template_integrity_before_install(self):
        path = self.source / "templates/video_minimax_h3_i2v.json"
        path.write_bytes(path.read_bytes() + b" ")
        with self.assertRaises(ValueError):
            desk.install(self.engine)
        self.assertFalse(self.dest.exists())

    def test_interrupted_install_does_not_register_partial_addon(self):
        source = self.source / "builder.py"
        read = Path.read_bytes

        def fail_one(path):
            if path == source:
                raise OSError("simulated read failure")
            return read(path)

        with patch.object(Path, "read_bytes", fail_one), self.assertRaises(RuntimeError):
            desk.install(self.engine)
        self.assertFalse((self.dest / "__init__.py").exists())
        self.assertFalse((self.dest / "builder.py").exists() and (self.dest / "builder.py").stat().st_size)


if __name__ == "__main__":
    unittest.main()
