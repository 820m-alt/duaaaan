# SPDX-License-Identifier: MIT
# Copyright 2027 820m-alt and h3-inspect contributors
"""本地单元测试。仅使用临时 IPv4 回环桩，不需要模型或在线服务。"""

import http.client
import json
import os
import socket
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

import prompt_helper as helper
from prompt_helper import compose


def completion(text="纸船顺水漂向岸边。", finish="stop", **fields):
    result = {"choices": [{
        "finish_reason": finish, "message": {"role": "assistant", "content": text, **fields}
    }]}
    return json.dumps(result, ensure_ascii=False).encode("utf-8")


class OfflineTests(unittest.TestCase):
    def test_no_service_by_default(self):
        with (
            patch.dict(os.environ, {"OPENAI_API_KEY": "fake", "OLLAMA_HOST": "https://invalid.example"}),
            patch("socket.socket", side_effect=AssertionError("offline")),
            patch("builtins.open", side_effect=AssertionError("file read")),
        ):
            self.assertEqual(
                compose("主体：一只雪狐", "动作: 向右走，停步回头。", "镜头：低机位跟拍", "声音：细小的踩雪声"),
                "一只雪狐向右走，停步回头。低机位跟拍。可以听到细小的踩雪声。",
            )
            self.assertEqual(compose("小船", "小船靠岸。"), "小船靠岸。")

    def test_dialogue_and_traditional_labels(self):
        self.assertEqual(
            compose("主體：她", "動作：轉身說：「請等一下！」", "鏡頭：固定機位", "聲音：無配樂"),
            "她轉身說：「請等一下！」固定機位。無配樂。",
        )
        self.assertEqual(compose("纸船", "靠岸", sound="无声"), "纸船靠岸。无声。")

    def test_subject_overlap_and_dialogue(self):
        self.assertEqual(compose("湖边的木船。", "木船靠岸。"), "湖边的木船靠岸。")
        self.assertEqual(compose("红色纸船。", "向右漂。"), "红色纸船向右漂。")
        self.assertEqual(compose("女孩", "<d>[Chinese]快走！</d>"), "女孩说<d>[Chinese]快走！</d>")
        self.assertEqual(compose("女孩说", "“慢一点。”"), "女孩说“慢一点。”")
        self.assertEqual(compose("A fox", "stops."), "A fox stops.")

    def test_reference_is_literal(self):
        self.assertEqual(compose("<Picture 1>里的船", "缓缓靠岸"), "<Picture 1>里的船缓缓靠岸。")
        self.assertEqual(compose("一艘船", "缓慢漂流\n然后靠岸"), "一艘船缓慢漂流 然后靠岸。")

    def test_invalid_input_rejected_before_request(self):
        with patch.object(helper, "_post", side_effect=AssertionError("unexpected HTTP")):
            for who, move in [("", "走"), ("主体：", "走"), ("纸", "动作："), ("纸", "..."),
                              ("纸", " \n"), (None, "走"), ("\x00", "走"), ("纸", "a" * 5001),
                              ("纸", "\udfff"), (False, "走")]:
                with self.subTest(who=who), self.assertRaises(ValueError):
                    compose(who, move, model="qwen3:8b")
            for field in ("camera", "sound"):
                with self.assertRaises(ValueError):
                    compose("纸船", "飘动", **{field: []})

    def test_invalid_connection_settings(self):
        with patch.object(helper, "_post", side_effect=AssertionError("unexpected HTTP")):
            for model in (" ", None, 1, "http://localhost:80", "test/../x", "../file", "abc\r\nx",
                          "qwen3:8b-cloud", "bad//x", "/abs/path", "a" * 129):
                with self.subTest(model=model), self.assertRaises(ValueError):
                    compose("纸船", "靠岸", model=model)
            for port in (0, 65536, -1, True, 1.5, "8888", None):
                with self.subTest(port=port), self.assertRaises(ValueError):
                    compose("纸船", "靠岸", model="qwen3:8b", port=port)

    def test_generated_request_does_not_read_paths(self):
        with (
            patch("builtins.open", side_effect=AssertionError("file read")),
            patch.object(helper, "_post", return_value=completion()) as post,
        ):
            self.assertEqual(compose("纸船", "靠岸", model="local/other-model"), "纸船顺水漂向岸边。")
            data, port = post.call_args.args
            self.assertEqual(port, 8080)
            self.assertEqual(json.loads(data)["messages"][1]["content"], "纸船靠岸。")

    def test_no_key_or_custom_host_option(self):
        for field in ("api_key", "host", "endpoint", "url", "proxy"):
            with self.assertRaises(TypeError):
                compose("纸船", "靠岸", **{field: "value"})

    def test_model_error_not_reported_as_text(self):
        for error in (ConnectionError("not-for-display"), http.client.BadStatusLine("not-for-display"),
                      OSError("not-for-display"), TimeoutError("not-for-display")):
            with patch.object(helper, "_post", side_effect=error), self.assertRaises(ValueError) as err:
                compose("纸船", "靠岸", model="local/qwen")
            self.assertNotIn("not-for-display", str(err.exception))


