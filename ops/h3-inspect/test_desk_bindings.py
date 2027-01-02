# SPDX-License-Identifier: MIT
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import desk


class DeskBindings(unittest.TestCase):
    def test_optional_manifest(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            key = "diffusion_models/minimax_h3_fl2va_pruned_int8_convrot.safetensors"
            f = root/"diffusion_models/sub/test.safetensors"
            f.parent.mkdir(parents=True)
            f.write_bytes(b"x")
            p = root/"bindings.json"
            p.write_text(json.dumps({key:f.relative_to(root).as_posix()}))
            with patch.object(desk.check, "manifest", return_value={key:(1,"0"*64)}):
                data = desk.dispatch({"action":"build","template":"i2v"},root,bindings=p)
                top = next(n for n in data["workflow"]["nodes"] if n["id"]==105)
                self.assertEqual(top["widgets_values_named"]["unet_name"], "sub/test.safetensors")
                inner = data["workflow"]["definitions"]["subgraphs"][0]["nodes"]
                self.assertEqual(next(n for n in inner if n["id"]==6)["widgets_values"][0],"sub/test.safetensors")
                f.write_bytes(b"xx")
                with self.assertRaises(ValueError):
                    desk.dispatch({"action":"status","template":"i2v"},root,bindings=p)
                for bad in ("../bad","vae/wrong.safetensors","/elsewhere/file",123):
                    p.write_text(json.dumps({key:bad}))
                    with self.assertRaises(ValueError):
                        desk.dispatch({"action":"build","template":"i2v"},root,bindings=p)
