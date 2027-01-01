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
