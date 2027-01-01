"""Model sharing is size-filtered, full-content validated and network-free."""

import hashlib
import json
from types import SimpleNamespace

from tools import models as m


def scenario(tmp_path, monkeypatch):
    data = b"synthetic weights for cache tests"
    rec = {
        "file": "split/sub/f.safetensors",
        "path": "vae/f.safetensors",
        "refiner": False,
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }
    root = tmp_path / "weights"
    cache = tmp_path / "cache"
    share = tmp_path / "public"
    for p in (root, cache, share):
        p.mkdir()
    monkeypatch.setattr(m, "PUBLIC_MOUNT", share)
    monkeypatch.setattr(m, "PUBLIC_HINTS", {rec["sha256"]: "platform/pinned"})
    monkeypatch.setenv("STUDIO_MODEL_CACHE", str(cache))
    monkeypatch.setenv("COMFY_DIR", str(tmp_path / "private"))
    return data, rec, root, cache, share


def test_matched_but_wrong_hash_skipped(tmp_path, monkeypatch):
    data, f, root, cache, _ = scenario(tmp_path, monkeypatch)
    (cache / "f.safetensors").write_bytes(data[::-1])
    assert list(m.mounted_candidates(root, [f])) == [f["path"]]
    m.Fetch(root, [f], SimpleNamespace(link_cache=True)).run()
    assert not (root / f["path"]).exists()
    assert "链接 0 项" in json.loads((root / ".progress.json").read_text())["file"]


def test_public_path_and_success(tmp_path, monkeypatch):
    data, f, root, cache, public = scenario(tmp_path, monkeypatch)
    candidate = public / "platform/pinned"
    candidate.parent.mkdir()
    candidate.write_bytes(data)
    (cache / "f.safetensors").write_bytes(data[::-1])
    m.Fetch(root, [f], SimpleNamespace(link_cache=True)).run()
    p = root / f["path"]
    assert p.is_symlink() and p.samefile(candidate)
    assert m.match(p, f)
    assert not m.mounted_candidates(root, [f])
    candidate.write_bytes(b"changed")
    assert not m.match(p, f)


def test_preexisting_and_partial_files(tmp_path, monkeypatch):
    data, f, root, cache, _ = scenario(tmp_path, monkeypatch)
    (cache / "f.safetensors").write_bytes(data)
    target = root / f["path"]
    target.parent.mkdir()
    partial = target.with_suffix(".safetensors.part")
    partial.write_bytes(b"partial")
    assert not m.mounted_candidates(root, [f])
    partial.rename(target)
    m.Fetch(root, [f], SimpleNamespace(link_cache=True)).run()
    assert target.read_bytes() == b"partial" and not target.is_symlink()


def test_no_cache_escape(tmp_path, monkeypatch):
    data, f, root, cache, _ = scenario(tmp_path, monkeypatch)
    file = tmp_path / "not-mounted"
    file.write_bytes(data)
    (cache / "f.safetensors").symlink_to(file)
    assert not m.mounted_candidates(root, [f])
    m.Fetch(root, [f], SimpleNamespace(link_cache=True)).run()
    assert not (root / f["path"]).exists()
