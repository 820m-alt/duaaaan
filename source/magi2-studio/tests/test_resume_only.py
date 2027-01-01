"""Small, offline resume regressions. No network and no model data required."""

import hashlib
import json
import os
from types import SimpleNamespace

import pytest

from tools import models


@pytest.fixture()
def case(tmp_path, monkeypatch):
    data = bytes(i % 251 + 1 for i in range(1070 * 32 + 11))
    rec = dict(path="model", bytes=len(data), sha256=hashlib.sha256(data).hexdigest(), refiner=False)
    part, meta = tmp_path / "model.part", tmp_path / "model.parts"
    part.write_bytes(data[:646 * 32] + bytes(len(data) - 646 * 32))
    meta.write_text(json.dumps(dict(unit=32, sha=rec["sha256"], starts=list(range(0, 646 * 32, 32)))))
    monkeypatch.setattr(models, "PART", 32)
    gets = []

    def read(self, row, fd, start, end):
        gets.append(start)
        os.pwrite(fd, data[start:end+1], start)

    monkeypatch.setattr(models.Fetch, "read", read)

    def run(minimum=646):
        args = SimpleNamespace(verify=False, reuse=[], workers=2, resume_min_blocks=minimum)
        models.Fetch(tmp_path, [rec], args).run()

    return run, gets, part, meta, rec


def test_skip_646_and_revalidate_final(case):
    run, gets, part, meta, rec = case
    run()
    assert sorted(gets) == list(range(646 * 32, rec["bytes"], 32))
    assert not part.exists() and not meta.exists()
    final = part.with_suffix("")
    assert models.match(final, rec)
    gets.clear()
    run()
    assert not gets
    info = final.stat()
    final.write_bytes(b"?" * rec["bytes"])
    os.utime(final, ns=(info.st_atime_ns, info.st_mtime_ns))
    assert models.match(final, rec)
    with pytest.raises(ValueError):
        run()
    assert not gets and not models.match(final, rec)


@pytest.mark.parametrize("mistake", ["missing", "wrong_sha", "unit", "duplicate", "odd", "negative",
                                      "too_few", "bool", "size", "hardlink", "symlink"])
def test_invalid_checkpoint_never_restarts(case, mistake):
    run, gets, part, meta, rec = case
    data = json.loads(meta.read_text())
    starts = data["starts"]
    if mistake == "wrong_sha":
        data["sha"] = "f" * 64
    if mistake == "unit":
        data["unit"] = 31
    if mistake == "duplicate":
        starts.append(starts[0])
    if mistake == "odd":
        starts[1] += 1
    if mistake == "negative":
        starts[1] = -32
    if mistake == "too_few":
        starts.pop()
    if mistake == "bool":
        starts[0] = False
    if mistake == "hardlink":
        os.link(part, part.parent / "alias")
    if mistake == "size":
        part.write_bytes(part.read_bytes()[:-1])
    if mistake == "symlink":
        part.rename(part.parent / "alias")
        part.symlink_to("alias")
    meta.write_text(json.dumps(data))
    if mistake == "missing":
        meta.unlink()
    original = part.read_bytes()
    with pytest.raises(ValueError):
        run()
    assert not gets and part.read_bytes() == original
    assert not part.with_suffix("").exists()
    if meta.exists():
        assert json.loads(meta.read_text()) == data


@pytest.mark.parametrize("minimum", [0, 646])
def test_failed_digest_preserves_progress(case, minimum):
    run, gets, part, meta, rec = case
    with part.open("r+b") as output:
        output.write(b"?")
    with pytest.raises(ValueError, match="SHA-256"):
        run(minimum)
    assert len(gets) == 425
    assert len(json.loads(meta.read_text())["starts"]) == 1071
    gets.clear()
    with pytest.raises(ValueError, match="SHA-256"):
        run(minimum)
    assert not gets and meta.exists() and part.exists()
    assert not part.with_suffix(".ok").exists()


def test_atomic_ignores_fixed_tmp_link(tmp_path):
    original = tmp_path / "keep"
    original.write_text("untouched")
    (tmp_path / "x.ok.new").symlink_to(original)
    models.atomic(tmp_path / "x.ok", ["new"])
    assert original.read_text() == "untouched"
    assert json.loads((tmp_path / "x.ok").read_text()) == ["new"]
