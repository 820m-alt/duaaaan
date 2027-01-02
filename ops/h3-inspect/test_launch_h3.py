# SPDX-License-Identifier: MIT
import json
from pathlib import Path
import tempfile
import unittest

import launch_h3 as launch


class LaunchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.engine = self.root/"engine"
        self.models = self.root/"models"
        self.home = self.root/"data"
        self.models.mkdir()
        (self.engine/"comfy").mkdir(parents=True)
        (self.engine/"main.py").touch()
        (self.engine/"comfy/cli_args.py").touch()

    def test_only_write_new_workspace(self):
        before = list(self.engine.rglob("*"))
        launch.create(self.home, self.engine)
        launch.verify(self.home)
        self.assertEqual(before, list(self.engine.rglob("*")))
        self.assertEqual(list(self.models.iterdir()), [])
        self.assertTrue((self.home/"input/h3-boat.png").is_file())
        self.assertTrue((self.home/"input/h3-lake.png").is_file())
        self.assertFalse((self.engine/"custom_nodes").exists())
        with self.assertRaises(ValueError):
            launch.create(self.home, self.engine)
        (self.home/"input/h3-boat.png").write_bytes(b"existing private file")
        with self.assertRaises(ValueError):
            launch.verify(self.home)
        self.assertEqual((self.home/"input/h3-boat.png").read_bytes(), b"existing private file")

    def test_stale_plugin_is_not_reinstalled(self):
        launch.create(self.home, self.engine)
        loc = self.home / "custom_nodes" / launch.ADDON / "web/bridge.js"
        loc.write_text("modified")
        with self.assertRaises(ValueError):
            launch.verify(self.home)
        self.assertEqual(loc.read_text(), "modified")

    def test_conflicting_roots(self):
        self.assertEqual(launch.paths(self.engine,self.home,self.models),
                         (self.engine,self.home,self.models))
        for workspace in [self.root, self.engine, self.models, self.engine/"temp",
                          self.models/"shadow", self.root/"abc/../name"]:
            with self.assertRaises(ValueError):
                launch.paths(self.engine,workspace,self.models)

    def test_flags(self):
        for mode in ("default","pytorch","lowvram","cpu-check"):
            cmd = launch.command(self.engine,self.home,self.models,18762,mode,2)
            self.assertEqual(cmd[cmd.index("--listen")+1],"127.0.0.1")
            for name in ("--offline","--disable-all-custom-nodes","--cache-none","--disable-auto-launch"):
                self.assertIn(name,cmd)
            self.assertEqual(cmd[cmd.index("--base-directory")+1],str(self.home))
            self.assertEqual("--cpu" in cmd,mode=="cpu-check")
            self.assertEqual("--disable-dynamic-vram" in cmd,mode in ("lowvram","cpu-check"))
            self.assertEqual("--use-pytorch-cross-attention" in cmd,mode in ("lowvram","pytorch"))
            self.assertEqual("--disable-async-offload" in cmd,mode=="lowvram")
            self.assertEqual(cmd[-1],"duaaaan_h3")

    def test_invalid_args(self):
        for port,mode,reserve in ((1,"default",2),(70000,"default",2),(12000,"bad",2),(12000,"cpu-check",-1)):
            with self.assertRaises(ValueError):
                launch.command(self.engine,self.home,self.models,port,mode,reserve)


if __name__ == "__main__":
    unittest.main()
