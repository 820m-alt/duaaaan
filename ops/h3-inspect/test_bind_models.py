# SPDX-License-Identifier: MIT
"""Regression tests for local H3 model discovery and loader-only graph edits.

The model fixtures are tiny synthetic byte strings in a temporary directory.
No ComfyUI installation, real weights or network service is needed.
"""

from __future__ import annotations

import copy
import hashlib
from pathlib import Path
import tempfile
import unittest

import bind_models as b


def entry(data: bytes) -> tuple[int, str]:
    return len(data), hashlib.sha256(data).hexdigest()


class ResolveTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.key = "diffusion_models/h3.safetensors"
        self.data = b"model-A"
        self.entries = {self.key: entry(self.data)}

    def put(self, relative: str, data: bytes) -> None:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def test_exact_location_outranks_other_copies(self):
        for path in ("diffusion_models/a/another.safetensors",
                     "diffusion_models/a/h3.safetensors", self.key):
            self.put(path, self.data)
        self.assertEqual(b.resolve(self.root, self.entries), {self.key: self.key})

    def test_wrong_hash_at_original_location_does_not_hide_a_good_copy(self):
        self.put(self.key, b"model-B")
        self.put("diffusion_models/a/h3.safetensors", b"model-C")
        self.put("diffusion_models/b/short.safetensors", b"x")
        target = "diffusion_models/备选/版本一/renamed.safetensors"
        self.put(target, self.data)
        self.assertEqual(b.resolve(self.root, self.entries), {self.key: target})
        self.assertEqual((self.root / self.key).read_bytes(), b"model-B")
        self.assertEqual((self.root / target).read_bytes(), self.data)

    def test_matching_basename_outranks_earlier_renamed_file(self):
        self.put("diffusion_models/a/other.safetensors", self.data)
        target = "diffusion_models/z/h3.safetensors"
        self.put(target, self.data)
        self.assertEqual(b.resolve(self.root, self.entries), {self.key: target})

    def test_equal_priority_uses_relative_path_order(self):
        for filename in ("h3.safetensors", "renamed.safetensors"):
            with self.subTest(filename=filename), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                # Create candidates in reverse order so filesystem order cannot decide.
                for folder in ("z", "m", "a"):
                    candidate = root / "diffusion_models" / folder / filename
                    candidate.parent.mkdir(parents=True)
                    candidate.write_bytes(self.data)
                self.assertEqual(
                    b.resolve(root, self.entries),
                    {self.key: "diffusion_models/a/" + filename},
                )

    def test_categories_and_same_size_different_digests(self):
        entries = {
            "vae/video.safetensors": entry(b"video"),
            "vae/audio.safetensors": entry(b"audio"),
            "text_encoders/old.safetensors": entry(b"words"),
        }
        self.put("vae/a.safetensors", b"audio")
        self.put("vae/b.safetensors", b"video")
        self.put("text_encoders/sub/new.safetensors", b"words")
        self.put("loras/video.safetensors", b"video")
        self.assertEqual(b.resolve(self.root, entries), {
            "vae/video.safetensors": "vae/b.safetensors",
            "vae/audio.safetensors": "vae/a.safetensors",
            "text_encoders/old.safetensors": "text_encoders/sub/new.safetensors",
        })

    def test_missing_or_mismatched_files_fail_closed(self):
        with self.assertRaises(ValueError):
            b.resolve(self.root, self.entries)
        self.put("vae/h3.safetensors", self.data)
        self.put(self.key, b"model-B")
        self.put("diffusion_models/nested/h3.safetensors", self.data + b"!")
        self.put("diffusion_models/renamed.safetensors", b"model-C")
        with self.assertRaises(ValueError):
            b.resolve(self.root, self.entries)

    def test_missing_one_of_multiple_entries_does_not_return_partial_map(self):
        self.put(self.key, self.data)
        entries = {**self.entries, "loras/turbo.safetensors": entry(b"turbo")}
        with self.assertRaises(ValueError):
            b.resolve(self.root, entries)


