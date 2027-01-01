"""Offline tests using synthetic briefs. The HTTP peer is an in-process loopback stub."""

from __future__ import annotations

import json
import os
import socket
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from backend.prompt_director import configured, direct

BRIEF = "一盏灯亮起。纸船向前。纸船靠岸。环境声：细雨。"
DRAFT = {
    "prompt": "雨夜，灯光照亮一艘纸船。",
    "beats": ["灯亮。", "纸船向前。", "纸船靠岸。"],
    "ambience": "细雨。",
}
MODEL = "local/Qwen3-VL-4B-Instruct:Q4_K_M"


def encode(value):
    return json.dumps(value, ensure_ascii=False).encode("utf-8")


def response(content, finish="stop", **extra):
    if not isinstance(content, str):
        content = json.dumps(content, ensure_ascii=False)
    message = {"role": "assistant", "content": content, **extra}
    return encode({"choices": [{"message": message, "finish_reason": finish}]})


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.events.append((self.path, self.headers, body))
        data = self.server.response
        status = self.server.code
        mode = self.server.mode
        try:
            if mode == "stall":
                time.sleep(0.75)
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            if 300 <= status <= 399:
                self.send_header("Location", self.server.base + "/v1/chat/completions")
            if mode == "gzip":
                self.send_header("Content-Encoding", "gzip")
            if mode not in ("no-length", "drip"):
                self.send_header("Content-Length", str(len(data) + int(mode == "truncated")))
            self.end_headers()
            if mode == "drip":
                for byte in data[:100]:
                    self.wfile.write(bytes([byte]))
                    self.wfile.flush()
                    time.sleep(0.035)
            else:
                self.wfile.write(data)
        except OSError:
            pass


def stub(family=socket.AF_INET):
    class Server(ThreadingHTTPServer):
        address_family = family
        daemon_threads = True

    ipv6 = family == socket.AF_INET6
    server = Server(("::1" if ipv6 else "127.0.0.1", 0), Handler)
    server.base = f"http://{'[::1]' if ipv6 else '127.0.0.1'}:{server.server_port}"
    server.response = response(DRAFT)
    server.events = []
    server.code = 200
    server.mode = ""
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
    thread.start()
    return server


