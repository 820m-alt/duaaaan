# SPDX-License-Identifier: GPL-3.0-or-later
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import prepare


class Compat(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.src, self.old, self.comfy, self.out = (root/n for n in ("src", "old", "comfy", "out"))
        self.nd = self.comfy/"custom_nodes"/prepare.PACK
        for d in (self.src/"scripts", self.src/"tools", self.old/".venv/bin",
                  self.nd/"assets/qwen35", self.comfy/"comfy", self.comfy/"models"):
            d.mkdir(parents=True)
        for name in ("python", "python3"):
            exe = self.old/".venv/bin"/name
            exe.touch(mode=0o700)
        (self.old/"edition.txt").write_text("stream")
        for file in (self.src/"studio",self.src/"scripts/use_v1.sh",self.nd/"assets/qwen35/tokenizer.json",
                     self.comfy/"main.py", *(self.src/"tools"/name for name in prepare.PINS)):
            file.touch()
        self.digest = hashlib.sha256(b"").hexdigest()
        for p in (patch.object(prepare, "PINS", dict.fromkeys(prepare.PINS, self.digest)),
                  patch.object(prepare, "MAIN", self.digest)):
            p.start()
            self.addCleanup(p.stop)

    def stage(self):
        return prepare.stage(self.src, self.old, self.comfy, self.out)

    def test_fresh_destination(self):
        self.out.mkdir()
        with self.assertRaises(FileExistsError):
            self.stage()
        self.out = self.src/"nested"
        with self.assertRaises(ValueError):
            self.stage()

    def test_broken_link_destination(self):
        self.out.symlink_to("absent")
        with self.assertRaises(FileExistsError):
            self.stage()
        self.assertTrue(self.out.is_symlink())

    def test_wrong_edition(self):
        (self.old/"edition.txt").write_text("lite")
        with self.assertRaisesRegex(ValueError, "Stream"):
            self.stage()

    def test_wrong_comfy(self):
        (self.comfy/"main.py").write_text("another release")
        with self.assertRaisesRegex(ValueError, "revision"):
            self.stage()

    def test_wrong_transform(self):
        (self.src/"tools/prepare_nd24.py").write_text("raise AssertionError")
        with self.assertRaisesRegex(ValueError, "revision"):
            self.stage()

    def test_private_paths(self):
        (self.comfy/"models/a.pt").touch()
        (self.comfy/"comfy/log.db").touch()
        (self.comfy/"extra_model_paths.yaml").touch()
        (self.comfy/"comfy/unsafe").symlink_to(self.old)
        prepare.copy_comfy(self.comfy, self.out)
        self.assertFalse((self.out/"extra_model_paths.yaml").exists())
        for name in ("comfy","models","custom_nodes"):
            self.assertEqual(list((self.out/name).iterdir()), [])

    def test_nd_symlink(self):
        (self.nd/"extra").symlink_to(self.old)
        with self.assertRaisesRegex(ValueError, "symlinks"):
            self.stage()

    def test_failed_build(self):
        def fail(nd, path):
            path.mkdir()
            raise ValueError("incompatible")
        with patch("runpy.run_path", return_value={"build":fail}):
            with self.assertRaisesRegex(ValueError, "incompatible"):
                self.stage()
        self.assertFalse(self.out.exists())
        self.assertFalse(list(self.out.parent.glob(".stream-stage-*")))
