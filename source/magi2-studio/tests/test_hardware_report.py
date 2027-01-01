from tools.benchmark import host_memory, observed_samples


def test_container_ram(tmp_path):
    assert host_memory(tmp_path) == {}
    (tmp_path / "memory.stat").write_text("anon 6291456\nfile 2097152\n")
    (tmp_path / "memory.current").write_text("9437184\n")
    (tmp_path / "memory.max").write_text("1073741824\n")
    assert host_memory(tmp_path) == dict(anonymous_mib=6, file_mib=2, total_mib=9, limit_mib=1024)
    (tmp_path / "memory.max").write_text("max\n")
    assert host_memory(tmp_path)["limit_mib"] is None


def test_single_device_only(tmp_path):
    path = tmp_path / "device.csv"
    path.write_text("not available\n3, 123, 0\n6, 500, 4\n3, 240, 97\n3, [N/A], 100\n")
    assert observed_samples(path) == [123, 240]


def test_benchmark_native_handoff(tmp_path):
    from uuid import UUID

    from backend.graph import Job, graph
    from tools.benchmark import native_result, native_submit

    state = {}
    calls = []

    def request(path, **kwargs):
        calls.append(path)
        if path == "/api/recipe":
            return {"request": Job(**kwargs["json"]["request"]).model_dump()}
        if path == "/api/workflow":
            return {"prompt": graph(Job(**kwargs["json"]["request"]), "default", "lite")}
        if path == "/comfy/api/prompt":
            data = kwargs["json"]
            state["pid"] = data["prompt_id"]
            return {"prompt_id": data["prompt_id"]}
        assert path == "/comfy/api/history/" + state["pid"]
        return state.get("data", {})

    jid, pid, workflow, params = native_submit(
        request, {"request": {"prompt": "茶", "seed": 2027, "seconds": 2}}
    )
    assert UUID(pid) and len(jid) == 32
    assert workflow["prompt"]["14"]["inputs"]["filename_prefix"] == "Studio/" + jid
    assert params["seed"] == 2027
    args = (request, jid, pid, params, 123, tmp_path)
    assert native_result(*args)["status"] == "running"
    state["data"] = {
        pid: {
            "status": {
                "status_str": "error",
                "messages": [["execution_error", {"exception_message": "test"}]],
            }
        }
    }
    assert native_result(*args)["error"] == "test"
    name = jid + "_00001_.mp4"
    path = tmp_path / "Studio" / name
    path.parent.mkdir()
    path.write_bytes(b"synthetic structural fixture")
    state["data"] = {
        pid: {
            "status": {
                "completed": True,
                "messages": [
                    ["execution_start", {"timestamp": 1800000000000}],
                    ["execution_success", {"timestamp": 1800000002150}],
                ],
            },
            "outputs": {"14": {"images": [{"type": "output", "subfolder": "Studio", "filename": name}]}},
        }
    }
    done = native_result(*args)
    assert done["status"] == "done" and done["timing"] == "native_events"
    assert abs(done["finished"] - done["started"] - 2.15) < 0.00001
    assert calls.count("/comfy/api/prompt") == 1
    assert "/api/tasks" not in calls


def stream_history(pid="example", cached=()):
    return {
        "status": {
            "completed": True,
            "messages": [
                ["execution_start", {"prompt_id": pid, "timestamp": 1800000000000}],
                ["execution_cached", {"prompt_id": pid, "nodes": list(cached)}],
                ["execution_success", {"prompt_id": pid, "timestamp": 1800000001234}],
            ],
        }
    }


def test_stream_audit_detects_sampler_or_downstream_reuse():
    from tools.benchmark import stream_audit

    audit = stream_audit(stream_history(), "example", True)
    assert audit["accepted"] and audit["cached_nodes"] == []
    assert audit["engine_duration_s"] == 1.234
    for node in (9, "11", 12, 13, 14, 20):
        result = stream_audit(stream_history(cached=("1", "2", node)), "example")
        assert result["cached_generation_nodes"] == [str(node)]
        assert not result["accepted"] and result["reason"] == "cached_generation"
    assert stream_audit(stream_history(cached=("1", "2")), "example")["accepted"]
    assert not stream_audit(stream_history(cached=("1", "2")), "example", True)["accepted"]
    assert not stream_audit(stream_history(), "other")["accepted"]
    assert not stream_audit({}, "example")["accepted"]
    partial = stream_history()
    partial["status"]["messages"].pop(1)
    assert not stream_audit(partial, "example")["accepted"]


