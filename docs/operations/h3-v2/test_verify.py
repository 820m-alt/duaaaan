# SPDX-License-Identifier: MIT
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import verify


BUNDLE=Path(__file__).resolve().parents[3]/'ops/h3-inspect'
HERE=Path(__file__).resolve().parent


class TestVerification(unittest.TestCase):
    def test_pack_pin(self):
        self.assertEqual(len(verify.verify_bundle(BUNDLE)),69)
        self.assertEqual(verify.digest(HERE/'00-H3-GPU.ipynb'), verify.NOTEBOOK)
        nb=json.loads((HERE/'00-H3-GPU.ipynb').read_bytes())
        for cell in nb['cells']:
            if cell['cell_type']=='code':
                self.assertFalse(cell.get('outputs'))
                self.assertIsNone(cell.get('execution_count'))
                compile(''.join(cell['source']),'quickstart','exec')

    def test_modified_and_redirected_files(self):
        with tempfile.TemporaryDirectory() as work:
            d=Path(work)/'bundle'
            shutil.copytree(BUNDLE,d)
            asset=d/'ui/quick.js'
            asset.write_text('changed')
            with self.assertRaises(ValueError):
                verify.verify_bundle(d)
            asset.unlink()
            asset.symlink_to(BUNDLE/'ui/quick.js')
            with self.assertRaises(ValueError):
                verify.verify_bundle(d)
            (d/'CHECKSUMS.txt').write_text('modified')
            with self.assertRaises(ValueError):
                verify.verify_bundle(d)

    def test_status_call_only(self):
        checked=verify.verify_bundle(BUNDLE)
        result=dict(connected=True,quick24=True,missing_nodes=[],
                    models=dict(total_bytes=42720628151,items=[{"status":"size_only"}]*6))
        info=dict(devices=[{"type":"cuda"}],
                  system={"argv":["--use-pytorch-cross-attention","--cache-none"]})
        def local(port,route,body=None):
            self.assertEqual(port,18762)
            if route=='/duaaaan-h3/action':
                self.assertEqual(json.loads(body),dict(action="status",template="i2v",
                                                       backbone="int8",encoder="nvfp4"))
                return json.dumps(result).encode()
            self.assertIsNone(body)
            if route=='/api/system_stats':
                return json.dumps(info).encode()
            name=route.removeprefix('/duaaaan-h3/')
            self.assertIn(name,verify.ASSETS)
            return (BUNDLE/verify.ASSETS[name]).read_bytes()
        with patch.object(verify,'local_bytes',side_effect=local):
            verify.verify_service(18762,checked)
            result["quick24"]=False
            with self.assertRaises(ValueError):
                verify.verify_service(18762,checked)
            result["quick24"]=True
            result["models"]["items"]=[{"status":"missing"}]*6
            with self.assertRaises(ValueError):
                verify.verify_service(18762,checked)
            result["models"]["items"]=[{"status":"size_only"}]*6
            info["devices"]=[{"type":"cpu"}]
            with self.assertRaises(ValueError):
                verify.verify_service(18762,checked)
            with self.assertRaises(ValueError):
                verify.verify_service(0,checked)


if __name__=="__main__":
    unittest.main()