class RemapTests(unittest.TestCase):
    # Each row is (node type, loader field, category, original, replacement).
    LOADERS = (
        ("UNETLoader", "unet_name", "diffusion_models", "h3.safetensors", "v2/base.safetensors"),
        ("CLIPLoader", "clip_name", "text_encoders", "qwen.safetensors", "编码器/q.safetensors"),
        ("VAELoader", "vae_name", "vae", "video.safetensors", "h3/video.safetensors"),
        ("VAELoader", "vae_name", "vae", "audio.safetensors", "sound.safetensors"),
        ("LoraLoaderModelOnly", "lora_name", "loras", "turbo.safetensors", "extras/t.safetensors"),
        ("LatentUpscaleModelLoader", "model_name", "latent_upscale_models",
         "up.safetensors", "levels/2x/up.safetensors"),
    )

    def setUp(self):
        self.mapping = {
            f"{category}/{old}": f"{category}/{new}"
            for _, _, category, old, new in self.LOADERS
        }

    def assert_only_edits(self, doc, expected):
        before = copy.deepcopy(doc)
        mapping_before = copy.deepcopy(self.mapping)
        changed = b.remap(doc, self.mapping)
        self.assertIsInstance(changed, dict)
        self.assertIsNot(changed, doc)
        self.assertEqual(doc, before, "source graph was modified")
        self.assertEqual(self.mapping, mapping_before, "mapping was modified")
        self.assertEqual(changed, expected)

    def test_ui_top_level_and_subgraph_keep_both_widget_forms_in_sync(self):
        outer = []
        inner = []
        for ident, (kind, field, _, old, _) in enumerate(self.LOADERS, 1):
            node = {
                "id": ident,
                "type": kind,
                "widgets_values": [old],
                "widgets_values_named": {field: old},
                "title": old,
                "properties": {"models": [{"name": old}], "description": old},
            }
            if kind == "UNETLoader":
                node["widgets_values"].append("default")
                node["widgets_values_named"]["weight_dtype"] = "default"
            if kind == "LoraLoaderModelOnly":
                node["widgets_values"].append(0.75)
                node["widgets_values_named"]["strength_model"] = 0.75
            (outer if ident % 2 else inner).append(node)
        outer.append({"id": 7, "type": "subgraph-id", "widgets_values": ["h3.safetensors"],
                      "widgets_values_named": {"prompt": "h3.safetensors"}})
        inner.append({"id": 8, "type": "CLIPTextEncode", "widgets_values": ["qwen.safetensors"],
                      "widgets_values_named": {"text": "qwen.safetensors"}})
        doc = {
            "nodes": outer,
            "definitions": {"subgraphs": [{"id": "subgraph-id", "nodes": inner, "links": []}]},
            "extra": {"title": "h3.safetensors", "model_name": "up.safetensors"},
            "links": [],
        }
        expected = copy.deepcopy(doc)
        for group in (expected, expected["definitions"]["subgraphs"][0]):
            for node in group["nodes"]:
                if node["id"] <= len(self.LOADERS):
                    _, field, _, _, new = self.LOADERS[node["id"] - 1]
                    node["widgets_values"][0] = new
                    node["widgets_values_named"][field] = new
        self.assert_only_edits(doc, expected)

    def test_ui_legacy_positional_or_named_only_and_no_substring_replacements(self):
        doc = {"nodes": [
            {"id": 1, "type": "UNETLoader", "widgets_values": ["h3.safetensors", "default"]},
            {"id": 2, "type": "VAELoader", "widgets_values_named": {"vae_name": "video.safetensors"}},
            {"id": 3, "type": "LoadImage", "widgets_values": ["h3.safetensors", "image"]},
            {"id": 4, "type": "MarkdownNote", "widgets_values": ["h3.safetensors"]},
            {"id": 5, "type": "UNETLoader", "widgets_values": ["my-h3.safetensors", "default"]},
        ]}
        expected = copy.deepcopy(doc)
        expected["nodes"][0]["widgets_values"][0] = "v2/base.safetensors"
        expected["nodes"][1]["widgets_values_named"]["vae_name"] = "h3/video.safetensors"
        self.assert_only_edits(doc, expected)

    def test_api_prompt_preserves_non_loaders_metadata_and_links(self):
        prompt = {}
        for ident, (kind, field, _, old, _) in enumerate(self.LOADERS, 1):
            prompt[str(ident)] = {
                "class_type": kind,
                "inputs": {field: old},
                "_meta": {"title": old, field: old},
            }
        prompt["5"]["inputs"].update(model=["1", 0], strength_model=0.75)
        prompt["7"] = {"class_type": "CLIPTextEncode",
                       "inputs": {"text": "h3.safetensors", "clip": ["2", 0]}}
        prompt["8"] = {"class_type": "PrimitiveStringMultiline",
                       "inputs": {"value": "Use qwen.safetensors and video.safetensors"}}
        prompt["9"] = {"class_type": "SaveVideo",
                       "inputs": {"filename_prefix": "audio.safetensors"}}
        prompt["10"] = {"class_type": "UNETLoader", "inputs": {"unet_name": ["11", 0]}}
        prompt["11"] = {"class_type": "PrimitiveString", "inputs": {"value": "h3.safetensors"}}
        doc = {"prompt": prompt, "client_id": "h3.safetensors",
               "extra_data": {"model_name": "up.safetensors", "prompt": "h3.safetensors"}}
        expected = copy.deepcopy(doc)
        for ident, (_, field, _, _, new) in enumerate(self.LOADERS, 1):
            expected["prompt"][str(ident)]["inputs"][field] = new
        self.assert_only_edits(doc, expected)

    def test_identical_basenames_in_two_categories_do_not_collide(self):
        self.mapping = {
            "vae/common.safetensors": "vae/audio/new.safetensors",
            "loras/common.safetensors": "loras/fast/new.safetensors",
        }
        doc = {"prompt": {
            "1": {"class_type": "VAELoader", "inputs": {"vae_name": "common.safetensors"}},
            "2": {"class_type": "LoraLoaderModelOnly",
                  "inputs": {"lora_name": "common.safetensors", "model": ["3", 0]}},
            "3": {"class_type": "UNETLoader", "inputs": {"unet_name": "common.safetensors"}},
        }}
        expected = copy.deepcopy(doc)
        expected["prompt"]["1"]["inputs"]["vae_name"] = "audio/new.safetensors"
        expected["prompt"]["2"]["inputs"]["lora_name"] = "fast/new.safetensors"
        self.assert_only_edits(doc, expected)


if __name__ == "__main__":
    unittest.main()
