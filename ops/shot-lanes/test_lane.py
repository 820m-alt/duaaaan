# SPDX-License-Identifier: GPL-3.0-or-later
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import lane


class Lanes(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.models = self.root/"models"
        self.models.mkdir()
        self.work = self.root/"shots"
        (self.root/"edition.txt").write_text("stream\n")
        self.cli = ["lane.py", "1", "start", "--models", str(self.models), "--studio",
                    str(self.root), "--work", str(self.work)]
        self.listing = "\n".join(
            f"{i}, GPU-0000000{i}-1234-bbbb-0000-000000000000, NVIDIA GeForce RTX 5090, 32607"
            for i in (2, 0, 1))

    def test_separate_ports_workspaces(self):
        envs = [lane.settings(n, self.work, self.models) for n in range(3)]
        self.assertEqual(len({env[k] for env in envs for k in ("PORT","COMFY_PORT")}), 6)
        self.assertEqual(len({env["MAGI_HOME"] for env in envs}), 3)
        self.assertEqual({env["WEIGHTS_DIR"] for env in envs}, {str(self.models)})
        self.assertTrue(all(env["MAGI_READONLY"] == "1" for env in envs))

    def test_index_is_physical(self):
        self.assertTrue(lane.device_uuid(1, self.listing).startswith("GPU-00000001-"))

    def test_wrong_device(self):
        for listing in (self.listing.replace("32607", "24564"),
                        self.listing.replace("5090", "5090 D", 1), self.listing+"\n"+self.listing,
                        self.listing.replace("GPU-00000001-", "GPU-00000002-"),
                        self.listing.replace("GPU-", "MIG-"), ""):
            with self.subTest(listing=listing), self.assertRaises(ValueError):
                lane.device_uuid(1, listing)
        with self.assertRaises(ValueError):
            lane.device_uuid(4, self.listing)

    def test_no_disk_writes_in_default_plan(self):
        del self.cli[2]
        with patch("sys.argv", self.cli), patch("sys.stdout", new_callable=io.StringIO) as result:
            lane.main()
            self.assertEqual(json.loads(result.getvalue())["PORT"], "16007")
            self.assertFalse(self.work.exists())

    def test_workspace_alias(self):
        with self.assertRaises(ValueError):
            lane.settings(0, self.models, self.models)
        self.work.mkdir()
        (self.work/"gpu-1").symlink_to(self.models, target_is_directory=True)
        with self.assertRaises(ValueError):
            lane.settings(1, self.work, self.models)

    def test_respect_existing_mask(self):
        with patch.dict(os.environ, {"CUDA_VISIBLE_DEVICES": "2"}), patch("sys.argv", self.cli):
            with self.assertRaisesRegex(ValueError, "mask"):
                lane.main()

    def start(self, missing):
        data = {"missing_bytes": missing, "unverified": []}
        with patch.dict(os.environ, {}, clear=True), patch("sys.argv", self.cli), \
             patch("subprocess.check_output", side_effect=[self.listing, json.dumps(data)]), \
             patch("subprocess.run"), patch("os.chdir"), patch("os.execve") as launch:
            lane.main()
            command, args, env = launch.call_args.args
            self.assertEqual(args, [str(self.root/"studio"), "start"])
            self.assertEqual(env["CUDA_VISIBLE_DEVICES"], lane.device_uuid(1, self.listing))
            self.assertEqual(env["COMFY_PORT"], "18189")

    def test_clean_start_arguments(self):
        self.start(0)

    def test_missing_models(self):
        with self.assertRaisesRegex(ValueError, "verify"):
            self.start(1)

    def test_access_code_not_redirectable(self):
        self.cli[2] = "key"
        with patch("sys.argv", self.cli), patch("sys.stdout", new_callable=io.StringIO):
            with self.assertRaisesRegex(ValueError, "private"):
                lane.main()

    def test_idle_port_is_not_a_service(self):
        self.cli[2] = "status"
        with patch("sys.argv", self.cli), self.assertRaises(FileNotFoundError):
            lane.main()
