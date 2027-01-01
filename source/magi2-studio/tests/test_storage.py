import asyncio
import hashlib
import json
import time
from types import SimpleNamespace

import httpx
import pytest
import requests

from backend.runtime import Worker, history_error, video_file
from backend.store import Jobs
from tools import models


def test_recovery(tmp_path):
    db = Jobs(tmp_path / "t.db")
    one = db.create("a", "generation", {"prompt": "bird", "preset": "refine"}, {"2": "data"}, "same")
    db.create("b", "generation", {}, {})
    db.create("c", "generation", {}, {})
    assert db.next(False)["id"] == "a" and db.count() == 3 and db.one(token="same")["id"] == "a"
    db.update("a", status="running", started=time.time())
    db2 = Jobs(tmp_path / "t.db")
    assert db2.next(True)["prompt_id"] == one["prompt_id"] and db2.next(False)["id"] == "b"
    assert not db2.archive("b")
    db2.update("a", status="done", media={"filename": "foo.mp4"})
    db.update("a", status="running")
    assert db2.one("a")["status"] == "done" and db2.one("a")["media"]["filename"] == "foo.mp4"
    assert db2.archive("a") and not db2.one("a") and not db2.one(token="same")
    assert db.count(False) == 2 and db.count() == 2


def test_events(tmp_path):
    async def check():
        db = Jobs(tmp_path / "jobs.sqlite")
        j = db.create("seed", "generation", {"preset": "refine"}, {})
        w = Worker(db, "http://127.0.0.1", tmp_path)
        pid = j["prompt_id"]
        w.apply("progress", {"prompt_id": "unrelated", "value": 1, "max": 2})
        assert db.one("seed")["progress"] == 0
        w.apply("execution_start", {"prompt_id": pid})
        w.apply("progress", {"prompt_id": pid, "node": "9", "value": 8, "max": 8})
        assert db.one("seed")["progress"] == 76
        w.apply("progress", {"prompt_id": pid, "node": "20", "value": 3, "max": 5})
        assert 76 < db.one("seed")["progress"] < 100
        w.apply("execution_success", {"prompt_id": pid})
        assert db.one("seed")["status"] == "finalizing"
        w.apply("execution_error", {"prompt_id": pid, "exception_message": "oom"})
        assert db.one("seed")["error"] == "oom"
        w.apply("executing", {"prompt_id": pid, "node": None})
        assert db.one("seed")["status"] == "error"
        await w.client.aclose()

    asyncio.run(check())


@pytest.mark.parametrize("edition", ["pro", "int8"])
def test_targeted_cancel(tmp_path, edition):
    async def check():
        db = Jobs(tmp_path / "jobs.sqlite")
        w = Worker(db, "http://localhost", tmp_path, edition)
        first = db.create("a", "generation", {}, {})
        second = db.create("b", "generation", {}, {})
        db.update("a", status="running")
        await w.client.aclose()
        calls = []

        def serve(req):
            calls.append(req.url.path)
            return httpx.Response(200, json={"cancelled": True})

        w.client = httpx.AsyncClient(base_url=w.api_url, transport=httpx.MockTransport(serve))
        await w.cancel(second)
        assert db.one("b")["status"] == "canceled" and not calls
        await w.cancel(db.one("a"))
        assert calls == ["/api/jobs/" + first["prompt_id"] + "/cancel"]
        assert db.one("a")["status"] == "canceling"
        await w.client.aclose()

    asyncio.run(check())


def test_history_status():
    assert history_error(
        {"status": {"messages": [["execution_error", {"exception_message": "OOM"}]]}}
    ) == ("error", "OOM")
    assert history_error({"status": {"messages": [["execution_interrupted", {}]]}})[0] == "canceled"
    assert history_error({"status": {"messages": [["execution_start", {}]]}}) is None


def test_path_check(tmp_path):
    d = tmp_path / "Studio"
    d.mkdir()
    f = d / "abc_00001_.mp4"
    f.write_bytes(b"abc")
    entry = {"filename": f.name, "subfolder": "Studio"}
    h = {"outputs": {"14": {"images": [entry]}}}
    assert video_file(h, "abc", tmp_path) == f
    assert video_file(h, "def", tmp_path) is None
    entry["subfolder"] = "../Studio"
    assert video_file(h, "abc", tmp_path) is None
    entry["subfolder"] = "Studio"
    entry["filename"] = "abc_fake.mp4"
    external = tmp_path / "private"
    external.write_bytes(b"private")
    (d / entry["filename"]).symlink_to(external)
    assert video_file(h, "abc", tmp_path) is None


def args(**kw):
    return SimpleNamespace(
        **({"source": "cn", "workers": 2, "retries": 2, "verify": False, "reuse": []} | kw)
    )


def dummy(data):
    return {
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "path": "test",
        "repo": "example/repo",
        "revision": "a" * 40,
        "file": "test",
        "refiner": False,
    }


def test_resume_download(tmp_path, monkeypatch):
    data = b"0123456789ab"
    rec = dummy(data)
    monkeypatch.setattr(models, "PART", 4)
    (tmp_path / "test.part").write_bytes(b"0123")
    (tmp_path / "test.parts").write_text(json.dumps({"sha": rec["sha256"], "unit": 4, "starts": [0]}))
    requests_made = []

    def get(self, url, **kw):
        start, end = map(int, kw["headers"]["Range"].split("=")[1].split("-"))
        requests_made.append(start)
        r = requests.Response()
        r.status_code = 206
        r.headers["Content-Range"] = f"bytes {start}-{end}/{len(data)}"
        r._content = data[start : end + 1]
        r._content_consumed = True
        return r

    monkeypatch.setattr(requests.Session, "get", get)
    models.Fetch(tmp_path, [rec], args()).run()
    assert sorted(requests_made) == [4, 8]
    assert (tmp_path / "test").read_bytes() == data and models.match(tmp_path / "test", rec)
    assert not (tmp_path / "test.part").exists()
    (tmp_path / "test").write_bytes(b"0123456789ac")
    with pytest.raises(ValueError):
        models.Fetch(tmp_path, [rec], args(verify=True)).run()


def test_readonly_reuse(tmp_path):
    ext = tmp_path / "ext"
    ext.mkdir()
    rec = dummy(b"abc")
    (ext / "test").write_bytes(b"abc")
    models.Fetch(tmp_path, [rec], args(reuse=[ext], verify=True)).run()
    assert (tmp_path / "test").is_symlink() and models.match(tmp_path / "test", rec)
    assert (ext / "test").read_bytes() == b"abc" and not (ext / "test.ok").exists()


def test_sparse_partial_preflight(tmp_path):
    f = tmp_path / "w.bin.part"
    size = 256 * models.MiB
    with f.open("wb") as fp:
        fp.truncate(size)
        fp.write(b"x" * 4096)
    record = {"bytes": size, "path": "w.bin", "refiner": False, "sha256": "0" * 64}
    inv = models.inventory(tmp_path, files=[record])
    assert inv["additional_bytes"] == size - f.stat().st_blocks * 512
    assert inv["required_free_bytes"] == inv["additional_bytes"] + models.SPARE
    destination = tmp_path / "w.bin"
    f.rename(destination)
    info = models.inventory(tmp_path, files=[record])
    assert info["unverified"] == ["w.bin"]
    assert info["required_free_bytes"] == 0