class ShotConstraints(unittest.TestCase):
    def test_keep_camera_and_audio_local(self):
        with patch.object(helper, "_post", return_value=completion()) as post:
            result = compose("纸船", "靠岸", "低机位", "没有人声", model="qwen2.5:1.5b")
        self.assertEqual(result, "纸船顺水漂向岸边。低机位。没有人声。")
        self.assertEqual(json.loads(post.call_args.args[0])["messages"][1]["content"], "纸船靠岸。")

    def test_reject_changed_direction(self):
        from prompt_helper import _answer
        for changed in ("小船向左漂动。低机位。", "小船向右漂动。", "小船向右漂动。低机位。随后向左。"):
            raw = json.dumps({"choices":[{"finish_reason":"stop", "message":{"content": changed}}]}).encode()
            with self.assertRaisesRegex(ValueError,"方向"):
                _answer(raw, "小船向右。低机位。")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.events.append((self.path, self.headers, body))
        self.send_response(self.server.status)
        if 300 <= self.server.status < 400:
            self.send_header("Location", "/do-not-follow")
        self.send_header("Content-Type", "application/json")
        if self.server.encoding:
            self.send_header("Content-Encoding", self.server.encoding)
        if self.server.length:
            self.send_header("Content-Length", str(len(self.server.body)))
        self.end_headers()
        time.sleep(self.server.delay)
        try:
            self.wfile.write(self.server.body)
        except OSError:
            pass


class LocalPeerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.peer = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.thread = threading.Thread(target=cls.peer.serve_forever, args=(0.02,), daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.peer.shutdown()
        cls.peer.server_close()
        cls.thread.join(timeout=1)

    def setUp(self):
        self.peer.events = []
        self.peer.body = completion()
        self.peer.status = 200
        self.peer.encoding = ""
        self.peer.delay = 0
        self.peer.length = True

    def send(self, subject="纸船", action="靠岸"):
        return compose(subject, action, model="qwen3:8b", port=self.peer.server_port)

    def test_one_real_loopback_post_no_dns_keys_or_proxies(self):
        with (
            patch.dict(os.environ, {"HTTP_PROXY": "http://example.invalid", "NO_PROXY": "",
                                    "OPENAI_API_KEY": "never-send"}),
            patch("socket.getaddrinfo", side_effect=AssertionError("DNS request")),
        ):
            self.assertEqual(self.send(), "纸船顺水漂向岸边。")
        self.assertEqual(len(self.peer.events), 1)
        path, headers, body = self.peer.events[0]
        self.assertEqual(path, "/v1/chat/completions")
        self.assertEqual(headers["Host"], f"127.0.0.1:{self.peer.server_port}")
        for key in ("Authorization", "Proxy-Authorization", "Cookie"):
            self.assertNotIn(key, headers)
        self.assertNotIn("never-send", str(body))
        self.assertFalse(body["stream"])
        self.assertEqual(body["model"], "qwen3:8b")
        self.assertEqual(body["messages"][1], {"role": "user", "content": "纸船靠岸。"})
        self.assertIn("/no_think", body["messages"][0]["content"])

    def test_refuse_redirect_and_bad_http_status(self):
        for status in (301, 302, 303, 307, 308, 401, 404, 500):
            self.peer.status = status
            self.peer.events.clear()
            with self.subTest(status=status), self.assertRaises(ValueError):
                self.send()
            self.assertEqual(len(self.peer.events), 1)

    def test_invalid_completions(self):
        for data in (
            b"\xff", b"oops", b"{}", b'{"choices":[],"choices":[]}', b"null", b'{"choices":[null]}',
            completion(""), completion(" \t\n"), completion("。"), completion("a" * 5001),
            completion("<think>irrelevant</think>纸船在动。"), completion("```json\n{}\n```"),
            completion('{"prompt":"x"}'), completion("a\x00b"), completion(["bad"]),
            completion(finish="length"), completion(finish="tool_calls"), completion(role="tool"),
            completion(tool_calls=[{"id": "unused"}]), completion(function_call={"name": "unused"}),
            completion(refusal="refused"),
        ):
            self.peer.body = data
            with self.subTest(size=len(data)), self.assertRaises(ValueError):
                self.send()

    def test_preserve_quoted_dialogue_and_reference(self):
        valid = "<Picture 1>中的女孩低声说：“别动！”"
        self.peer.body = completion(valid)
        self.assertEqual(self.send("<Picture 1>中的女孩", "说：“别动！”"), valid)
        with self.assertRaises(ValueError):
            self.send("<Picture 2>中的女孩", "说：“别动！”")
        with self.assertRaises(ValueError):
            self.send("<Picture 1>中的女孩", "说：“快跑！”")

    def test_response_size_with_or_without_declared_length(self):
        self.peer.body = b" " * 65_537
        for flag in (True, False):
            self.peer.length = flag
            with self.assertRaises(ValueError):
                self.send()
        self.peer.encoding = "gzip"
        self.peer.body = completion()
        with self.assertRaises(ValueError):
            self.send()

    def test_timeout(self):
        self.peer.delay = 0.25
        with patch.object(helper, "_TIMEOUT", 0.06), self.assertRaises(ValueError):
            self.send()


if __name__ == "__main__":
    unittest.main()
