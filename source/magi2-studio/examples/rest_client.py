"""Run on the instance: python3 examples/rest_client.py --prompt '...' [--image scene.png]."""

import argparse
import os
import subprocess
import time
import uuid
from pathlib import Path

import requests


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--prompt", required=True)
    p.add_argument("--image", type=Path)
    p.add_argument("--output", type=Path)
    p.add_argument("--preset", choices=["draft", "standard", "refine"], default="draft")
    p.add_argument("--seconds", type=float, default=10)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--export-only", action="store_true")
    args = p.parse_args()
    root = Path(__file__).resolve().parents[1]
    key = (
        os.getenv("STUDIO_KEY")
        or subprocess.check_output([str(root / "studio"), "key"], text=True).strip()
    )
    base = "http://127.0.0.1:" + os.getenv("PORT", "6006")
    with requests.Session() as s:
        s.trust_env = False
        s.headers.update({"Authorization": "Bearer " + key})

        def send(method, path, **opts):
            r = s.request(method, base + path, timeout=60, **opts)
            if not r.ok:
                raise RuntimeError(r.text[:400])
            return r.json()

        spec = {"prompt": args.prompt, "preset": args.preset, "seed": args.seed, "seconds": args.seconds}
        if args.image:
            with args.image.open("rb") as img:
                item = send("POST", "/api/upload/image", files={"image": (args.image.name, img)})
            spec.update(image=item["name"], aspect="tall" if item["height"] > item["width"] else "wide")
        if args.export_only:
            import json

            print(
                json.dumps(
                    send("POST", "/api/workflow", json={"request": spec}), ensure_ascii=False, indent=2
                )
            )
            return
        tag = uuid.uuid4().hex
        print("Idempotency-Key", tag, flush=True)
        response = send("POST", "/api/tasks", json={"request": spec}, headers={"Idempotency-Key": tag})
        jid = response["task_id"]
        print("task_id", jid, flush=True)
        while True:
            job = send("GET", "/api/tasks/" + jid)
            print(job["status"], job["step"], job["progress"], flush=True)
            if job["status"] == "done":
                break
            if job["status"] in ("error", "canceled"):
                raise RuntimeError(job["error"] or job["status"])
            time.sleep(4)
        target = args.output or Path(jid + ".mp4")
        with s.get(base + "/api/tasks/" + jid + "/output", stream=True, timeout=90) as r:
            r.raise_for_status()
            with target.open("xb") as fp:
                for b in r.iter_content(1024 * 1024):
                    fp.write(b)
        print(target, job["media"])


if __name__ == "__main__":
    main()