class LocalTests(unittest.TestCase):
    def test_offline_even_if_configured(self):
        endpoint = "http://127.0.0.1:9991/v1"
        with patch("socket.socket", side_effect=AssertionError("unexpected network")):
            self.assertTrue(configured(endpoint, MODEL))
            a = direct(BRIEF, endpoint=endpoint, model=MODEL)
            self.assertEqual(a, direct(BRIEF))
            self.assertEqual(a["source"], "local")
            self.assertEqual(a["warning"], "")
        self.assertEqual(
            a["story"], {"beats": ["一盏灯亮起。", "纸船向前。", "纸船靠岸。"], "ambience": "细雨。"}
        )
        self.assertEqual(a["timestamps"], ["0.00s–3.00s", "3.00s–7.00s", "7.00s–10.00s"])

    def test_original_and_bounds(self):
        raw = " \n雪从窗前飘过。\r\n  "
        result = direct(raw, 2)
        self.assertEqual(result["original"], raw)
        self.assertEqual(result["prompt"], raw.strip())
        self.assertEqual(result["timestamps"], ["0.00s–0.60s", "0.60s–1.40s", "1.40s–2.00s"])
        text = "灯" * 5000
        got = direct(text)
        self.assertTrue(got["warning"])
        self.assertEqual(got["original"], text)
        self.assertEqual(got["prompt"], text)
        self.assertEqual(len(got["story"]["beats"][1]), 320)
        self.assertTrue(got["story"]["beats"][1].endswith("…"))

    def test_utf16_editor_limits(self):
        brief = "🌊" * 161
        result = direct(brief)
        self.assertEqual(result["original"], brief)
        self.assertEqual(result["story"]["beats"][1], "🌊" * 159 + "…")
        self.assertLessEqual(len(result["story"]["beats"][1].encode("utf-16-le")), 640)
        self.assertEqual(len(direct("🌊" * 2500)["original"]), 2500)
        with self.assertRaises(ValueError):
            direct("🌊" * 2501)

    def test_dialogue_is_not_split(self):
        zh = direct(
            "开头：侦探推门。中段：她说：“别动。保持安静！”结尾：对面的人举手。环境音：楼道里有风。"
        )
        self.assertEqual(
            zh["story"]["beats"], ["侦探推门。", "她说：“别动。保持安静！”", "对面的人举手。"]
        )
        en = direct('Dr. Lin says, "Wait 3.5 seconds. Ready?" She nods. The light changes. Sound: rain.')
        self.assertEqual(en["language"], "en")
        self.assertEqual(
            en["story"]["beats"],
            ['Dr. Lin says, "Wait 3.5 seconds. Ready?"', "She nods.", "The light changes."],
        )
        self.assertEqual(en["story"]["ambience"], "rain.")

    def test_labels_and_numbers(self):
        cases = [
            "Shot 1: Open. Shot 2: Focus. Shot 3: Hold. Audio: rain",
            "1. Open. 2. Focus. 3. Hold. Sound: rain",
            "Opening: Open. Middle: Focus. End: Hold. SFX: rain",
            "0.00s–3.00s: Open. 3.00s–7.00s: Focus. 7.00s–10.00s: Hold. Ambience: rain",
            "Open.\nFocus.\nHold.\nAudio: rain",
        ]
        for brief in cases:
            with self.subTest(brief=brief):
                story = direct(brief)["story"]
                self.assertEqual(story, {"beats": ["Open.", "Focus.", "Hold."], "ambience": "rain"})

    def test_labelled_segments_keep_multiple_sentences(self):
        brief = "A continuous shot. Opening: Rain. A lamp lights. Middle: A car arrives. End: It stops. The door opens. Sound: rain."
        self.assertEqual(
            direct(brief)["story"]["beats"],
            ["Rain. A lamp lights.", "A car arrives.", "It stops. The door opens."],
        )
        english = "A. B. C."
        self.assertEqual(direct(english)["story"]["beats"], ["A.", "B.", "C."])
        self.assertIn("1,000", direct("A parade of 1,000 people, moving uphill")["story"]["beats"][0])

    def test_audio_in_visual_sentence(self):
        got = direct("一盏茶。水流停了。能听见清晰的倒茶声，最后一滴落入杯中，无配乐。")
        self.assertIn("最后一滴", got["story"]["beats"][2])
        self.assertNotIn("最后一滴", got["story"]["ambience"])
        self.assertIn("倒茶声", got["story"]["ambience"])
        self.assertIn("无配乐", got["story"]["ambience"])

    def test_multiple_language_and_image(self):
        self.assertEqual(direct("貓從鏡頭前走過。")["language"], "zh-Hant")
        self.assertIn("首幀", direct("茶", image=True, language="zh-Hant")["story"]["beats"][0])
        self.assertIn("selected frame", direct("Snow.", image=True)["story"]["beats"][0])
        self.assertIn("首帧", direct("湖。", image=True, language="zh")["story"]["beats"][0])
        self.assertEqual(direct("纸船，蝴蝶，水面")["story"]["beats"], ["纸船", "蝴蝶", "水面"])
        self.assertEqual(direct("A train leaves. A second arrives.")["story"]["ambience"], "")

    def test_times(self):
        for i in range(19):
            sec = 1 + i / 2
            d = direct(BRIEF, sec)
            self.assertEqual(d["seconds"], sec)
            self.assertTrue(d["timestamps"][-1].endswith(f"{sec:.2f}s"))
            self.assertEqual(d["timestamps"][0].split("–")[1], d["timestamps"][1].split("–")[0])

    def test_invalid_input(self):
        for bad in (None, [], 12, True, "", "  ", "\n\t", "\u200b", "a" * 5001, "x\x00", "\ud801"):
            with self.subTest(bad=repr(bad)[:12]), self.assertRaises(ValueError):
                direct(bad)
        for sec in (True, None, -1, 0, 0.5, 10.5, 1.1, "2", float("inf"), float("nan")):
            with self.subTest(sec=sec), self.assertRaises(ValueError):
                direct(BRIEF, sec)
        for opts in (
            {"action": True},
            {"action": "send"},
            {"image": "boat.png"},
            {"image": 1},
            {"language": "fr"},
        ):
            with self.subTest(opts=opts), self.assertRaises(ValueError):
                direct(BRIEF, **opts)

    def test_never_splits_inside_paired_punctuation(self):
        for text in (
            "红狐（耳朵，尾巴）向右。",
            "The sign reads “Stop. Look!”",
            "A paper boat (red, folded) drifts.",
        ):
            out = direct(text)
            self.assertEqual(out["story"]["beats"][1], text)
        single = direct("At the door she says, 'Don't move. Don't blink!' He stops. She grins.")
        self.assertEqual(single["story"]["beats"][0], "At the door she says, 'Don't move. Don't blink!'")

    def test_loopback_rules(self):
        with patch("socket.socket", side_effect=AssertionError("invalid address sent")):
            for good in (
                "http://127.0.0.1:1234",
                "http://127.0.0.1:8090/v1/",
                "http://[::1]:1234/v1/chat/completions",
            ):
                self.assertTrue(configured(good, MODEL))
            invalid = (
                None,
                "",
                "http://localhost:8090",
                "http://[::ffff:127.0.0.1]:8080",
                "http://[::1%25lo]:1234",
                "http://127.1:8080",
                "http://127.0.0.2:8080",
                "http://0.0.0.0:8080",
                "http://192.0.2.1:8080",
                "http://2130706433:8080",
                "https://127.0.0.1:8080",
                "http://localhost@127.0.0.1:9",
                "http://127.0.0.1",
                "http://127.0.0.1:0",
                "http://127.0.0.1:65536",
                "http://127.0.0.1:0001",
                "http://127.0.0.1:8080/api",
                "http://127.0.0.1:8080/v1?query=text",
                "http://127.0.0.1:8080/v1#x",
                "http://127.0.0.1:8080/v1/../chat",
                "http://127.0.0.1:8080/v1%2Fchat",
                "http://127.0.0.1:1234/\n",
                " http://127.0.0.1:8080",
                "http://127.0.0.1.example:8080",
                "file:///tmp/nonexistent",
            )
            for endpoint in invalid:
                with self.subTest(endpoint=endpoint), self.assertRaises(ValueError):
                    self.assertFalse(configured(endpoint, MODEL))
                    direct(BRIEF, action="rewrite", endpoint=endpoint, model=MODEL)
            self.assertFalse(configured())
            for bad_model in (
                "",
                None,
                "invalid name",
                "abc\r\ntext",
                "..",
                "https://example.invalid",
                "a" * 129,
            ):
                with self.assertRaises(ValueError):
                    direct(BRIEF, action="rewrite", endpoint="http://127.0.0.1:9980", model=bad_model)
            for timeout in (0, False, None, 0.099, 61, float("inf"), float("nan")):
                with self.assertRaises(ValueError):
                    direct(
                        BRIEF,
                        action="rewrite",
                        endpoint="http://127.0.0.1:9980",
                        model=MODEL,
                        timeout=timeout,
                    )


class LoopbackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = stub()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        self.server.events.clear()
        self.server.code = 200
        self.server.mode = ""
        self.server.response = response(DRAFT)

    def send(self, prompt=BRIEF, timeout=2.0):
        return direct(
            prompt,
            2.5,
            action="rewrite",
            image=True,
            endpoint=self.server.base + "/v1",
            model=MODEL,
            timeout=timeout,
        )

    def assertLocal(self, result, original=BRIEF):
        self.assertEqual(result["original"], original)
        self.assertEqual(result["prompt"], original.strip())
        self.assertEqual(result["story"], direct(original, 2.5, image=True)["story"])
        self.assertEqual(result["source"], "local")
        self.assertTrue(result["warning"])

    def test_template_is_not_a_successful_rewrite(self):
        for reply in (
            {**DRAFT, "prompt": "CONCISE OVERALL SHOT"},
            {**DRAFT, "beats": ["Opening", "middle", "ending"]},
        ):
            self.server.response = response(reply)
            self.assertLocal(self.send())

    def test_small_model_gets_actual_text_not_placeholders(self):
        result = direct(
            BRIEF, 2.5, action="rewrite", image=True, endpoint=self.server.base + "/v1",
            model="qwen2.5:1.5b",
        )
        self.assertEqual(result["source"], "llm")
        self.assertIn("核对", result["warning"])
        payload = self.server.events[0][2]
        data = json.loads(payload["messages"][1]["content"])
        self.assertEqual(data, {"prompt": BRIEF, **direct(BRIEF, 2.5, image=True)["story"]})
        schema = payload["response_format"]["json_schema"]["schema"]["properties"]["beats"]
        self.assertEqual((schema["minItems"], schema["maxItems"]), (3, 3))
        self.assertNotIn("concise overall shot", payload["messages"][0]["content"])

    def test_one_post_no_dns_or_proxy(self):
        with (
            patch.dict(os.environ, {"HTTP_PROXY": "http://127.0.0.1:1", "NO_PROXY": ""}),
            patch("socket.getaddrinfo", side_effect=AssertionError("DNS")),
        ):
            result = self.send(" \n" + BRIEF + "\n")
        self.assertEqual(result["source"], "llm")
        self.assertEqual(result["original"], " \n" + BRIEF + "\n")
        self.assertEqual(result["prompt"], DRAFT["prompt"])
        self.assertEqual(result["story"], {"beats": DRAFT["beats"], "ambience": DRAFT["ambience"]})
        self.assertEqual(len(self.server.events), 1)
        path, headers, body = self.server.events[0]
        self.assertEqual(path, "/v1/chat/completions")
        self.assertNotIn("Authorization", headers)
        self.assertNotIn("Cookie", headers)
        self.assertFalse(body["stream"])
        self.assertEqual(body["model"], MODEL)
        self.assertEqual([m["role"] for m in body["messages"]], ["system", "user"])
        self.assertEqual(
            json.loads(body["messages"][1]["content"]),
            {"brief": BRIEF, "seconds": 2.5, "ranges": result["timestamps"], "first_frame": True},
        )

    def test_ipv6_if_available(self):
        try:
            server = stub(socket.AF_INET6)
        except OSError as exc:
            self.skipTest(str(exc))
        try:
            result = direct(
                BRIEF, endpoint=server.base + "/v1/chat/completions", model=MODEL, action="rewrite"
            )
            self.assertEqual(result["source"], "llm")
            self.assertEqual(server.events[0][0], "/v1/chat/completions")
        finally:
            server.shutdown()
            server.server_close()

    def test_fenced_valid_reply(self):
        self.server.response = response("```json\n" + json.dumps(DRAFT) + "\n```")
        self.assertEqual(self.send()["source"], "llm")

    def test_http_redirect_denied_and_no_retry(self):
        for code in (301, 302, 303, 307, 308, 400, 429, 500):
            with self.subTest(code=code):
                self.server.code = code
                self.server.events.clear()
                self.assertLocal(self.send())
                self.assertEqual(len(self.server.events), 1)

    def test_malformed_model_outputs(self):
        variants = [
            b"not JSON",
            b"\xff",
            b"null",
            encode({"choices": []}),
            response("no JSON"),
            response(DRAFT, finish="length"),
            response(DRAFT, tool_calls=[{}]),
            response(DRAFT, function_call={"name": "other"}),
            response(DRAFT, refusal="declined"),
            response({**DRAFT, "url": "http://example.invalid"}),
            response({**DRAFT, "prompt": "\x00"}),
            response({**DRAFT, "prompt": "a" * 5001}),
            response({**DRAFT, "ambience": "a" * 321}),
            response({**DRAFT, "ambience": False}),
            response({**DRAFT, "beats": ["a", "b"]}),
            response({**DRAFT, "beats": ["a", "b", "c" * 321]}),
            response({**DRAFT, "beats": ["a", "b", " "]}),
            response({**DRAFT, "beats": ["a", 42, "b"]}),
            response('{"prompt":"x","prompt":"y","beats":["a","b","c"],"ambience":""}'),
            response("[" * 1100 + "null" + "]" * 1100),
        ]
        for invalid in variants:
            with self.subTest(n=len(invalid)):
                self.server.response = invalid
                self.assertLocal(self.send())

    def test_response_limits(self):
        for mode, body in (
            ("gzip", response(DRAFT)),
            ("truncated", response(DRAFT)),
            ("", "x" * 65537),
            ("no-length", "x" * 65537),
        ):
            with self.subTest(mode=mode):
                self.server.mode = mode
                self.server.response = body if isinstance(body, bytes) else body.encode()
                self.assertLocal(self.send())

    def test_absolute_timeout(self):
        for mode in ("drip", "stall"):
            with self.subTest(mode=mode):
                self.server.mode = mode
                t = time.monotonic()
                result = self.send(timeout=0.18)
                self.assertLess(time.monotonic() - t, 1.0)
                self.assertLocal(result)
                self.assertIn("超时", result["warning"])

    def test_quote_loss_falls_back(self):
        original = "他走到桥上，说：“明天见。”"
        self.assertLocal(self.send(original), original)
        self.server.response = response({**DRAFT, "prompt": "他走到桥上，说：“明天见。”"})
        self.assertEqual(self.send(original)["source"], "llm")

    def test_does_not_echo_error_details(self):
        self.server.response = b"{PRIVATE_STUB_MARKER"
        result = self.send()
        self.assertLocal(result)
        self.assertNotIn("PRIVATE_STUB_MARKER", json.dumps(result))
        self.assertNotIn(self.server.base, json.dumps(result))


if __name__ == "__main__":
    unittest.main()
