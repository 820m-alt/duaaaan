#!/usr/bin/env python3
"""只在受信任的自有資料盤間搬運四個固定的 Preview 檔。標準流為雙向二進位協定。"""
from __future__ import annotations

import argparse
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import sys

# Pinned Stream/Lite manifest, no refiner and no adapter. No pathname comes from the wire.
FILES = (
    ("diffusion_models/magi2_preview_nvfp4_comfy.safetensors", 71_829_599_560,
     "7ab1f8107d1a1bffd7b12cf01cf42c06f9f22eb4d61c24d4a621ef7ee06dfd68"),
    ("text_encoders/qwen3.5-27b-magi2-preview-nvfp4.safetensors", 16_245_589_888,
     "129a58cb29b8f89ea8bc64daf508d8e45d0b7b8dd9a0363bc7d7a99e0834be96"),
    ("vae/stable-audio-open-1_magi2-preview_audio_vae.safetensors", 4_853_889_016,
     "7b20458a071231aaf32613b6fbc7945f28f34dbba4f295bb49bad56f5f66b57e"),
    ("vae/wan2.2_vae.safetensors", 1_409_400_960,
     "e40321bd36b9709991dae2530eb4ac303dd168276980d3e9bc4b6e2b75fed156"),
)
UNIT = 64 << 20
SPARE = 3 << 30
MAGIC = b"MAGI-PREVIEW-1\x00"
SAFE = getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)


def note(*args):
    print(*args, file=sys.stderr, flush=True)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def signature():
    return MAGIC + hashlib.sha256(json.dumps([UNIT, FILES]).encode()).digest()


def coordinates():
    return [(i, p, min(UNIT, size - p)) for i, (_, size, _) in enumerate(FILES)
            for p in range(0, size, UNIT)]


def exact(stream, size):
    buf = stream.read(size)
    require(buf is not None and len(buf) == size, "資料流中斷或長度不符，可重跑同一命令")
    return buf


def emit(stream, data):
    require(stream.write(data) == len(data), "資料流寫入不足")
    stream.flush()


def envelope(stream, data):
    emit(stream, hashlib.sha256(data).digest() + data)


def unpack(stream, length):
    digest = exact(stream, 32)
    data = exact(stream, length)
    require(hashlib.sha256(data).digest() == digest, "協定控制資料損壞")
    return data


def safe_dir(root, create=False):
    """Accept explicit, private, absolute roots only, without symlink components."""
    require(root.is_absolute() and root != Path("/") and ".." not in root.parts,
            "根目錄必須是專用的絕對路徑")
    for d in (*reversed(root.parents), root):
        require(not d.is_symlink(), "目錄不能為軟連結")
    if create:
        root.mkdir(parents=True, exist_ok=True, mode=0o700)
    require(root.is_dir(), "根目錄不存在")
    return root


def regular(path, size, write=False):
    st = path.lstat()
    require(stat.S_ISREG(st.st_mode) and st.st_size == size, f"類型或長度不符 {path.name}")
    if write:
        require(st.st_nlink == 1 and st.st_uid == os.geteuid(), "拒絕寫入共用或非本人暫存檔")
    fd = os.open(path, (os.O_RDWR if write else os.O_RDONLY) | SAFE)
    if not os.path.samestat(os.fstat(fd), st):
        os.close(fd)
        raise ValueError("檔案在開啟時被替換")
    return os.fdopen(fd, "r+b" if write else "rb", buffering=0)


def read_at(f, pos, n):
    data = os.pread(f.fileno(), n, pos)
    require(len(data) == n, "檔案在讀取期間縮短")
    return data


def sha(data):
    return hashlib.sha256(data).digest()


def scan(f, row):
    """Hash every byte without relying on .ok or a previously recorded offset."""
    path, size, expected = row
    before = os.fstat(f.fileno())
    digest, ranges = hashlib.sha256(), []
    for pos in range(0, size, UNIT):
        data = read_at(f, pos, min(UNIT, size - pos))
        digest.update(data)
        ranges.append(sha(data))
        del data
    after = os.fstat(f.fileno())
    require(before.st_mtime_ns == after.st_mtime_ns and before.st_size == after.st_size == size,
            "檔案在校驗期間有變動")
    require(digest.hexdigest() == expected, f"全部位元組的 SHA-256 不符 {path}")
    return ranges


