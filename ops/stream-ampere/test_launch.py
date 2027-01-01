# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2027 820m-alt and contributors
"""No GPU, network, service or full model files. All writes stay in a fresh test directory."""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import launch
import prepare
import runner


class StreamLaunch(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name).resolve()
        self.app = self.root/"RC4 套件"
        self.old = self.root/"old"
        self.out = self.root/"my private"
        self.cache = self.root/"weights"
        self.comfy = self.root/"ComfyUI"
        self.node = self.comfy/"custom_nodes"/prepare.PACK
        for d in (self.cache, self.node/"assets/qwen35", self.app/"tools", self.app/"scripts",
                  self.app/"resources", self.app/"frontend/dist", self.old/".venv/bin"):
            d.mkdir(parents=True)
        for name in ("python", "python3"):
            (self.old/".venv/bin"/name).symlink_to(sys.executable)
        (self.old/"edition.txt").write_text("stream\n")
        (self.old/".venv/pyvenv.cfg").write_text("version = 3.12.2\n")
        for path in ("scripts/use_v1.sh", "tools/cli.py", "tools/models.py", "frontend/dist/index.html"):
            (self.app/path).touch()
        for name in prepare.PINS:
            (self.app/"tools"/name).touch()
        (self.node/"assets/qwen35/tokenizer.json").touch()
        (self.comfy/"main.py").touch()
        (self.app/"resources/models-lite.json").write_text("[]")
        (self.app/"resources/adapter.json").write_text('{"path":"loras/test.pt","bytes":3}')
        (self.cache/"kept").write_bytes(b"original-data")
        (self.app/"studio").write_text('printf "%s\\n" "$MAGI_EDITION" "$MAGI_HOME" "$WEIGHTS_DIR" "$COMFY_DIR" "$@"\n')
        (self.app/"studio").chmod(0o700)
        self.args = ["--legacy", str(self.old), "--studio", str(self.app),
                     "--models", str(self.cache), "--out", str(self.out)]
        empty = hashlib.sha256(b"").hexdigest()
        def fake_build(nd, root):
            target = root/prepare.PACK
            (target/"vendor/magi2").mkdir(parents=True)
            (root/"stream_runtime").symlink_to(prepare.PACK+"/vendor/magi2")
            (target/"STUDIO_CHANGES.json").write_text('{"modified_sha256":{}}')
            return target
        prep = vars(prepare)
        def pinned(path):
            if Path(path).name == "prepare.py":
                return prep
            return {"render": lambda nd: {}, "build": fake_build}
        for ctx in (patch.object(prepare, "MAIN", empty),
                    patch.object(prepare, "PINS", dict.fromkeys(prepare.PINS, empty)),
                    patch("runpy.run_path", side_effect=pinned)):
            ctx.start()
            self.addCleanup(ctx.stop)

    def launch(self, extra=(), expected=0):
        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(launch.main(self.args + list(extra)), expected)

    def build(self):
        self.launch(["--create"])
        return json.loads((self.out/"settings.json").read_text())

    def test_no_args_no_writes(self):
        before = set(self.root.rglob("*"))
        with patch.object(prepare, "stage", side_effect=AssertionError("unexpected build")):
            self.launch()
        self.assertEqual(before, set(self.root.rglob("*")))

    def test_exclusive_output(self):
        self.out.mkdir()
        (self.out/"keep").write_text("untouched")
        self.launch(["--create"], 2)
        self.assertEqual((self.out/"keep").read_text(), "untouched")
        for p in (self.cache,self.app,self.old,self.comfy,self.node):
            self.launch(["--create", "--out", str(p/"nested")], 2)
            self.assertFalse((p/"nested").exists())

    def test_no_unsafe_links(self):
        self.out.symlink_to(self.root/"absent")
        self.launch(["--create"], 2)
        self.assertTrue(self.out.is_symlink())

    def test_wrong_install(self):
        (self.old/"edition.txt").write_text("lite")
        self.launch(["--create"], 2)
        (self.old/"edition.txt").write_text("stream")
        (self.old/".venv/pyvenv.cfg").write_text("version = 3.11.3\n")
        self.launch(["--create"], 2)
        self.assertFalse(self.out.exists())

    def test_different_comfy_revision(self):
        (self.comfy/"main.py").write_text("changed")
        self.launch(["--create"],2)
        self.assertFalse(self.out.exists())

    def test_reusable_entry(self):
        self.build()
        self.assertEqual(self.out.stat().st_mode & 0o777, 0o700)
        self.assertEqual((self.out/"ampere").stat().st_mode & 0o777, 0o700)
        before = set(self.root.rglob("*"))
        self.launch(["--create"], 2)
        self.assertEqual(before, set(self.root.rglob("*")))
        for token in ["doctor","status","weights"]:
            lines = subprocess.check_output([sys.executable,"-B",str(self.out/"ampere"),token],text=True).splitlines()
            self.assertEqual(lines[:4], ["stream", str(self.out/"home"), str(self.out/"home/models"),
                                         str(self.out/"runtime/ComfyUI")])
            self.assertEqual(lines[4:], ["weights","--plan"] if token=="weights" else [token])
        self.assertEqual((self.cache/"kept").read_bytes(), b"original-data")
        self.assertEqual(len(list(self.cache.iterdir())),1)

    def test_sanitise_env(self):
        cfg=self.build()
        with patch.dict(os.environ, {"MAGI_HOME":"UNEXPECTED", "MAGI_LOCAL":"1", "STUDIO_PORTAL":"1",
                                    "WEIGHTS_DIR":"WRONG","STREAM_LIMIT_GIB":"24", "PYTHONPATH":"/tmp/notused",
                                    "STUDIO_DIRECTOR_ENDPOINT":"private", "BASH_ENV":"private"}):
            call, env=runner.command(self.out,cfg,["start","--safe","--no-cache"])
        self.assertEqual(call[-1],"start")
        self.assertEqual(env["STUDIO_COMFY_CACHE_NONE"],"1")
        self.assertEqual(env["STREAM_SAFE"],"1")
        self.assertEqual(env["STUDIO_LEGACY_ROOT"],str(self.out/"runtime"))
        self.assertEqual(env["WEIGHTS_DIR"],str(self.out/"home/models"))
        for name in ("STUDIO_PORTAL","MAGI_LOCAL","STREAM_LIMIT_GIB","PYTHONPATH","BASH_ENV","STUDIO_DIRECTOR_ENDPOINT"):
            self.assertNotIn(name, env)

    def test_opt_in_local_director(self):
        cfg = self.build()
        call,env = runner.command(self.out,cfg,["start","--portal","--director","qwen2.5:1.5b"])
        self.assertEqual(call[-2:],["start","--portal"])
        self.assertEqual(env["STUDIO_DIRECTOR_ENDPOINT"],"http://127.0.0.1:11434/v1")
        self.assertEqual(env["STUDIO_DIRECTOR_MODEL"],"qwen2.5:1.5b")
        _,env = runner.command(self.out,cfg,["serve","--director-port=8080","--director","Qwen3-8B"])
        self.assertEqual(env["STUDIO_DIRECTOR_ENDPOINT"],"http://127.0.0.1:8080/v1")
        self.assertEqual(env["STUDIO_DIRECTOR_MODEL"],"Qwen3-8B")

    def test_director_rejects_unusable_endpoint(self):
        cfg=self.build()
        for options in (["--director-port","8000"],["--director","https://example.org"],
                        ["--director","../bad"],["--director","local","--director-port","65536"],
                        ["--director","local","--director-port","6006"],
                        ["--director","local","--director-port","8188"]):
            with self.assertRaises(ValueError):
                runner.command(self.out,cfg,["start",*options])

    def test_explicit_download_only(self):
        self.assertEqual(runner.weights([],None),["weights","--plan"])
        self.assertEqual(runner.weights(["--source","hf"],None),["weights","--plan","--source","hf"])
        self.assertEqual(runner.weights(["--verify"],self.cache),["weights","--verify","--reuse",str(self.cache)])
        self.assertEqual(runner.weights(["--download","--only","adapter"],None),["weights","--only","adapter"])
        for bad in (["--root","/tmp/elsewhere"], ["--ro","/tmp"], ["--verify","--download"]):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                runner.weights(bad,None)

    def test_no_setup_or_destination_escape(self):
        cfg=self.build()
        for bad in (["setup"],["int4"],["arbitrary"],["run","--export=../bad.json"],
                    ["save","id","--save","/elsewhere/out.mp4"],["wait","id","--sa=../bad"]):
            with self.assertRaises(ValueError):
                runner.command(self.out,cfg,bad)
        (self.out/"home/cache").rmdir()
        (self.out/"home/cache").symlink_to(self.cache)
        with self.assertRaises(ValueError):
            runner.command(self.out,cfg,["start"])

    def test_commands_and_benchmark(self):
        self.args+=["--port","6106","--engine-port","8198"]
        cfg=self.build()
        for cmd in runner.COMMANDS-{"weights"}:
            call,env=runner.command(self.out,cfg,[cmd])
            self.assertEqual(call[-1],cmd)
            self.assertEqual(env["PORT"], "6106")
            self.assertEqual(env["COMFY_PORT"], "8198")
        call,_=runner.command(self.out,cfg,["benchmark","--native","--tag","fox"])
        self.assertEqual(call[0],str(self.out/"runtime/.venv/bin/python"))
        self.assertIn("--require-no-cache",call)
        self.assertIn("--native",call)

    def test_invalid_port(self):
        self.launch(["--create","--port","8188"],2)
        self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
