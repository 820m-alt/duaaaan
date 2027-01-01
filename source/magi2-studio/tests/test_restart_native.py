"""Concurrency checks for the two entry points. External services are not required."""

import asyncio
from unittest.mock import patch

import httpx
import pytest

from backend.runtime import Worker
from backend.store import Jobs
from tools import cli


def test_reconnect_preserves_not_sent(tmp_path):
    async def check():
        path = tmp_path / "state.sqlite3"
        Jobs(path).create("a", "generation", {}, {})
        db = Jobs(path)
        worker = Worker(db, "http://offline.invalid", tmp_path)
        await worker.client.aclose()
        attempts = []

        def send(req):
            attempts.append(req.url.path)
            if len(attempts) == 1:
                raise httpx.ConnectError("not listening", request=req)
            if len(attempts) == 2:
                raise httpx.ConnectTimeout("connection timeout", request=req)
            return httpx.Response(200, json={"prompt_id": db.one("a")["prompt_id"]})

        worker.client = httpx.AsyncClient(base_url=worker.url, transport=httpx.MockTransport(send))
        for _ in range(2):
            await worker.dispatch(db.next(False))
            assert db.one("a")["status"] == "queued" and db.one("a")["started"] is None
        await worker.dispatch(db.next(False))
        assert db.one("a")["status"] == "running"
        assert db.next(False) is None
        assert attempts == ["/prompt"] * 3
        await worker.client.aclose()

    asyncio.run(check())


def test_read_timeout_not_replayed(tmp_path):
    async def check():
        db = Jobs(tmp_path / "test.db")
        db.create("a", "generation", {}, {})
        worker = Worker(db, "http://offline.invalid", tmp_path)
        await worker.client.aclose()

        def send(req):
            raise httpx.ReadTimeout("unknown acceptance", request=req)

        worker.client = httpx.AsyncClient(base_url=worker.url, transport=httpx.MockTransport(send))
        await worker.dispatch(db.next(False))
        assert db.one("a")["status"] == "dispatching" and db.next(False) is None
        await worker.client.aclose()

    asyncio.run(check())


@pytest.mark.parametrize("name", ["queue_running", "queue_pending"])
def test_native_jobs_prevent_stop(name):
    status = {"active": 0, "models": {"can_stop": False}}
    native = {name: [[0, "native-job"]]}
    info = {"pid": 8000071, "mode": "gpu"}
    with (
        patch.object(cli, "live", side_effect=[info, None]),
        patch.object(cli, "call", side_effect=[status, native]) as call,
        patch.object(cli.os, "kill") as signal,
    ):
        with pytest.raises(RuntimeError, match="原生 ComfyUI"):
            cli.stop(False)
        call.assert_called_with("GET", "/comfy/queue")
        signal.assert_not_called()


def test_inactive_portal_can_stop_with_old_queued_jobs():
    status = {"active": 2, "models": {"can_stop": False}}
    info = {"pid": 8000071, "mode": "portal"}
    with (
        patch.object(cli, "live", side_effect=[info, None]),
        patch.object(cli, "call", return_value=status) as call,
        patch.object(cli.os, "kill") as signal,
    ):
        cli.stop(False)
        call.assert_called_once_with("GET", "/api/status")
        signal.assert_called_once()