def send(root, inp, out):
    root = safe_dir(root)
    require(exact(inp, len(signature())) == signature(), "兩端協定或固定清單不一致")
    coords = coordinates()
    with contextlib.ExitStack() as stack:
        files, hashes = [], []
        for row in FILES:
            name, size, _ = row
            path = root / name
            safe_dir(path.parent)
            # Permit local read-only weight links within the AutoDL data mount.
            # No symlink destination is trusted before checking the entire SHA.
            if path.is_symlink():
                real = path.resolve(strict=True)
                mount = Path("/root/autodl-tmp")
                allowed = mount if root.is_relative_to(mount) else root
                require(real.is_relative_to(allowed), "來源軟連結超出可信資料盤")
                path = real
            f = stack.enter_context(regular(path, size))
            files.append(f)
            hashes += scan(f, row)
            note("來源已全檔驗證", name)
        emit(out, signature())
        envelope(out, b"".join(hashes))
        wanted = unpack(inp, len(coords))
        require(all(x in (0, 1) for x in wanted), "區段選擇無效")
        sent = 0
        for k, (i, pos, n) in enumerate(coords):
            if wanted[k]:
                block = read_at(files[i], pos, n)
                require(sha(block) == hashes[k], "來源資料在搬運期間變動")
                emit(out, block)
                sent += n
                del block
        emit(out, MAGIC)
        note("來源送出", sent, "bytes。目標仍須完整驗證。")
        return sent


def original(root):
    safe_dir(root)
    name, size, digest = FILES[0]
    p = root / name
    safe_dir(p.parent)
    part, meta = Path(str(p) + ".part"), Path(str(p) + ".parts")
    length = meta.lstat().st_size
    require(length <= 1024**2, "分段紀錄過大")
    with regular(meta, length) as f:
        obj = json.loads(exact(f, length))
    require(isinstance(obj, dict) and obj.get("sha") == digest
            and type(obj.get("unit")) is int and obj["unit"] == UNIT
            and isinstance(obj.get("starts"), list), "原分段清單與主模型不一致")
    offsets = obj["starts"]
    require(all(type(i) is int and 0 <= i < size and i % UNIT == 0 for i in offsets)
            and len(set(offsets)) == len(offsets), "分段起點非法或重複")
    return part, set(offsets)


def store(f, pos, block):
    data = memoryview(block)
    while data:
        wrote = os.pwrite(f.fileno(), data, pos)
        require(wrote > 0, "寫入失敗")
        data = data[wrote:]
        pos += wrote
    os.fsync(f.fileno())


def stage_root(root):
    folder = root / ".preview-bridge-v1"
    marker = folder / "schema"
    if not folder.exists():
        folder.mkdir(mode=0o700)
        with marker.open("xb") as f:
            f.write(signature())
            f.flush()
            os.fsync(f.fileno())
    safe_dir(folder)
    with regular(marker, len(signature())) as f:
        require(f.read() == signature(), "既有暫存目錄不屬於此工具或版本不同")
    return folder


def reserve_disks(by_root):
    """Sum the bytes for all roots sharing a device; add the reserve only once."""
    groups = {}
    for root, count in by_root.items():
        dev = root.stat().st_dev
        group = groups.setdefault(dev, {"paths": [], "needed": 0})
        group["paths"].append(root)
        group["needed"] += count
    for group in groups.values():
        paths = group["paths"]
        free = min(shutil.disk_usage(p).free for p in paths)
        required = group["needed"] + SPARE if group["needed"] else 0
        note("目標盤", ", ".join(map(str, paths)), "可用", free, "bytes，預估新增含預留", required, "bytes")
        require(free >= required, "目標盤容量不足，保留已有資料並停止")


def prepare(roots, stack):
    folders = {p: stage_root(p) for p in dict.fromkeys(roots)}
    stages, published, to_create = {}, set(), []
    needed = dict.fromkeys(folders, 0)
    for i, row in enumerate(FILES):
        root = roots[i]
        folder = folders[root]
        dev = root.stat().st_dev
        require(folder.stat().st_dev == dev, "暫存與目的地必須在同一檔案系統")
        name, size, _ = row
        final = root / name
        safe_dir(final.parent, create=True)
        require(final.parent.stat().st_dev == dev, "請勿跨掛載點組裝")
        if final.exists() or final.is_symlink():
            with regular(final, size) as f:
                scan(f, row)
            published.add(i)
            continue
        stage = folder / (str(i) + ".partial")
        if stage.exists() or stage.is_symlink():
            f = stack.enter_context(regular(stage, size, write=True))
            stages[i] = f
            needed[root] += max(0, size - os.fstat(f.fileno()).st_blocks * 512)
        else:
            needed[root] += size
            to_create.append((i, stage, size))
    reserve_disks(needed)
    for i, stage, size in to_create:
        with stage.open("xb") as f:
            f.truncate(size)
        stages[i] = stack.enter_context(regular(stage, size, write=True))
    return folders, stages, published