def test_uncached_stream_preflight():
    import pytest
    from tools.benchmark import require_uncached_engine

    args = []

    def get(path):
        assert path == "/comfy/api/system_stats"
        return {"system": {"argv": args}}

    with pytest.raises(SystemExit):
        require_uncached_engine(get, "stream")
    args.append("--cache-none")
    require_uncached_engine(get, "stream")
    with pytest.raises(SystemExit):
        require_uncached_engine(get, "pro")
    args.append("--high-ram")
    with pytest.raises(SystemExit):
        require_uncached_engine(get, "stream")


def test_uncached_engine_is_opt_in(tmp_path, monkeypatch):
    from tools import cli

    root = tmp_path / "ComfyUI"
    nodes = root / "custom_nodes"
    (nodes / "comfyui-nd-magi2-offload").mkdir(parents=True)
    (nodes / "comfyui-nd-magi2-offload/__init__.py").touch()
    (nodes / "studio_probe.py").touch()
    (root / "main.py").touch()
    monkeypatch.setattr(cli, "COMFY", root)
    monkeypatch.setattr(cli, "HOME", tmp_path)
    monkeypatch.setattr(cli, "STATE", tmp_path)
    monkeypatch.setattr(cli, "EDITION", "stream")
    monkeypatch.delenv("STUDIO_COMFY_CACHE_NONE", raising=False)
    assert "--cache-none" not in cli.engine_args(False)
    monkeypatch.setenv("STUDIO_COMFY_CACHE_NONE", "1")
    assert "--cache-none" in cli.engine_args(False)
    monkeypatch.setattr(cli, "EDITION", "lite")
    assert "--cache-none" not in cli.engine_args(False)


def test_stream_benchmark_same_seed_cache_rejected(tmp_path, monkeypatch):
    import contextlib
    import json
    import sys

    import pytest
    from tools import benchmark as b

    monkeypatch.setattr("importlib.util.find_spec", lambda name: object())
    monkeypatch.setattr(b, "HOME", tmp_path)
    (tmp_path / "state").mkdir()
    (tmp_path / "state/access.key").write_text("local test only")
    monkeypatch.setattr(b, "gpu", lambda: {"visible_devices": 1})
    monkeypatch.setattr(b, "host_memory", lambda: {})
    monkeypatch.setattr(b, "sampling", lambda path: contextlib.nullcontext())
    monkeypatch.setattr(b, "observed_samples", lambda path: [812, 968])
    media = {"frames": 25, "avg_frame_stddev": 10.0, "audio_peak": 0.8, "avg_adjacent_diff": 1.0}
    monkeypatch.setattr(b, "measurements", lambda path: media)
    recipe = tmp_path / "draft.json"
    recipe.write_text(json.dumps({"request": {"seed": 42}}))

    class Response:
        ok = True

        def __init__(self, data):
            self.data = data

        def json(self):
            return self.data

    def request(self, method, url, **kwargs):
        path = url.removeprefix(b.URL)
        if path == "/api/tasks":
            assert method == "POST" and kwargs["json"]["request"]["seed"] == 43
        routes = {
            "/api/status": {"ready": True, "active": 0, "edition": "stream", "version": "1",
                            "comfy_version": "0.46.0"},
            "/comfy/api/queue": {},
            "/api/tasks": {"task_id": "job", "prompt_id": "example"},
            "/api/tasks/job": {"status": "done", "media": {"filename": "job_00001_.mp4"},
                               "step": "done", "progress": 100, "started": 1, "finished": 3, "params": {}},
            "/api/tasks/job/workflow": {"prompt": {}},
            "/comfy/api/history/example": {"example": stream_history(cached=["9", "13"])},
        }
        return Response(routes[path])

    monkeypatch.setattr(b.requests.Session, "request", request)
    monkeypatch.setattr(sys, "argv", ["benchmark.py", str(recipe), "--tag", "warm", "--seed", "43"])
    with pytest.raises(SystemExit, match="cache_audit"):
        b.main()
    report_dir = tmp_path / "benchmarks/stream-warm"
    report = json.loads((report_dir / "report.json").read_text())
    assert not report["cache_audit"]["accepted"]
    assert report["cache_audit"]["cached_generation_nodes"] == ["9", "13"]
    assert (report_dir / "prompt.id").read_text().strip() == "example"
    assert json.loads(recipe.read_text())["request"]["seed"] == 42
