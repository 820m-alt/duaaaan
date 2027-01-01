"""Run from a Studio or handoff root where the original Stream 01 graph exists."""
import io
import json
import os
from pathlib import Path
from contextlib import redirect_stdout, redirect_stderr
import tempfile
import unittest
from unittest.mock import patch

import make_stream_ab as ab


class AB(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = ab.read_template()

    def test_shared_sampler_and_safe_outputs(self):
        g = ab.build(self.raw)["prompt"]
        src = json.loads(self.raw)["prompt"]
        self.assertEqual({k: v for k, v in g.items() if k in src and k != "14"},
                         {k: v for k, v in src.items() if k != "14"})
        self.assertEqual(sum(n["class_type"] == "SamplerCustomAdvanced" for n in g.values()), 1)
        self.assertEqual(sum(n["class_type"] == "VAELoader" for n in g.values()), 1)
        self.assertEqual(g["31"], {"class_type": "VAEComputeDtype",
                                   "inputs": {"vae": ["10", 0], "dtype": "fp32"}})
        self.assertEqual(g["32"]["inputs"], {"samples": ["9", 0], "vae": ["31", 0]})
        self.assertEqual(g["11"]["inputs"], {"samples": ["9", 0], "vae": ["10", 0]})
        self.assertEqual(g["13"]["inputs"]["images"], ["11", 0])
        self.assertEqual(g["14"]["inputs"]["video"], ["13", 0])
        saves = {k: v for k, v in g.items() if v["class_type"].startswith("Save")}
        self.assertEqual(set(saves), {"14", "35", "36"})
        self.assertEqual({n["inputs"]["filename_prefix"] for n in saves.values()},
                         {"PreviewStudio/AB/" + s for s in ("A-default-f12","B-fp32-f12","A-video-f12")})

    def test_frame_after_decode(self):
        for frame in (0, 12, 24, None):
            g = ab.build(self.raw, frame)["prompt"]
            for decode, pick, save in (("11","33","35"), ("32","34","36")):
                if frame is None:
                    self.assertNotIn(pick, g)
                    self.assertEqual(g[save]["inputs"]["images"], [decode, 0])
                else:
                    self.assertEqual(g[pick], {"class_type": "ImageFromBatch", "inputs": {
                        "image": [decode, 0], "batch_index": frame, "length": 1}})
                    self.assertEqual(g[save]["inputs"]["images"], [pick, 0])

    def test_changed_workflow_is_rejected(self):
        for key in ("2","9","10","11","13","14"):
            altered = json.loads(self.raw)
            altered["prompt"][key]["inputs"]["filename_prefix"] = "../outside"
            with self.assertRaises(ValueError):
                ab.build(json.dumps(altered).encode())
        with self.assertRaises(ValueError):
            ab.build(self.raw + b"\n")
        with patch.dict(ab.CHECKS, {"11": ("VAEDecode", dict(samples=["9",1], vae=["10",0]))}):
            with self.assertRaisesRegex(ValueError, "11"):
                ab.build(self.raw)

    def test_no_arbitrary_path_or_frame(self):
        for value in (False, 1.2, -1, 25, "1"):
            with self.assertRaises(ValueError):
                ab.build(self.raw, value)
        with redirect_stderr(io.StringIO()):
            for args in (["../file"], ["--output", "anything"], ["--command","anything"],
                         ["--frame","25"], ["--all-frames","--frame","0"]):
                with self.assertRaises(SystemExit):
                    ab.main(args)

    def test_offline_cli_read_only_template(self):
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            old = Path.cwd()
            try:
                os.chdir(tmp)
                self.assertEqual(ab.main([]), 1)
                src = Path("source/magi2-studio") / ab.SOURCE
                src.parent.mkdir(parents=True)
                src.write_bytes(self.raw)
                self.assertEqual(ab.main([]), 0)
                out = Path("stream-01-vae-ab-f12.api.json")
                before = out.read_bytes()
                self.assertEqual(json.loads(before), ab.build(self.raw))
                self.assertEqual(ab.main([]), 2)
                self.assertEqual(out.read_bytes(), before)
                self.assertEqual(src.read_bytes(), self.raw)
                self.assertEqual(ab.main(["--all-frames"]), 0)
                self.assertTrue(Path("stream-01-vae-ab-all.api.json").is_file())
                src.rename(src.with_suffix(".bak"))
                src.symlink_to(src.with_suffix(".bak").name)
                self.assertEqual(ab.main(["--frame","1"]), 1)
            finally:
                os.chdir(old)


if __name__ == "__main__":
    unittest.main()
