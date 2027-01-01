#!/usr/bin/env python3
"""只讀核對 MAGI-2 Preview NVFP4。完整檔出分塊參照，斷點檔出差異報告。"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys

SIZE = 71_829_599_560
UNIT = 64 << 20
DIGEST = "7ab1f8107d1a1bffd7b12cf01cf42c06f9f22eb4d61c24d4a621ef7ee06dfd68"


def inspect(path):
    s = path.lstat()
    if not stat.S_ISREG(s.st_mode) or s.st_size != SIZE:
        raise ValueError("只接受符合長度的普通檔案，拒絕軟連結")
    chunks, total = [], hashlib.sha256()
    with path.open("rb") as f:
        if not os.path.samestat(s, os.fstat(f.fileno())):
            raise ValueError("檔案已替換")
        for begin in range(0, SIZE, UNIT):
            block = hashlib.sha256()
            left = min(UNIT, SIZE - begin)
            while left:
                b = f.read(min(4 << 20, left))
                if not b:
                    raise ValueError("讀取時長度縮短")
                block.update(b)
                total.update(b)
                left -= len(b)
            chunks.append(block.hexdigest())
    final = path.lstat()
    if not os.path.samestat(s, final) or s.st_mtime_ns != final.st_mtime_ns or final.st_size != SIZE:
        raise ValueError("掃描期間檔案變動，勿採用")
    return total.hexdigest(), chunks


def reference(path):
    digest, chunks = inspect(path)
    if digest != DIGEST:
        raise ValueError("參照檔完整 SHA-256 不符，拒絕建立分塊表")
    return {"sha": DIGEST, "bytes": SIZE, "unit": UNIT, "hashes": chunks}


def small(path):
    s = path.lstat()
    if not stat.S_ISREG(s.st_mode) or s.st_size > 1024 * 1024:
        raise ValueError("區段表檔案異常")
    return path.read_bytes()


def compare(path, table, trusted):
    raw = small(table)
    if hashlib.sha256(raw).hexdigest() != trusted:
        raise ValueError("分塊參照表與來源摘要不符")
    data = json.loads(raw)
    if (not isinstance(data, dict) or data.get("sha") != DIGEST or data.get("bytes") != SIZE
            or data.get("unit") != UNIT or not isinstance(data.get("hashes"), list)
            or len(data["hashes"]) != (SIZE + UNIT - 1) // UNIT
            or any(not isinstance(v, str) or not re.fullmatch("[a-f0-9]{64}", v) for v in data["hashes"])):
        raise ValueError("分塊參照表格式或版本不符")
    if path.suffix != ".part":
        raise ValueError("斷點檔須以 .part 結尾")
    side = path.with_suffix(".parts")
    recorded = None
    try:
        info = json.loads(small(side))
        if (isinstance(info, dict) and info.get("sha") == DIGEST and info.get("unit") == UNIT
                and isinstance(info.get("starts"), list)
                and all(type(x) is int and 0 <= x < SIZE and x % UNIT == 0 for x in info["starts"])
                and len(info["starts"]) == len(set(info["starts"]))):
            recorded = set(info["starts"])
    except (OSError, ValueError, RecursionError):
        pass
    digest, chunks = inspect(path)
    good = {i * UNIT for i, value in enumerate(chunks) if value == data["hashes"][i]}
    missing = sorted(set(range(0, SIZE, UNIT)) - good)
    if (not missing) != (digest == DIGEST):
        raise ValueError("參照分塊與總摘要矛盾")
    return dict(full_sha256_passed=digest == DIGEST,
                valid_blocks=len(good), missing_blocks=len(missing),
                remaining_bytes=sum(min(UNIT, SIZE - b) for b in missing),
                missing_offsets=missing,
                bad_recorded_offsets=None if recorded is None else sorted(recorded - good),
                recovered_offsets=None if recorded is None else sorted(good - recorded),
                candidate_parts={"sha": DIGEST, "unit": UNIT, "starts": sorted(good)})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--full", type=Path, help="同版本、可信的完整來源檔")
    action.add_argument("--part", type=Path, help="本地已停止寫入的 .part")
    parser.add_argument("--catalog", type=Path, help="由來源檔產生的分塊表")
    parser.add_argument("--catalog-sha256", help="在可信來源端另行核對的分塊表 SHA-256")
    args = parser.parse_args(argv)
    if args.full and (args.catalog or args.catalog_sha256):
        parser.error("完整檔模式不需要參照表")
    if args.part and not (args.catalog and args.catalog_sha256):
        parser.error("比對斷點需要 --catalog 及 --catalog-sha256")
    try:
        result = reference(args.full) if args.full else compare(args.part, args.catalog, args.catalog_sha256)
    except (OSError, ValueError, RecursionError) as e:
        print("無法完成校驗。", str(e), file=sys.stderr)
        return 2
    payload = (json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    sys.stdout.buffer.write(payload)
    if args.full:
        print("參照表 SHA-256", hashlib.sha256(payload).hexdigest(), file=sys.stderr)
    return 0 if result.get("full_sha256_passed", True) else 1


if __name__ == "__main__":
    sys.exit(main())
