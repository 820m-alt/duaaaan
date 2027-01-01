"""Isolated HTTP contract tests. No accelerators or external network calls."""

import importlib
import io
import json
import sys
import uuid

import pytest
from fastapi.testclient import TestClient
from PIL import Image


@pytest.fixture()
def api(tmp_path, monkeypatch):
    for k in ("MAGI_LOCAL", "WEIGHTS_DIR"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("STUDIO_PORTAL", "1")
    monkeypatch.setenv("MAGI_HOME", str(tmp_path))
    monkeypatch.setenv("MAGI_READONLY", "1")
    sys.modules.pop("backend.app", None)
    mod = importlib.import_module("backend.app")
    with TestClient(mod.app) as client:
        yield client, mod


def auth(client, mod):
    res = client.post("/api/session", json={"key": mod.TOKEN})
    assert res.status_code == 200 and "httponly" in res.headers["set-cookie"].lower()


def test_access(api):
    c, m = api
    assert c.get("/healthz").json()["ok"]
    assert c.get("/api/status").status_code == 401
    assert c.post("/api/session", json={"key": "bad"}).status_code == 401
    auth(c, m)
    assert c.get("/api/status").json()["ready"] is False
    assert c.post("/api/models", json={}).status_code == 403
    assert c.post("/api/probe").status_code == 503
    assert c.post("/api/tasks", json={"request": {"prompt": "Test"}}).status_code == 503
    assert c.get("/api/tasks", headers={"origin": "https://invalid.example"}).status_code == 403
    assert c.delete("/api/session").status_code == 200
    assert c.get("/api/status").status_code == 401
    assert c.get("/api/status", headers={"Authorization": "Bearer " + m.TOKEN}).status_code == 200


def test_png_and_export(api):
    c, m = api
    auth(c, m)
    assert (
        c.post("/api/upload/image", files={"image": ("xx.png", b"invalid", "image/png")}).status_code
        == 422
    )
    f = io.BytesIO()
    Image.new("RGB", (51, 65), (24, 58, 99)).save(f, format="PNG")
    res = c.post("/api/upload/image", files={"image": ("../../anything.png", f.getvalue(), "image/png")})
    assert res.status_code == 200
    name = res.json()["name"]
    assert name.endswith(".png") and "/" not in name and "anything" not in name
    assert c.get("/api/inputs/" + name).headers["content-type"] == "image/png"
    assert c.get("/api/inputs/bad.png").status_code == 404
    body = {
        "request": {
            "prompt": "水面",
            "image": name,
            "aspect": "tall",
            "preset": "refine",
            "seed": 0,
            "steps": 10,
        }
    }
    recipe = c.post("/api/recipe", json=body).json()
    g = c.post("/api/workflow", json=recipe).json()["prompt"]
    assert g["21"]["inputs"]["image"] == name
    assert g["16"]["inputs"]["width"] == 1088 and g["2"]["inputs"]["width"] == 512
    assert m.TOKEN not in json.dumps(g)
    assert (
        c.post(
            "/api/recipe", json={"request": {"prompt": "x", "image": uuid.uuid4().hex + ".png"}}
        ).status_code
        == 422
    )
    assert c.post("/api/tasks", json={"request": {"prompt": "x"}, "copies": 5}).status_code == 422


def test_websocket_bootstrap(api):
    c, m = api
    auth(c, m)
    with c.websocket_connect("/ws/progress") as ws:
        init = ws.receive_json()
        assert init == {"active": 0, "total": 0, "tasks": []}
        j = m.jobs.create(uuid.uuid4().hex, "probe", {"name": "check"}, {})
        delta = ws.receive_json()
        assert delta["active"] == 1 and delta["tasks"][0]["id"] == j["id"]


def test_batches_synthetic_admission(api, monkeypatch):
    c, m = api
    auth(c, m)

    async def fake_engine(*_):
        return {"connected": True, "registered": True, "gpu_ok": True}

    monkeypatch.setattr(m, "engine_info", fake_engine)
    monkeypatch.setattr(m, "job_inventory", lambda *a: {"missing": []})
    body = {"request": {"prompt": "水面", "steps": 3, "seed": None}, "copies": 3}
    headers = {"Idempotency-Key": "test-batch"}
    r = c.post("/api/tasks", json=body, headers=headers)
    assert r.status_code == 202, r.text
    items = r.json()["tasks"]
    again = c.post("/api/tasks", json=body, headers=headers)
    assert again.json() == r.json()
    assert len(items) == 3 and m.jobs.count() == 3
    ids = [x["task_id"] for x in items]
    s = [c.get(f"/api/tasks/{i}").json()["params"]["seed"] for i in ids]
    assert s == list(range(s[0], s[0] + 3))
    changed = {"request": {"prompt": "另一请求"}}
    assert c.post("/api/tasks", json=changed, headers=headers).status_code == 409
    assert c.delete("/api/tasks/" + ids[0]).status_code == 409
    assert c.post("/api/tasks/" + ids[0] + "/cancel").json()["status"] == "canceled"
    assert c.delete("/api/tasks/" + ids[0]).json()["files_deleted"] is False
    assert c.get("/api/tasks/" + ids[0]).status_code == 404
    assert c.post("/api/tasks", json=body, headers=headers).status_code == 409
    assert (
        c.post(
            "/api/tasks", json={"request": {"prompt": "x", "seed": 9007199254740991}, "copies": 2}
        ).status_code
        == 409
    )
    for _ in range(3):
        assert c.post("/api/tasks", json=body).status_code == 202
    assert m.jobs.count() == 11
    assert c.post("/api/tasks", json=body).status_code == 429
    assert m.jobs.count() == 11


def test_video_range_and_archive(api):
    c, m = api
    auth(c, m)
    jid = uuid.uuid4().hex
    m.jobs.create(jid, "generation", {"prompt": "t"}, {"a": 1})
    out = m.OUTPUT / "Studio"
    out.mkdir()
    name = jid + "_00001_.mp4"
    (out / name).write_bytes(b"test-byte-range")
    m.jobs.update(jid, status="done", media={"filename": name})
    result = c.get("/api/tasks/" + jid + "/output", headers={"range": "bytes=2-4"})
    assert result.status_code == 206 and result.content == b"st-"
    assert c.get("/api/tasks/" + jid + "/workflow").json() == {"prompt": {"a": 1}}
    (out / name).unlink()
    assert c.get("/api/tasks/" + jid + "/output").status_code == 410


def test_native_auth_and_portal(api):
    c, m = api
    assert c.get("/comfy/api/system_stats").status_code == 401
    assert c.get("/comfy/", follow_redirects=False).status_code == 303
    auth(c, m)
    assert (
        c.get("/comfy/api/system_stats", headers={"origin": "https://example.invalid"}).status_code == 401
    )
    assert c.get("/comfy/api/system_stats").status_code == 503
    assert c.post("/comfy/api/prompt", json={}).status_code == 503


def test_native_ws_access(api):
    from starlette.websockets import WebSocketDisconnect

    c, m = api
    with pytest.raises(WebSocketDisconnect) as err, c.websocket_connect("/comfy/ws"):
        pytest.fail("login required")
    assert err.value.code == 1008


def test_very_wide_and_short_image(api):
    c, m = api
    auth(c, m)
    img = io.BytesIO()
    Image.new("RGB", (2048, 128)).save(img, "PNG")
    upload = c.post(
        "/api/upload/image", files={"image": ("long.png", img.getvalue(), "image/png")}
    ).json()
    dto = {"request": {"prompt": "rain", "image": upload["name"]}}
    assert c.post("/api/workflow", json=dto).status_code == 422
    dto["request"]["preset"] = "standard"
    assert c.post("/api/workflow", json=dto).status_code == 200


def test_download_pause_visible(api):
    c, m = api
    auth(c, m)
    m.WEIGHTS.mkdir(exist_ok=True)
    (m.WEIGHTS / ".progress.json").write_text(
        json.dumps({"stage": "下载", "received": 125, "total": 400})
    )
    state = c.get("/api/status").json()["models"]
    assert (
        not state["downloading"]
        and state["progress"]["stage"] == "暂停"
        and state["progress"]["received"] == 125
    )


def test_disposable_workspace_session(api):
    client, mod = api
    auth(client, mod)
    first = client.cookies.get(mod.COOKIE)
    assert first and first != mod.TOKEN
    state = client.get("/api/status").json()
    assert uuid.UUID(state["workspace"]).hex == state["workspace"]
    auth(client, mod)
    latest = client.cookies.get(mod.COOKIE)
    assert latest and first != latest
    assert first not in mod.SESSIONS
    mod.SESSIONS[latest] = 0
    assert client.get("/api/status").status_code == 401
    auth(client, mod)
    third = client.cookies.get(mod.COOKIE)
    assert client.delete("/api/session").status_code == 200
    assert third not in mod.SESSIONS
    assert client.get("/api/status", headers={"Authorization": "Bearer " + mod.TOKEN}).status_code == 200


def test_no_download_on_small_disk(api, monkeypatch):
    c, m = api
    auth(c, m)
    monkeypatch.setattr(
        m,
        "model_info",
        lambda: {"writable": True, "free_bytes": 1, "downloading": False, "can_stop": False},
    )
    response = c.post("/api/models", json={"mode": "download", "source": "cn"})
    assert response.status_code == 409
    assert "磁盘" in response.json()["detail"]
    assert m.model_process is None


def test_editor_template(api):
    from urllib.parse import parse_qs, urlparse

    client, m = api
    auth(client, m)
    data = client.post("/api/editor", json={"request": {"prompt": "雨夜", "seed": 63}}).json()
    params = parse_qs(urlparse(data["url"]).query)
    assert params["source"] == ["MAGI2Studio"] and "雨夜" not in data["url"]
    assert data["seed"] == 63 and m.jobs.count() == 0
    route = "/comfy/api/workflow_templates/MAGI2Studio/" + params["template"][0] + ".json"
    r = client.get(route)
    assert r.status_code == 200 and r.json() == data["workflow"]
    assert "no-store" in r.headers["cache-control"]
    assert client.get(route, headers={"Origin": "https://example.invalid"}).status_code == 401
    assert client.delete("/api/session").status_code == 200
    assert client.get(route).status_code == 401


def test_director_preview_is_private_and_never_enqueues(api, monkeypatch):
    client, mod = api
    payload = {"prompt": "灯亮。纸船向前。纸船靠岸。环境声：细雨。", "seconds": 10}
    monkeypatch.setattr(mod, "DIRECTOR_ENDPOINT", "http://127.0.0.1:8000/v1")
    monkeypatch.setattr(mod, "DIRECTOR_MODEL", "local/Qwen3-8B")
    monkeypatch.setattr(mod.prompt_director, "_chat", lambda *_: pytest.fail("unexpected model call"))
    assert client.post("/api/director", json=payload).status_code == 401
    auth(client, mod)
    foreign = {"Origin": "https://invalid.example"}
    assert client.post("/api/director", json=payload, headers=foreign).status_code == 403
    status = client.get("/api/status")
    assert status.json()["director_rewrite"] and "local/Qwen3-8B" not in status.text
    result = client.post("/api/director", json=payload)
    assert result.status_code == 200
    draft = result.json()
    assert draft["source"] == "local"
    assert draft["original"] == payload["prompt"]
    assert draft["story"]["beats"] == ["灯亮。", "纸船向前。", "纸船靠岸。"]
    assert draft["story"]["ambience"] == "细雨。"
    dto = {"request": {"prompt": draft["prompt"], "story": draft["story"], "seed": 0}}
    assert client.post("/api/recipe", json=dto).status_code == 200
    graph = client.post("/api/workflow", json=dto).json()["prompt"]
    assert "纸船靠岸" in graph["2"]["inputs"]["text"]
    assert mod.jobs.count(False) == 0


def test_director_rejects_model_overrides_and_invalid_inputs(api, monkeypatch):
    client, mod = api
    monkeypatch.setattr(mod, "DIRECTOR_ENDPOINT", "https://example.invalid/v1")
    monkeypatch.setattr(mod, "DIRECTOR_MODEL", "qwen")
    monkeypatch.setattr(mod.prompt_director, "_chat", lambda *_: pytest.fail("unexpected model call"))
    auth(client, mod)
    assert not client.get("/api/status").json()["director_rewrite"]
    brief = {"prompt": "海浪轻轻拍打沙滩。"}
    assert client.post("/api/director", json={**brief, "action": "rewrite"}).status_code == 409
    for override in (
        {"endpoint": "http://127.0.0.1:8888"}, {"model": "x"}, {"image": "picture.png"},
        {"seconds": 10.5}, {"seconds": True}, {"language": "unknown"}, {"prompt": "\u200b"},
        {"prompt": "海" * 5001}, {"action": "submit"},
    ):
        assert client.post("/api/director", json={**brief, **override}).status_code == 422
    monkeypatch.setattr(mod, "EDITION", "pro")
    assert client.post("/api/director", json={**brief, "seconds": 2}).status_code == 422
    assert client.post("/api/director", json=brief).json()["source"] == "local"


def test_director_opt_in_rewrite_and_fallback(api, monkeypatch):
    client, mod = api
    auth(client, mod)
    monkeypatch.setattr(mod, "EDITION", "stream")
    monkeypatch.setattr(mod, "DIRECTOR_ENDPOINT", "http://127.0.0.1:8080/v1")
    monkeypatch.setattr(mod, "DIRECTOR_MODEL", "Qwen3-8B")
    brief = {"prompt": "小船进港。", "seconds": 2.5, "image": True, "action": "rewrite"}
    expected = {"prompt": "小船驶入港口。", "beats": ["驶入", "减速", "靠岸"], "ambience": ""}

    def chat(host, port, body, timeout):
        assert (host, port) == ("127.0.0.1", 8080)
        request = json.loads(body)
        assert request["model"] == "Qwen3-8B" and mod.TOKEN not in body.decode()
        contents = json.loads(request["messages"][-1]["content"])
        assert set(contents) == {"brief", "seconds", "ranges", "first_frame"}
        assert contents["first_frame"] and contents["seconds"] == 2.5
        return json.dumps(expected, ensure_ascii=False)

    monkeypatch.setattr(mod.prompt_director, "_chat", chat)
    draft = client.post("/api/director", json=brief).json()
    assert draft["source"] == "llm" and draft["prompt"] == expected["prompt"]
    assert draft["story"]["beats"] == expected["beats"]
    assert draft["original"] == brief["prompt"] and not draft["warning"]

    def offline(*args):
        raise TimeoutError("private error")

    monkeypatch.setattr(mod.prompt_director, "_chat", offline)
    draft = client.post("/api/director", json=brief).json()
    assert draft["source"] == "local" and draft["warning"] and draft["prompt"] == brief["prompt"]
    assert "private error" not in draft["warning"]
    assert mod.jobs.count(False) == 0


def movie_bytes(marker=b"media"):
    def box(kind, payload):
        return (len(payload) + 8).to_bytes(4, "big") + kind + payload

    return box(b"ftyp", b"isom") + box(b"mdat", marker) + box(b"moov", b"end")


def test_native_files_require_auth_and_do_not_record_secrets(api):
    client, mod = api
    root = mod.OUTPUT / "PreviewStudio"
    root.mkdir()
    filename = "private-prefix_00001_.mp4"
    movie = movie_bytes()
    (root / filename).write_bytes(movie)
    (root / "my-workflow.json").write_text('{"key":"not-for-browser"}')
    listing = "/api/native-files"
    assert client.get(listing).status_code == 401
    auth(client, mod)
    response = client.get(listing)
    assert response.headers["cache-control"] == "no-store"
    data = response.json()
    assert data["total"] == 1 and len(data["items"]) == 1
    file = data["items"][0]
    assert set(file) == {"id", "modified", "bytes", "group"}
    assert file["group"] == "PreviewStudio" and file["bytes"] == len(movie)
    url = listing + "/" + file["id"]
    for secret in (mod.TOKEN, filename, "private-prefix", "not-for-browser", str(mod.HOME)):
        assert secret not in response.text and secret not in url
    for endpoint in (listing, url):
        assert client.get(endpoint, headers={"origin": "https://other.invalid"}).status_code == 403
        assert client.get(endpoint, headers={"sec-fetch-site": "cross-site"}).status_code == 403
        assert client.delete(endpoint).status_code == 405
    result = client.get(url)
    assert result.status_code == 200 and result.content == movie
    assert result.headers["cache-control"] == "no-store"
    assert result.headers["content-type"] == "video/mp4"
    assert result.headers["content-disposition"].startswith('attachment; filename="magi2-')
    assert filename not in result.headers["content-disposition"]
    assert mod.jobs.count(False) == 0
    assert client.delete("/api/session").status_code == 200
    assert client.get(url).status_code == 401


def test_native_files_survive_restart_without_history(tmp_path, monkeypatch):
    monkeypatch.setenv("MAGI_HOME", str(tmp_path))
    monkeypatch.setenv("STUDIO_PORTAL", "1")
    monkeypatch.delenv("MAGI_LOCAL", raising=False)
    folder = tmp_path / "output" / "PreviewStudio"
    folder.mkdir(parents=True)
    path = folder / "check_00001_.mp4"
    movie = movie_bytes(b"color bars")
    path.write_bytes(movie)
    links = []
    for _ in range(2):
        sys.modules.pop("backend.app", None)
        mod = importlib.import_module("backend.app")
        with TestClient(mod.app) as client:
            auth(client, mod)
            item = client.get("/api/native-files").json()["items"][0]
            links.append("/api/native-files/" + item["id"])
            assert client.get(links[0]).content == movie
            assert client.get("/api/tasks").json() == []
    assert links[0] == links[1]


def test_native_files_skip_links_nested_paths_partial_and_replaced_files(api, tmp_path):
    client, mod = api
    auth(client, mod)
    listing = "/api/native-files"
    root = mod.OUTPUT / "PreviewStudio"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    source = outside / "secret_00001_.mp4"
    source.write_bytes(movie_bytes(b"not this"))
    (root / "INT8").symlink_to(outside, target_is_directory=True)
    (mod.OUTPUT / "PreviewFITQ").symlink_to(outside, target_is_directory=True)
    (root / "link_00001_.mp4").symlink_to(source)
    (root / "hard_00001_.mp4").hardlink_to(source)
    (root / "nested").mkdir()
    (root / "nested" / source.name).write_bytes(source.read_bytes())
    (root / "text_00001_.mp4").write_bytes(b"not a movie" * 20)
    (root / "partial_00001_.mp4").write_bytes(movie_bytes()[:-1])
    (root / "notes.mp4").write_bytes(movie_bytes())
    assert client.get(listing).json() == {"items": [], "total": 0}
    assert client.get(listing + "/link_00001_.mp4").status_code == 404
    path = root / "check_00001_.mp4"
    path.write_bytes(movie_bytes())
    uid = client.get(listing).json()["items"][0]["id"]
    url = listing + "/" + uid
    stream, _ = mod.native_files.find_file(mod.OUTPUT, mod.WORKSPACE, uid)
    with stream:
        path.unlink()
        path.symlink_to(source)
        assert stream.read() == movie_bytes()
    assert client.get(url).status_code == 404
    path.unlink()
    path.write_bytes(movie_bytes(b"replacement"))
    assert client.get(url).status_code == 404
    path.unlink()
    assert client.get(listing).json()["total"] == 0
    alternate = outside / "PreviewStudio"
    alternate.mkdir()
    (alternate / path.name).write_bytes(movie_bytes())
    mod.OUTPUT.rename(tmp_path / "original")
    mod.OUTPUT.symlink_to(outside, target_is_directory=True)
    assert client.get(listing).json()["total"] == 0


def test_native_files_limit_scope_and_pagination(api, monkeypatch):
    client, mod = api
    auth(client, mod)
    for n, folder in enumerate(("ND24", "PreviewStudio/INT8", "PreviewFITQ", "Studio", "input")):
        root = mod.OUTPUT / folder
        root.mkdir(parents=True)
        (root / "01-text-draft_00001_.mp4").write_bytes(movie_bytes(str(n).encode()))
    listing = "/api/native-files"
    data = client.get(listing + "?limit=2").json()
    assert len(data["items"]) == 2 and data["total"] == 3
    more = client.get(listing + "?limit=2&offset=2").json()
    assert len(more["items"]) == 1 and more["total"] == 3
    files = data["items"] + more["items"]
    assert len({file["id"] for file in files}) == 3
    assert client.get(listing + "?limit=200").status_code == 422
    assert client.get(listing + "?offset=-1").status_code == 422
    monkeypatch.setattr(mod, "WORKSPACE", uuid.uuid4().hex)
    assert all(client.get(listing + "/" + file["id"]).status_code == 404 for file in files)


@pytest.fixture()
def native_video(api):
    client, mod = api
    folder = mod.OUTPUT / "PreviewStudio"
    folder.mkdir()
    path = folder / "check_00001_.mp4"
    content = movie_bytes(bytes(range(256)) * 2200)
    path.write_bytes(content)
    auth(client, mod)
    item = client.get("/api/native-files").json()["items"][0]
    return client, mod, path, content, "/api/native-files/" + item["id"]


def test_native_movie_get_head_and_auth(native_video):
    client, mod, path, content, url = native_video
    for endpoint, mode in ((url, "attachment"), (url + "?preview=true", "inline")):
        response = client.get(endpoint)
        assert response.status_code == 200 and response.content == content
        assert response.headers["accept-ranges"] == "bytes"
        assert response.headers["content-type"] == "video/mp4"
        assert response.headers["content-disposition"].startswith(mode + ";")
        assert response.headers["cross-origin-resource-policy"] == "same-origin"
        assert response.headers["cache-control"] == "no-store"
        assert "content-range" not in response.headers
        for headers in ({}, {"Range": "bytes=0-1"}):
            head = client.head(endpoint, headers=headers)
            assert head.status_code == 200 and not head.content
            assert head.headers["content-length"] == str(len(content))
            assert head.headers["etag"] == response.headers["etag"]
            assert head.headers["content-disposition"] == response.headers["content-disposition"]
            assert "content-range" not in head.headers
        for method in (client.get, client.head):
            assert method(endpoint, headers={"sec-fetch-site": "cross-site"}).status_code == 403
            assert method(endpoint, headers={"origin": "https://other.invalid"}).status_code == 403
    assert client.delete("/api/session").status_code == 200
    for method in (client.get, client.head):
        reply = method(url + "?preview=true", headers={"range": "bytes=0-1"})
        assert reply.status_code == 401 and "content-range" not in reply.headers


def test_native_movie_seek_and_if_range(native_video):
    client, mod, path, content, url = native_video
    size = len(content)
    preview = url + "?preview=true"
    tag = client.head(preview).headers["etag"]
    for spec, start, stop in (
        ("0-1", 0, 2),
        ("5-5", 5, 6),
        ("00005-00006", 5, 7),
        ("255000-550000", 255000, 550001),
        ("410000-", 410000, size),
        ("-17", size - 17, size),
        ("-999999", 0, size),
        ("3-999999", 3, size),
        ("0-", 0, size),
        ("7-" + "9" * 5000, 7, size),
    ):
        res = client.get(preview, headers={"Range": "bytes=" + spec, "If-Range": tag})
        assert res.status_code == 206 and res.content == content[start:stop]
        assert res.headers["content-range"] == f"bytes {start}-{stop - 1}/{size}"
        assert res.headers["content-length"] == str(stop - start)
        assert res.headers["accept-ranges"] == "bytes"
        assert res.headers["content-disposition"].startswith("inline;")
    for stale in ('"old"', "W/" + tag):
        res = client.get(preview, headers={"Range": "bytes=0-1", "If-Range": stale})
        assert res.status_code == 200 and res.content == content
        assert "content-range" not in res.headers
    res = client.get(url, headers={"Range": "Bytes=2-7"})
    assert res.status_code == 206 and res.content == content[2:8]
    assert res.headers["content-disposition"].startswith("attachment;")
    assert client.get(preview, headers={"range": "items=4-5"}).status_code == 200


def test_native_movie_unsatisfiable_or_multiple_ranges(native_video):
    client, mod, path, content, url = native_video
    for spec in (
        f"{len(content)}-", "50-4", "-0", "-", "", "a-b", "0-1,4-5", "5-67-89", "9" * 5000 + "-",
    ):
        res = client.get(url + "?preview=true", headers={"Range": "bytes=" + spec})
        assert res.status_code == 416 and not res.content
        assert res.headers["content-range"] == f"bytes */{len(content)}"
        assert res.headers["content-length"] == "0"
        assert res.headers["cache-control"] == "no-store"
    res = client.get(url, headers=[("Range", "bytes=0-1"), ("Range", "bytes=4-5")])
    assert res.status_code == 416 and not res.content


def test_native_movie_descriptor_cleanup_and_replacement(native_video, monkeypatch):
    client, mod, path, content, url = native_video
    opened = []
    original = mod.native_files.find_file
    other = mod.HOME / "outside.mp4"
    other.write_bytes(movie_bytes(b"private"))

    def observe(*args):
        result = original(*args)
        if result:
            opened.append(result[0])
            if len(opened) == 3:
                path.unlink()
                path.symlink_to(other)
        return result

    monkeypatch.setattr(mod.native_files, "find_file", observe)
    preview = url + "?preview=true"
    assert client.head(preview).status_code == 200 and opened[0].closed
    assert client.get(preview, headers={"range": "bytes=-0"}).status_code == 416 and opened[1].closed
    result = client.get(preview, headers={"range": "bytes=0-127"})
    assert result.status_code == 206 and result.content == content[:128] and opened[2].closed
    for method in (client.get, client.head):
        assert method(preview, headers={"range": "bytes=0-1"}).status_code == 404


def test_native_movie_disconnect_closes_stream(native_video):
    import asyncio

    from starlette.requests import ClientDisconnect

    client, mod, path, content, url = native_video
    scope = {"type": "http", "asgi": {"spec_version": "2.4"}}
    stream = path.open("rb")
    result = mod.NativeMovieResponse(stream, 0, len(content), 200, {})

    async def fail(message):
        if message["type"] == "http.response.body":
            raise OSError("client stopped playback")

    with pytest.raises(ClientDisconnect):
        asyncio.run(result(scope, None, fail))
    assert stream.closed


def _silent_source(mod, *, kind="generation", status="done", valid=True):
    from fractions import Fraction

    av = pytest.importorskip("av")

    jid = uuid.uuid4().hex
    path = mod.OUTPUT / "Studio" / (jid + "_00001_.mp4")
    path.parent.mkdir(exist_ok=True)
    if valid:
        with av.open(str(path), "w") as movie:
            track = movie.add_stream("libx264", rate=Fraction(25, 2))
            track.width, track.height, track.pix_fmt = 64, 32, "yuv420p"
            movie.metadata["comment"] = "sensitive container note"
            track.metadata["handler_name"] = "sensitive track note"
            audio = movie.add_stream("aac", rate=44100)
            for i in range(4):
                frame = av.VideoFrame(64, 32, "yuv420p")
                for plane in frame.planes:
                    plane.update(bytes([i * 10 + 70]) * plane.buffer_size)
                frame.pts = i
                movie.mux(track.encode(frame))
            movie.mux(track.encode())
            frame = av.AudioFrame(format="fltp", layout="stereo", samples=1024)
            frame.sample_rate = 44100
            for plane in frame.planes:
                plane.update(bytes(plane.buffer_size))
            movie.mux(audio.encode(frame))
            movie.mux(audio.encode())
    else:
        path.write_bytes(b"invalid")
    mod.jobs.create(jid, kind, {}, {})
    mod.jobs.update(
        jid, status=status, media={"filename": path.name, "bytes": path.stat().st_size, "video": "h264"}
    )
    return path, "/api/tasks/" + jid + "/output"


def test_silent_download_preserves_video_and_omits_audio_and_tags(api):
    av = pytest.importorskip("av")

    client, mod = api
    path, url = _silent_source(mod)
    original = path.read_bytes()
    silent = url + "/silent"
    assert client.get(silent).status_code == 401
    auth(client, mod)
    assert client.get(silent, headers={"origin": "https://elsewhere.invalid"}).status_code == 403
    assert client.get(silent, headers={"sec-fetch-site": "cross-site"}).status_code == 403
    before = set(mod.STATE.iterdir())
    response = client.get(silent)
    assert response.status_code == 200
    assert response.headers["content-type"] == "video/mp4"
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["content-disposition"].endswith('-silent.mp4"')
    assert int(response.headers["content-length"]) == len(response.content)
    assert not set(mod.STATE.iterdir()) - before
    assert b"sensitive" in original and b"sensitive" not in response.content

    def video(data, tracks):
        with av.open(io.BytesIO(data)) as movie:
            assert len(movie.streams) == tracks
            assert len(movie.streams.audio) == tracks - 1
            stream = movie.streams.video[0]
            packets = [
                (p.pts, p.dts, p.duration, p.time_base, bytes(p)) for p in movie.demux(stream) if p.size
            ]
            assert len(packets) == 4
            return stream.average_rate, stream.time_base, stream.duration, packets

    assert video(response.content, 1) == video(original, 2)
    assert original == client.get(url + "?download=true").content == path.read_bytes()
    assert client.get(url, headers={"Range": "bytes=0-1"}).content == original[:2]
    assert client.get(silent).status_code == 200
    assert client.delete(url.removesuffix("/output")).status_code == 200
    assert client.get(silent).status_code == 404


def test_silent_download_only_allows_completed_owned_files(api, tmp_path):
    client, mod = api
    auth(client, mod)
    for status in ("queued", "error", "running", "canceled"):
        _, url = _silent_source(mod, status=status, valid=False)
        assert client.get(url + "/silent").status_code == 404
    _, url = _silent_source(mod, kind="probe", valid=False)
    assert client.get(url + "/silent").status_code == 404
    path, url = _silent_source(mod, valid=False)
    assert client.get(url + "/silent").status_code == 422
    other = tmp_path / "elsewhere.mp4"
    path.rename(other)
    path.symlink_to(other)
    assert client.get(url + "/silent").status_code == 410
    path.unlink()
    path.hardlink_to(other)
    assert client.get(url + "/silent").status_code == 410
    path.unlink()
    assert client.get(url + "/silent").status_code == 410
    jid = uuid.uuid4().hex
    mod.jobs.create(jid, "generation", {}, {})
    mod.jobs.update(jid, status="done", media={"filename": path.name})
    assert client.get("/api/tasks/" + jid + "/output/silent").status_code == 410


def test_silent_download_busy_size_and_cleanup(api, monkeypatch):
    client, mod = api
    auth(client, mod)
    path, url = _silent_source(mod)
    silent = url + "/silent"
    opened = []
    actual = mod.silent_video.tempfile.TemporaryFile

    def capture(*args, **kwargs):
        assert kwargs["dir"] == mod.STATE
        opened.append(actual(*args, **kwargs))
        return opened[-1]

    with monkeypatch.context() as patch:
        patch.setattr(mod.silent_video, "MAX_BYTES", 1)
        assert client.get(silent).status_code == 413
        with pytest.raises(OSError):
            mod.silent_video._LimitedOutput(io.BytesIO()).write(b"123")
    with mod.silent_video.SLOT:
        assert client.get(silent).status_code == 429
    monkeypatch.setattr(mod.silent_video.tempfile, "TemporaryFile", capture)
    assert client.get(silent).status_code == 200 and opened[-1].closed

    def fail(*args):
        raise ValueError("private error")

    monkeypatch.setattr(mod.silent_video, "_remux", fail)
    response = client.get(silent)
    assert response.status_code == 422 and opened[-1].closed and len(opened) == 2
    assert "private error" not in response.text
    assert mod.silent_video.SLOT.acquire(blocking=False)
    mod.silent_video.SLOT.release()


def test_silent_download_disconnect_cleanup(api, monkeypatch):
    client, mod = api
    auth(client, mod)
    path, url = _silent_source(mod)
    held = []

    async def abort(self, scope, receive, send):
        held.append(self.stream)
        assert not self.stream.closed
        assert not mod.silent_video.SLOT.acquire(blocking=False)
        raise RuntimeError("simulated disconnect")

    monkeypatch.setattr(mod.NativeMovieResponse, "__call__", abort)
    with pytest.raises(RuntimeError, match="simulated disconnect"):
        client.get(url + "/silent")
    assert len(held) == 1 and held[0].closed
    assert mod.silent_video.SLOT.acquire(blocking=False)
    mod.silent_video.SLOT.release()
