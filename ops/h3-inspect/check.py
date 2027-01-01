#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright 2027 820m-alt and h3-inspect contributors
"""Read-only local preflight for two pinned, original Comfy-Org H3 templates."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys

BASE = Path(__file__).resolve().parent / "templates"


def manifest(selection):
    entries = {}
    doc = json.loads((BASE/"models-and-source.json").read_text(encoding="utf-8"))
    for item in doc["templates"]:
        name = item["file"]
        if name not in ("video_minimax_h3_i2v.json", "video_minimax_h3_r2v.json"):
            raise ValueError("Unknown template")
        if selection != "both" and name != f"video_minimax_h3_{selection}.json":
            continue
        if hashlib.sha256((BASE/name).read_bytes()).hexdigest() != item["sha256"]:
            raise ValueError("Local template changed")
        for rec in item["models"]:
            key = rec["path"]
            if not re.fullmatch(r"[a-z_]+/[a-zA-Z0-9_.-]+\.safetensors", key):
                raise ValueError("Invalid model path")
            value = (rec["bytes"], rec["sha256"])
            if value[0] <= 0 or not re.fullmatch("[a-f0-9]{64}", value[1]):
                raise ValueError("Invalid digest or length")
            if entries.setdefault(key, value) != value:
                raise ValueError("Conflicting model revisions")
    if len(entries) != (8 if selection == "both" else 6):
        raise ValueError("Incomplete inventory")
    return entries


def inspect_one(path, expected_size, digest, verify):
    try:
        before = path.stat()
        if not stat.S_ISREG(before.st_mode):
            return "not_regular"
        if before.st_size != expected_size:
            return "wrong_size"
        if not verify:
            return "size_only"
        h = hashlib.sha256()
        with path.open("rb") as stream:
            if not os.path.samestat(before, os.fstat(stream.fileno())):
                return "changed"
            for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
                h.update(block)
            final = os.fstat(stream.fileno())
        after = path.stat()
        for result in (final, after):
            if (not os.path.samestat(before, result) or result.st_mtime_ns != before.st_mtime_ns
                    or result.st_size != before.st_size or result.st_ctime_ns != before.st_ctime_ns):
                return "changed"
        return "verified" if h.hexdigest() == digest else "wrong_hash"
    except FileNotFoundError:
        return "missing"
    except (OSError, RuntimeError):
        return "unreadable"


def inspect(root, entries, verify):
    results = []
    for key, (size, digest) in sorted(entries.items()):
        path = root / key
        status = inspect_one(path, size, digest, verify)
        result = dict(path=key, bytes=size, status=status)
        if status == "missing" and path.parent.is_dir():
            # A subdirectory in the loader calls for a different widget value.
            # Never auto-select or hash a substitute from an existing library.
            try:
                others = sorted(str(p.relative_to(root)) for p in path.parent.rglob(path.name)
                                if p != path and p.is_file() and p.stat().st_size == size)
                if others:
                    result.update(status="nested_candidate", candidates=others[:5])
            except OSError:
                result["status"] = "unreadable"
        results.append(result)
    return dict(items=results, total_bytes=sum(row["bytes"] for row in results),
                missing_at_expected_path_bytes=sum(row["bytes"] for row in results if
                                                   row["status"] in ("missing", "nested_candidate")),
                exact_locations_match=all(row["status"] in ("verified", "size_only") for row in results),
                all_hashes_verified=bool(results) and all(row["status"] == "verified" for row in results))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--models", required=True, type=Path)
    ap.add_argument("--template", choices=("i2v", "r2v", "both"), default="both")
    ap.add_argument("--verify", action="store_true", help="Read and hash files at exact template paths")
    ap.add_argument("--json", action="store_true")
    opts = ap.parse_args()
    root = opts.models.expanduser()
    if root.exists() and not root.is_dir():
        ap.error("--models expects a model directory")
    try:
        result = inspect(root, manifest(opts.template), opts.verify)
    except (OSError, TypeError, KeyError, ValueError) as exc:
        ap.error(str(exc))
    if opts.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        for item in result["items"]:
            print(item["status"].ljust(18), item["path"])
            for candidate in item.get("candidates", []):
                print("  同名同長度候選，需手動選擇並複驗", json.dumps(candidate, ensure_ascii=False))
        print("清單大小", result["total_bytes"], "bytes，預設路徑缺件",
              result["missing_at_expected_path_bytes"], "bytes")
        print("全檔雜湊均相符" if result["all_hashes_verified"] else "未全部通過全檔雜湊校驗")
    return 0 if result["exact_locations_match"] else 1


if __name__ == "__main__":
    sys.exit(main())
