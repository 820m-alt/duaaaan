from __future__ import annotations

import json
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

ACTIVE = ("dispatching", "running", "finalizing", "canceling")
TERMINAL = ("done", "error", "canceled")


class Jobs:
    """One SQLite writer per Studio process. All public reads are decoded snapshots."""

    def __init__(self, path: Path):
        self.path = path
        with self.db() as c:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript("""
                CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY, prompt_id TEXT UNIQUE, kind TEXT NOT NULL, params TEXT NOT NULL,
                graph TEXT NOT NULL, status TEXT NOT NULL, step TEXT NOT NULL, progress INTEGER DEFAULT 0,
                error TEXT DEFAULT '', media TEXT, created REAL NOT NULL, started REAL,
                finished REAL, token TEXT UNIQUE, archived INTEGER NOT NULL DEFAULT 0);
                CREATE INDEX IF NOT EXISTS ix_jobs_status ON jobs(status,created);
                CREATE TABLE IF NOT EXISTS submissions (
                    request_key TEXT PRIMARY KEY, spec TEXT NOT NULL, ids TEXT NOT NULL, created REAL NOT NULL
                );
            """)
        self.changed = 0

    @contextmanager
    def db(self):
        c = sqlite3.connect(self.path, timeout=6)
        c.row_factory = sqlite3.Row
        try:
            with c:
                yield c
        finally:
            c.close()

    @staticmethod
    def decode(r, include_graph=False):
        if not r:
            return None
        d = dict(r)
        d.pop("token", None)
        d.pop("archived", None)
        d["params"] = json.loads(d["params"])
        d["media"] = json.loads(d["media"]) if d["media"] else None
        if include_graph:
            d["graph"] = json.loads(d["graph"])
        else:
            d.pop("graph")
        return d

    def one(self, jid=None, pid=None, token=None, include_graph=False):
        key, val = ("id", jid) if jid else (("prompt_id", pid) if pid else ("token", token))
        with self.db() as c:
            return self.decode(
                c.execute(f"SELECT * FROM jobs WHERE {key}=? AND archived=0", (val,)).fetchone(),
                include_graph,
            )

    def summary(self, limit=60, offset=0):
        with self.db() as c:
            # Keep active jobs on page 1 even when there is a long archive.
            rows = c.execute(
                """SELECT * FROM jobs WHERE archived=0
                ORDER BY status IN ('done','error','canceled'), created DESC LIMIT ? OFFSET ?""",
                (limit, offset),
            )
            return [self.decode(r) for r in rows]

    def next(self, active):
        clause = " IN ('dispatching','running','finalizing','canceling')" if active else "='queued'"
        with self.db() as c:
            row = c.execute(
                f"SELECT * FROM jobs WHERE archived=0 AND status{clause} ORDER BY created LIMIT 1"
            ).fetchone()
            return self.decode(row, True)

    def count(self, active=True):
        where = " AND status NOT IN ('done','error','canceled')" if active else ""
        with self.db() as c:
            return c.execute(f"SELECT count(*) FROM jobs WHERE archived=0{where}").fetchone()[0]

    @staticmethod
    def _insert(c, jid, kind, params, workflow, token=None):
        c.execute(
            """INSERT INTO jobs (id,prompt_id,kind,params,graph,status,step,created,token)
            VALUES(?,?,?,?,?,'queued','等待执行',?,?)""",
            (
                jid,
                str(uuid.uuid4()),
                kind,
                json.dumps(params, ensure_ascii=False),
                json.dumps(workflow, ensure_ascii=False),
                time.time(),
                token,
            ),
        )

    def create(self, jid, kind, params, workflow, token=None):
        with self.db() as c:
            self._insert(c, jid, kind, params, workflow, token)
        self.changed += 1
        return self.one(jid)

    def replay(self, key, spec):
        if not key:
            return None
        with self.db() as c:
            old = c.execute("SELECT spec,ids FROM submissions WHERE request_key=?", (key,)).fetchone()
            if not old:
                return None
            if old["spec"] != spec:
                raise ValueError("该 Idempotency-Key 已用于另一组参数，请更换标识")
            entries = []
            for jid in json.loads(old["ids"]):
                row = c.execute("SELECT * FROM jobs WHERE id=? AND archived=0", (jid,)).fetchone()
                if not row:
                    raise ValueError("之前的批次已归档，请更换标识")
                entries.append(self.decode(row))
            return entries

    def batch(self, rows, token, spec):
        """Admit all variations or none. Explicit tokens prevent charging twice on retries."""
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            n = c.execute(
                "SELECT COUNT(*) FROM jobs WHERE status NOT IN ('done','error','canceled')"
            ).fetchone()[0]
            if n + len(rows) > 12:
                raise OverflowError
            if token:
                c.execute(
                    "INSERT INTO submissions VALUES(?,?,?,?)",
                    (token, spec, json.dumps([x[0] for x in rows]), time.time()),
                )
            for jid, params, workflow in rows:
                self._insert(c, jid, "generation", params, workflow)
        self.changed += 1
        return [self.one(x[0]) for x in rows]

    def update(self, jid, **fields):
        assert set(fields) <= set("status step progress error media started finished".split())
        if "media" in fields:
            fields["media"] = json.dumps(fields["media"])
        if fields.get("status") in TERMINAL:
            fields["finished"] = time.time()
        sql = ",".join(k + "=?" for k in fields)
        with self.db() as c:
            n = c.execute(
                f"UPDATE jobs SET {sql} WHERE id=? AND status NOT IN ('done','error','canceled')",
                (*fields.values(), jid),
            ).rowcount
        self.changed += n

    def archive(self, jid):
        with self.db() as c:
            n = c.execute(
                "UPDATE jobs SET archived=1,token=NULL WHERE id=? AND status IN ('done','error','canceled')",
                (jid,),
            ).rowcount
        self.changed += n
        return bool(n)
