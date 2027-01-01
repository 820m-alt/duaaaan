import tempfile
import unittest
import json
from pathlib import Path
from hashlib import sha256
from unittest.mock import patch
import verify_ranges as v

class Audit(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.full = self.root / "x"
        self.part = self.root / "x.part"
        self.meta = self.root / "x.parts"
        self.table = self.root / "example.json"
        self.data = b"abcdEFGHijklMNOPxy"
        self.full.write_bytes(self.data)
        p = patch.multiple(v, SIZE=len(self.data), UNIT=4, DIGEST=sha256(self.data).hexdigest())
        p.start()
        self.addCleanup(p.stop)
        self.table.write_text(json.dumps(v.reference(self.full)))
        self.hash = sha256(self.table.read_bytes()).hexdigest()
        self.part.write_bytes(b"abcdXXXXijklYYYYxy")
        self.meta.write_text(json.dumps(dict(unit=4, sha=v.DIGEST, starts=[0,4,8])))

    def test_bad_and_unmarked(self):
        original = self.meta.read_bytes()
        result = v.compare(self.part, self.table, self.hash)
        self.assertEqual(result["bad_recorded_offsets"], [4])
        self.assertEqual(result["recovered_offsets"], [16])
        self.assertEqual(result["candidate_parts"]["starts"], [0,8,16])
        self.assertEqual(result["remaining_bytes"],8)
        self.assertEqual(self.meta.read_bytes(), original)

    def test_missing_sidecar(self):
        self.meta.unlink()
        result = v.compare(self.part, self.table, self.hash)
        self.assertEqual(result["missing_offsets"],[4,12])
        self.assertFalse(self.meta.exists())

    def test_complete(self):
        self.part.write_bytes(self.data)
        self.assertTrue(v.compare(self.part,self.table,self.hash)["full_sha256_passed"])

    def test_reject_changed_catalog(self):
        self.table.write_text("{}")
        with self.assertRaises(ValueError):v.compare(self.part,self.table,self.hash)

    def test_reject_bad_source(self):
        with self.assertRaises(ValueError):v.reference(self.part)

if __name__ == "__main__":
    unittest.main()
