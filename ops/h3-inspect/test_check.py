# SPDX-License-Identifier: MIT
from pathlib import Path
import hashlib
import tempfile
import unittest
import check


class LocalPreflight(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.rel = "vae/audio.safetensors"
        self.file = self.root / self.rel
        self.file.parent.mkdir()
        self.records = {self.rel: (4, hashlib.sha256(b"pass").hexdigest())}

    def result(self, verify=True):
        return check.inspect(self.root, self.records, verify)

    def test_manifest_totals(self):
        for kind, expected in (("i2v",42720628151), ("r2v",42720628151), ("both",65647200767)):
            report = check.inspect(self.root, check.manifest(kind), False)
            self.assertEqual(report["total_bytes"], expected)
            self.assertEqual(report["missing_at_expected_path_bytes"], expected)
            self.assertFalse(report["all_hashes_verified"])

    def test_no_writes(self):
        self.assertEqual(self.result()["items"][0]["status"], "missing")
        self.assertEqual(list(self.file.parent.iterdir()), [])

    def test_wrong_size(self):
        self.file.write_bytes(b"oops!")
        self.assertEqual(self.result()["items"][0]["status"], "wrong_size")

    def test_size_alone(self):
        self.file.write_bytes(b"fail")
        self.assertTrue(self.result(False)["exact_locations_match"])
        self.assertFalse(self.result(False)["all_hashes_verified"])
        self.assertEqual(self.result()["items"][0]["status"], "wrong_hash")

    def test_verified(self):
        self.file.write_bytes(b"pass")
        self.assertTrue(self.result()["all_hashes_verified"])
        self.assertEqual(list(self.file.parent.iterdir()), [self.file])

    def test_no_automatic_substitution(self):
        nested = self.file.parent / "MiniMax" / self.file.name
        nested.parent.mkdir()
        nested.write_bytes(b"pass")
        self.assertFalse(self.result()["exact_locations_match"])
        self.assertEqual(self.result()["items"][0]["candidates"], ["vae/MiniMax/audio.safetensors"])

    def test_reusable_link(self):
        original = self.root / "source"
        original.write_bytes(b"pass")
        self.file.symlink_to(original)
        self.assertTrue(self.result()["all_hashes_verified"])
        self.assertTrue(self.file.is_symlink())
