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