def receive(existing, root, minimum, inp, out, aux_models=None):
    require(1 <= minimum <= (FILES[0][1] + UNIT - 1) // UNIT, "最低沿用段數無效")
    part, previous = original(existing)
    destinations = [root] if aux_models is None else [root, aux_models]
    checked = [existing]
    for dest in destinations:
        require(all(not (dest.is_relative_to(p) or p.is_relative_to(dest)) for p in checked),
                "目標、輔助及原斷點目錄不可重疊")
        safe_dir(dest, create=True)
        require(all(not dest.samefile(p) for p in checked), "目錄指向相同位置")
        checked.append(dest)
    # Only the two pinned VAE records change volumes. No destination is supplied by the sender.
    roots = tuple(aux_models if aux_models is not None and name.startswith("vae/") else root
                  for name, _, _ in FILES)
    coords = coordinates()
    with contextlib.ExitStack() as stack:
        old = stack.enter_context(regular(part, FILES[0][1]))
        for dest in sorted(destinations):
            lock = dest / ".fetch.lock"
            fd = os.open(lock, os.O_RDWR | os.O_CREAT | SAFE, 0o600)
            stack.callback(os.close, fd)
            require(stat.S_ISREG(os.fstat(fd).st_mode), "鎖檔類型不符")
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        folders, stages, published = prepare(roots, stack)
        emit(out, signature())
        require(exact(inp, len(signature())) == signature(), "來源協定不符，請檢查標準輸出")
        catalog = unpack(inp, 32 * len(coords))
        hashes = [catalog[k:k+32] for k in range(0, len(catalog), 32)]
        need = bytearray(len(coords))
        imported = resumed = good = total = 0
        allocated = {i: os.fstat(f.fileno()).st_blocks > 0 for i, f in stages.items()}
        for k, (i, pos, n) in enumerate(coords):
            if i in published:
                good += int(i == 0)
                continue
            f = stages[i]
            if allocated[i] and sha(read_at(f, pos, n)) == hashes[k]:
                resumed += n
                good += int(i == 0)
                continue
            if i == 0 and pos in previous:
                block = read_at(old, pos, n)
                if sha(block) == hashes[k]:
                    store(f, pos, block)
                    imported += n
                    good += 1
                    del block
                    continue
                del block
            need[k] = 1
            total += n
        note("原始區段已比對搬入", imported, "bytes，暫存再驗沿用", resumed, "bytes")
        note("主模型可用", good, "段，待取", sum(need[i] for i, c in enumerate(coords) if c[0] == 0),
             "段。連同配套待取", total, "bytes")
        require(good >= minimum, "可驗證區段少於最低門檻，未請求權重，先檢查舊資料")
        envelope(out, bytes(need))
        received = 0
        for k, (i, pos, n) in enumerate(coords):
            if not need[k]:
                continue
            data = exact(inp, n)
            require(sha(data) == hashes[k], "接收區段雜湊錯誤，該段未寫入")
            store(stages[i], pos, data)
            received += n
            del data
            if received == total or received % (1 << 30) < n:
                note("核驗後寫入", received, "/", total, "bytes")
        require(exact(inp, len(MAGIC)) == MAGIC, "結尾核對失敗")
        # Validate the whole set before publishing any new names.
        for i, f in stages.items():
            scan(f, FILES[i])
            note("目標已全檔驗證", FILES[i][0])
        for i, f in stages.items():
            staged, final = folders[roots[i]] / (str(i) + ".partial"), roots[i] / FILES[i][0]
            require(os.path.samestat(staged.lstat(), os.fstat(f.fileno())), "暫存被替換")
            # link() publishes exclusively, with no second 94 GB copy. Drop only
            # the temporary name of our own successfully published, verified file.
            os.link(staged, final, follow_symlinks=False)
            staged.unlink()
        note("四個檔案均已驗證，未寫入 .ok，未更改原始斷點。")
        return received


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = ap.add_subparsers(dest="action", required=True)
    source = sub.add_parser("send")
    source.add_argument("--models", type=Path, required=True, help="來源的完整模型目錄")
    target = sub.add_parser("receive")
    target.add_argument("--existing", type=Path, required=True, help="原始 .part/.parts 所在模型根目錄")
    target.add_argument("--models", type=Path, required=True, help="獨立的目標模型根目錄")
    target.add_argument("--aux-models", type=Path, help="可選，將兩個 VAE 保存在獨立模型根目錄")
    target.add_argument("--min-good", type=int, default=646, help="主模型最少沿用段數，預設 646")
    args = ap.parse_args(argv)
    os.umask(0o077)
    try:
        require(not sys.stdin.isatty() and not sys.stdout.isatty(), "請透過雙向管道執行，不能直接連到終端")
        if args.action == "send":
            send(args.models, sys.stdin.buffer, sys.stdout.buffer)
        else:
            receive(args.existing, args.models, args.min_good, sys.stdin.buffer, sys.stdout.buffer, args.aux_models)
    except (OSError, ValueError, RecursionError, KeyboardInterrupt) as exc:
        note("已停止，保留暫存。", str(exc))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
