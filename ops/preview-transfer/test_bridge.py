"""Exercise both directions over anonymous local OS pipes, no sockets or network."""
import concurrent.futures
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock

import bridge as b


class Gate:
    def __init__(self, pipe, cut=None, poison=None):
        self.pipe = pipe
        self.total = 0
        self.cut = cut
        self.poison = poison

    def write(self, data):
        if self.poison is not None and self.total <= self.poison < self.total + len(data):
            data = bytearray(data)
            data[self.poison - self.total] ^= 1
        if self.cut is not None and self.total + len(data) > self.cut:
            self.pipe.write(data[:self.cut - self.total])
            self.pipe.flush()
            raise OSError("simulated disconnect")
        self.total += len(data)
        return self.pipe.write(data)

    def flush(self):
        self.pipe.flush()


class Bridge(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.addCleanup(t.cleanup)
        root = Path(t.name)
        self.source, self.old, self.target = root/"source", root/"old", root/"new"
        self.u = 128
        self.data = [bytes((j * 11 + i * 73) % 251 + 1 for j in range(n)) for i, n in
                     enumerate([1070*self.u+47, 6*self.u+32, 2*self.u, self.u+17])]
        files = [(r[0], len(d), sha256(d).hexdigest()) for r,d in zip(b.FILES, self.data)]
        for cfg in (patch.multiple(b, UNIT=self.u, FILES=files, SPARE=0), patch.object(b, "note")):
            cfg.start()
            self.addCleanup(cfg.stop)
        for (name, _, _), d in zip(files, self.data):
            p = self.source/name
            p.parent.mkdir(exist_ok=True, parents=True)
            p.write_bytes(d)
        self.base = self.old/files[0][0]
        self.base.parent.mkdir(exist_ok=True, parents=True)
        self.part = Path(str(self.base)+".part")
        self.side = Path(str(self.base)+".parts")
        self.done = list(range(0, 646*self.u, self.u))
        self.fill()
        self.payload = sum(map(len,self.data)) - 646*self.u
        self.header = len(b.signature()) + 32 + len(b.coordinates()) * 32
        self.extra = self.source/"unrelated.txt"
        self.extra.write_bytes(b"Never copy this item")

    def fill(self):
        self.side.write_text(json.dumps(dict(sha=b.FILES[0][2], unit=self.u,starts=self.done)))
        with self.part.open('wb') as f:
            f.truncate(len(self.data[0]))
            for pos in self.done:
                f.seek(pos)
                f.write(self.data[0][pos:pos+self.u])

    def run_pair(self, cut=None, poison=None, minimum=646, aux=None):
        to_s, from_r = os.pipe()
        to_r, from_s = os.pipe()
        self.sent = Gate(os.fdopen(from_s,"wb"),cut,poison)
        def source():
            try:
                with os.fdopen(to_s,"rb") as inp, self.sent.pipe:
                    return b.send(self.source, inp, self.sent)
            except Exception as e:
                return e
        def target():
            with os.fdopen(to_r,"rb") as inp, os.fdopen(from_r,"wb") as out:
                try:
                    return b.receive(self.old,self.target,minimum,inp,out,aux)
                except Exception as e:
                    return e
        with concurrent.futures.ThreadPoolExecutor(2) as ex:
            a,c = ex.submit(source),ex.submit(target)
            return a.result(timeout=40),c.result(timeout=40)

    def validate(self):
        for d, (name, _, _) in zip(self.data, b.FILES):
            self.assertEqual((self.target/name).read_bytes(), d)
            self.assertEqual((self.source/name).read_bytes(), d)
        self.assertFalse((self.target/"unrelated.txt").exists())
        self.assertEqual(list(self.target.rglob("*.ok")), [])
        self.assertEqual(list(self.target.rglob("*.partial")), [])

    def test_exact_646(self):
        paths = (self.part,self.side)
        orig = [(p.read_bytes(),p.stat().st_mtime_ns) for p in paths]
        self.assertEqual(self.run_pair(), (self.payload,self.payload))
        self.assertEqual(self.sent.total,self.header+self.payload+len(b.MAGIC))
        self.validate()
        self.assertEqual(orig,[(p.read_bytes(),p.stat().st_mtime_ns) for p in paths])
        self.assertEqual(self.run_pair(),(0,0))
        self.validate()

    def test_tail_and_gaps(self):
        self.done = [i*self.u for i in range(0,1000,2)] + list(range(925*self.u,1071*self.u,self.u))
        self.done = sorted(set(self.done))
        self.done += [i*self.u for i in range(1,2*(646-len(self.done)),2)]
        self.assertEqual(len(self.done),646)
        self.fill()
        n = self.payload + self.u - 47
        self.assertEqual(self.run_pair(),(n,n))
        self.validate()

    def test_interrupted_only_requests_remaining(self):
        s,t = self.run_pair(cut=self.header+7*self.u+15)
        self.assertIsInstance(s, OSError)
        self.assertIsInstance(t, ValueError)
        self.assertFalse((self.target/b.FILES[0][0]).exists())
        self.assertTrue((self.target/".preview-bridge-v1/0.partial").exists())
        n=self.payload-7*self.u
        self.assertEqual(self.run_pair(),(n,n))
        self.validate()

    def test_recheck_on_restart_and_corrupt_packet(self):
        _,t = self.run_pair(poison=self.header+4*self.u+1)
        self.assertIn("雜湊",str(t))
        stage=self.target/".preview-bridge-v1/0.partial"
        with stage.open("r+b") as f:
            f.seek(646*self.u)
            f.write(b"\0")
        n=self.payload-3*self.u
        self.assertEqual(self.run_pair(),(n,n))
        self.validate()

    def test_forged_origin_ok(self):
        src=self.source/b.FILES[0][0]
        src.write_bytes(bytes(len(self.data[0])))
        Path(str(src)+".ok").write_text(json.dumps([b.FILES[0][2],src.stat().st_mtime_ns]))
        s,t = self.run_pair()
        self.assertIn("SHA-256",str(s))
        self.assertEqual(self.sent.total,0)
        self.assertIsInstance(t,ValueError)

    def test_forged_record_one_bad_chunk(self):
        with self.part.open("r+b") as f:
            f.write(b"\0")
        _,t=self.run_pair()
        self.assertIn("最低門檻",str(t))
        self.assertEqual(self.sent.total, self.header)
        n=self.payload+self.u
        self.assertEqual(self.run_pair(minimum=645),(n,n))
        self.validate()

    def test_existing_bad_destination(self):
        final = self.target/b.FILES[0][0]
        final.parent.mkdir(parents=True)
        final.write_bytes(bytes(len(self.data[0])))
        _,t = self.run_pair()
        self.assertIn("SHA-256",str(t))
        self.assertEqual(self.sent.total,0)
        self.assertEqual(final.read_bytes(),bytes(len(self.data[0])))

    def test_disk_shortage(self):
        with patch.object(b,"SPARE",10**18):
            _,t=self.run_pair()
        self.assertIn("容量不足",str(t))
        self.assertEqual(self.sent.total,0)

    def test_invalid_starts(self):
        self.done.append(False)
        self.fill()
        _,t=self.run_pair()
        self.assertIn("非法",str(t))
        self.assertEqual(self.sent.total,0)

    def test_refuse_overlapping_roots(self):
        self.target=self.old
        _,t=self.run_pair()
        self.assertIn("重疊",str(t))

    def test_refuse_destination_link(self):
        self.target.mkdir()
        (self.target/"vae").symlink_to(self.source/"vae")
        _,t=self.run_pair()
        self.assertIn("軟連結",str(t))

    def test_existing_preverified_stage_without_workspace_marker(self):
        original=self.target/".preview-bridge-v1/0.partial"
        original.parent.mkdir(parents=True)
        original.write_bytes(b"private")
        _,t=self.run_pair()
        self.assertIsInstance(t,FileNotFoundError)
        self.assertEqual(original.read_bytes(), b"private")

    def test_corrupt_catalog(self):
        _,t=self.run_pair(poison=self.header-1)
        self.assertIn("控制資料損壞",str(t))

    def test_aux_two_vae_only(self):
        aux = self.target.parent / "aux"
        original = self.part.read_bytes()
        self.assertEqual(self.run_pair(aux=aux), (self.payload,self.payload))
        self.assertEqual(original, self.part.read_bytes())
        for (name, _, _), data in zip(b.FILES, self.data):
            yes, no = (aux,self.target) if name.startswith("vae/") else (self.target,aux)
            self.assertEqual((yes/name).read_bytes(), data)
            self.assertFalse((no/name).exists())
            self.assertFalse((yes/name).is_symlink())
        self.assertEqual(self.run_pair(aux=aux), (0,0))

    def test_aux_resume(self):
        aux = self.target.parent / "aux"
        before_audio = sum(map(len,self.data[:2])) - 646 * self.u
        _, error = self.run_pair(cut=self.header + before_audio + self.u + 11, aux=aux)
        self.assertIsInstance(error, ValueError)
        self.assertTrue((aux/".preview-bridge-v1/2.partial").exists())
        left = self.payload - before_audio - self.u
        self.assertEqual(self.run_pair(aux=aux), (left,left))

    def test_aux_refuses_overlapping_paths(self):
        for wrong in [self.old, self.old/"sub", self.target/"sub", self.target, self.target.parent]:
            _, error = self.run_pair(aux=wrong)
            self.assertIn("重疊",str(error))
            self.assertEqual(self.sent.total,0)

    def test_aux_link_blocked(self):
        aux = self.target.parent / "aux"
        aux.symlink_to(self.source,target_is_directory=True)
        _, error = self.run_pair(aux=aux)
        self.assertIn("軟連結",str(error))
        self.assertEqual(self.sent.total,0)

    def test_aux_guard_min_good(self):
        aux = self.target.parent / "aux"
        _, error = self.run_pair(aux=aux,minimum=647)
        self.assertIn("最低門檻",str(error))
        self.assertEqual(self.sent.total,self.header)

    def test_aux_counts_one_volume_once(self):
        aux=self.target.parent/"aux"
        budget=sum(map(len,self.data))
        with patch.object(b,"SPARE",100), patch.object(b.shutil,"disk_usage") as usage:
            usage.return_value.free=budget+99
            _, error = self.run_pair(aux=aux)
            self.assertIn("容量不足", str(error))
            self.assertEqual(self.sent.total,0)
            # Exactly one reserve, not two, on the same device.
            usage.return_value.free=budget+100
            self.assertEqual(self.run_pair(aux=aux),(self.payload,self.payload))

    def test_two_volumes_keep_individual_reserves(self):
        first,second=Mock(name="data_volume"),Mock(name="system_volume")
        first.stat.return_value.st_dev=1
        second.stat.return_value.st_dev=2
        budgets={first:88075189448, second:6263289976}
        reserve=3<<30
        with patch.object(b,"SPARE",reserve), patch.object(b.shutil,"disk_usage") as usage:
            free={path:n+reserve for path,n in budgets.items()}
            usage.side_effect=lambda p:Mock(free=free[p])
            b.reserve_disks(budgets)
            for each in [first,second]:
                free[each]-=1
                with self.assertRaisesRegex(ValueError,"容量不足"):
                    b.reserve_disks(budgets)
                free[each]+=1

if __name__ == "__main__":
    unittest.main()
