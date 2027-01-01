#!/usr/bin/env python3
"""MAGI-2 Preview Studio 離線盤點。只讀本機，不載入任何模型或第三方套件。"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys

GIB = 1 << 30
UNIT = 64 << 20  # 對應 Studio tools/models.py 中的 PART
MANIFESTS = {
    "pro": "models.json", "lite": "models-lite.json", "stream": "models-lite.json",
    "fitq": "models-fitq.json", "int8": "models-int8.json",
}
LABELS = {
    "missing": "缺檔", "partial": "部分下載", "size_mismatch": "大小不符",
    "unverified": "待校驗", "marked": "標記相符", "verified": "SHA-256 通過",
    "digest_mismatch": "SHA-256 不符", "unreadable": "無法讀取", "changed": "檢查中變動",
}
MARKERS = {"absent": "無", "match": "相符", "stale": "過期或損壞"}


def read_json(path):
    # Avoid reading a special file or mistaking model weights for metadata.
    s = path.stat()
    if not stat.S_ISREG(s.st_mode) or s.st_size > 8 << 20:
        raise ValueError(f"非一般中繼檔或檔案過大 {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    before = path.stat()
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 << 20), b""):
            sha.update(block)
    after = path.stat()
    if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
        after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns
    ):
        return None
    return sha.hexdigest()


def valid_path(value):
    return (isinstance(value, str) and value and not Path(value).is_absolute()
            and all(s not in ("", ".", "..") for s in value.split("/")))


def validate(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError("權重清單空白或格式錯誤")
    seen = set()
    for rec in rows:
        if (not isinstance(rec, dict) or not valid_path(rec.get("path"))
                or rec["path"] in seen or type(rec.get("bytes")) is not int or rec["bytes"] <= 0
                or not isinstance(rec.get("sha256"), str)
                or not re.fullmatch("[0-9a-f]{64}", rec["sha256"])
                or type(rec.get("refiner")) is not bool):
            raise ValueError("清單有非法路徑、重複項、長度、SHA-256 或精修標記錯誤")
        seen.add(rec["path"])


def manifest(studio, edition, refiner=False, text_only=False):
    rows = read_json(studio / "resources" / MANIFESTS[edition])
    validate(rows)
    if text_only and (edition != "int8" or refiner):
        raise ValueError("--text-only 僅適用 INT8 基礎文生影片")
    selected = [r for r in rows if (refiner or not r["refiner"])
                and (not text_only or r.get("tier") == "text")]
    if not selected:
        raise ValueError("此模式找不到權重項")
    adapter = None
    if edition == "stream":
        rec = read_json(studio / "resources/adapter.json")
        validate([rec])
        if not valid_path(rec.get("file")):
            raise ValueError("LoRA 路徑錯誤")
        base = Path(os.environ.get("STUDIO_LEGACY_ROOT") or studio)
        path = base / "resources/adapter" / rec["file"]
        state = "absent"
        try:
            if path.is_file():
                state = ("verified" if path.stat().st_size == rec["bytes"]
                         and digest(path) == rec["sha256"] else "invalid")
        except OSError:
            state = "unreadable"
        adapter = {"embedded": state, "path": str(path), "bytes": rec["bytes"]}
        if state != "verified":
            selected.insert(0, rec)
            validate(selected)
    return selected, adapter


def partial(path, rec):
    """Only count ranges accepted by Fetch.fetch, never the sparse file length."""
    tmp, meta = (path.with_name(path.name + ext) for ext in (".part", ".parts"))
    size = rec["bytes"]
    allocated = 0
    try:
        if tmp.is_symlink() or meta.is_symlink():
            return 0, 0, "暫存檔為軟連結，Studio 不接受"
        if not tmp.is_file():
            return 0, 0, "缺少 .part" if meta.exists() else ""
        s = tmp.stat()
        allocated = min(size, getattr(s, "st_blocks", 0) * 512)
        if not meta.is_file():
            return 0, allocated, "缺少 .parts，未計入續傳量"
        info = read_json(meta)
        if (not isinstance(info, dict) or info.get("sha") != rec["sha256"]
                or info.get("unit") != UNIT or not isinstance(info.get("starts"), list)):
            return 0, allocated, "分段清單與目標不符"
        starts = {i for i in info["starts"] if type(i) is int and 0 <= i < size
                  and i % UNIT == 0 and min(i + UNIT, size) <= s.st_size}
        note = "" if len(starts) == len(info["starts"]) else "已忽略重複或無效區段"
        return sum(min(UNIT, size - i) for i in starts), allocated, note
    except (OSError, ValueError):
        return 0, allocated, "無法讀取分段資訊"


def inspect_file(root, rec, verify):
    p = root / rec["path"]
    m = p.with_name(p.name + ".ok")
    out = dict(path=rec["path"], bytes=rec["bytes"], actual_bytes=None,
               marker="absent", status="missing", resumable_bytes=0,
               partial_allocated_bytes=0, note="")
    try:
        try:
            s = p.stat()
        except FileNotFoundError:
            s = None
        if m.exists() or m.is_symlink():
            out["marker"] = "stale"
            if s is not None and s.st_size == rec["bytes"]:
                try:
                    if read_json(m) == [rec["sha256"], s.st_mtime_ns]:
                        out["marker"] = "match"
                except (OSError, ValueError):
                    pass
        if s is None:
            if p.is_symlink():
                out.update(status="unreadable", note="軟連結目標不存在")
                return out
            n, allocated, note = partial(p, rec)
            out.update(resumable_bytes=n, partial_allocated_bytes=allocated, note=note,
                       status="partial" if n or allocated or note else "missing")
        elif not stat.S_ISREG(s.st_mode):
            out.update(status="unreadable", note="非一般檔案")
        else:
            out["actual_bytes"] = s.st_size
            if s.st_size != rec["bytes"]:
                out["status"] = "size_mismatch"
            elif verify:
                actual = digest(p)
                out["status"] = ("changed" if actual is None else
                                 "verified" if actual == rec["sha256"] else "digest_mismatch")
            else:
                out["status"] = "marked" if out["marker"] == "match" else "unverified"
    except OSError as exc:
        out.update(status="unreadable", note=str(exc))
    return out


def disk(path):
    current = path.absolute()
    while not current.exists() and current != current.parent:
        current = current.parent
    try:
        d = shutil.disk_usage(current)
        return dict(checked_path=str(current), total_bytes=d.total, free_bytes=d.free)
    except OSError:
        return dict(checked_path=str(current), total_bytes=None, free_bytes=None)


def read_text(path):
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def host_memory(proc=Path("/proc"), cgroup=Path("/sys/fs/cgroup")):
    info = read_text(proc / "meminfo")
    values = {key: int(n) * 1024 for key, n in
              re.findall(r"^(MemTotal|MemAvailable):\s+(\d+) kB", info, re.M)}
    total = values.get("MemTotal")
    if total is None and hasattr(os, "sysconf"):
        try:
            total = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
        except (ValueError, OSError):
            pass
    # Inspect the current process's cgroup and ancestors, including namespace roots.
    groups = {cgroup, cgroup / "memory"}
    for line in read_text(proc / "self/cgroup").splitlines():
        fields = line.split(":", 2)
        if len(fields) != 3:
            continue
        _, controllers, name = fields
        if controllers and "memory" not in controllers.split(","):
            continue
        root = cgroup / "memory" if controllers else cgroup
        if ".." not in Path(name).parts:
            current = root / name.lstrip("/")
            while current != root:
                groups.add(current)
                current = current.parent
    limits, remaining = [], []
    for group in groups:
        for lim, cur in (("memory.max", "memory.current"),
                         ("memory.limit_in_bytes", "memory.usage_in_bytes")):
            value = read_text(group / lim)
            if not value.isdigit() or int(value) >= 1 << 60:
                continue
            limits.append(int(value))
            used = read_text(group / cur)
            if used.isdigit():
                remaining.append(max(0, int(value) - int(used)))
    caps = limits + ([total] if total is not None else [])
    return dict(physical_bytes=total, available_bytes=values.get("MemAvailable"),
                cgroup_limit_bytes=min(limits, default=None),
                cgroup_headroom_bytes=min(remaining, default=None),
                effective_limit_bytes=min(caps, default=None))


def gpus():
    exe = shutil.which("nvidia-smi")
    if not exe:
        return [], "找不到 nvidia-smi，可離線核對檔案"
    try:
        data = subprocess.run(
            [exe, "--query-gpu=index,name,memory.total,memory.free,driver_version",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=6, check=True)
        rows = []
        for fields in csv.reader(data.stdout.splitlines(), skipinitialspace=True):
            if len(fields) != 5 or not fields[0].strip().isdigit():
                continue
            index, name, size, free, driver = (v.strip() for v in fields)
            rows.append(dict(index=int(index), name=name, driver=driver,
                             total_mib=int(size) if size.isdigit() else None,
                             free_mib=int(free) if free.isdigit() else None))
        return rows, "" if rows else "未取得顯卡資訊"
    except (OSError, subprocess.SubprocessError, UnicodeError, csv.Error):
        return [], "無法查詢 NVIDIA 驅動，已略過顯卡盤點"


def default_studio():
    """Published skill bundles carry manifests. Repository copies use the canonical source."""
    skill = Path(__file__).resolve().parents[1]
    if (skill / "resources").is_dir():
        return skill
    repo_studio = skill.parent.parent / "source/magi2-studio"
    if (repo_studio / "resources").is_dir():
        return repo_studio
    # Backwards compatibility for a loose script invoked from the repository root.
    return Path("source/magi2-studio")


def check(args):
    studio, root = args.studio.expanduser(), args.models.expanduser()
    if root.exists() and not root.is_dir():
        raise ValueError("--models 必須指定模型根目錄")
    rows, adapter = manifest(studio, args.edition, args.refiner, args.text_only)
    files = [inspect_file(root, r, args.verify) for r in rows]
    missing = [f for f in files if f["status"] in ("missing", "partial")]
    pending = [f["path"] for f in files if f["status"] not in ("verified", "marked")]
    need = sum(f["bytes"] - f["partial_allocated_bytes"] for f in missing)
    reserve = need + (3 * GIB if need else 0)
    left = sum(f["bytes"] - f["resumable_bytes"] for f in missing)
    devices, message = gpus()
    memory = host_memory()
    model_disk = disk(root)
    notes = [message] if message else []
    if studio.resolve() == Path(__file__).resolve().parents[1]:
        notes.append("使用技能隨附的清單。要核對實際安裝版本和內置適配器，請用 --studio 指定 Studio 目錄。")
    if model_disk["checked_path"] != str(root.absolute()):
        notes.append("模型目錄尚不存在，容量取自已存在的上層目錄。請確認資料盤掛載。")
    if model_disk["free_bytes"] is not None and model_disk["free_bytes"] < reserve:
        notes.append("模型盤空間低於下載估算，請先核對掛載與可用容量。")
    if any(f["status"] not in ("missing", "partial", "marked", "verified", "unverified")
           for f in files):
        notes.append("有異常成檔，請個別核對。下載與空間估算未計入替換這些檔案的成本。")
    if args.verify and any(f["status"] == "verified" and f["marker"] != "match" for f in files):
        notes.append("有雜湊通過但缺少有效 .ok 的檔案。Studio 仍需自行校驗並建立標記。")
    if not args.verify:
        notes.append(".ok 僅比對清單與修改時間。加 --verify 可逐檔重算 SHA-256，耗時取決於儲存速度。")
    if args.edition == "stream":
        notes.append("Stream 固定 8 次前向，建議高速本機 SSD 及 96–128 GB 級主存。")
        if (memory["effective_limit_bytes"] or 10**12) < 96_000_000_000:
            notes.append("可用主存上限低於建議範圍，先留意是否頻繁換頁或反覆讀盤。")
    if any(f["status"] == "partial" for f in files):
        notes.append("續傳量按 .parts 記錄估計，不代表已通過校驗。稀疏檔案的標示大小不能作為下載進度。")
    if devices:
        notes.append("逐卡查看剩餘顯存。多張卡不會自動合併顯存，還需核對運行環境實際可見裝置。")
    suggestion = {
        "pro": "Pro 先試單條 10 秒 draft。",
        "stream": "2 秒文生只測通路。建議用 06 雪林首幀、5 秒、種子 42 檢查畫面。",
    }.get(args.edition, "先以固定種子、單任務、2 秒 draft 試跑。")
    notes.append(suggestion + "檔案盤點無法證明顯卡相容、成片速度或音畫品質。")
    return dict(edition=args.edition, models=str(root), refiner=args.refiner,
                text_only=args.text_only, verify=args.verify, adapter=adapter,
                count=len(files), bytes=sum(f["bytes"] for f in files),
                files_passed=not pending, pending=pending, missing=[f["path"] for f in missing],
                resumable_bytes=sum(f["resumable_bytes"] for f in missing),
                remaining_download_bytes=left, additional_bytes=need, required_free_bytes=reserve,
                model_disk=model_disk, system_disk=disk(Path(os.path.abspath(os.sep))),
                memory=memory, gpus=devices, files=files, notes=notes)


def human(result):
    def gb(n):
        return "未知" if n is None else f"{n/1e9:.3f} GB"

    def mib(n):
        return "未知" if n is None else f"{n:,} MiB"

    mode = "完整 SHA-256" if result["verify"] else "大小與 .ok 標記"
    tier = "含精修" if result["refiner"] else "僅文生" if result["text_only"] else "基礎"
    print(f"MAGI-2 Preview · {result['edition']} · {tier} · {mode}")
    print(f"模型目錄  {result['models']}")
    print(f"清單 {result['count']} 項，共 {gb(result['bytes'])}，缺成檔 {len(result['missing'])} 項，"
          f"待處理合計 {len(result['pending'])} 項")
    if result["adapter"]:
        print("Stream 內置 LoRA  " + ("SHA-256 通過，已排除外置檔"
              if result["adapter"]["embedded"] == "verified" else "缺失或未通過校驗，已計入外置檔"))
    for f in result["files"]:
        extra = f"  續傳可沿用 {gb(f['resumable_bytes'])}" if f["resumable_bytes"] else ""
        if f["status"] == "size_mismatch":
            extra += f"  現有 {f['actual_bytes']:,} bytes"
        print(f"  {LABELS[f['status']]}  {f['path']}  {f['bytes']:,} bytes  "
              f".ok {MARKERS[f['marker']]}{extra}  {f['note']}".rstrip())
    print(f"按分段紀錄可沿用 {gb(result['resumable_bytes'])}，缺檔尚需傳輸 {gb(result['remaining_download_bytes'])}")
    print(f"缺檔預估需額外可用空間 {gb(result['required_free_bytes'])}（依已配置區塊，新增時含 3 GiB 餘量）")
    for key, name in (("model_disk", "模型盤"), ("system_disk", "系統盤")):
        d = result[key]
        print(f"{name}  可用 {gb(d['free_bytes'])} / 共 {gb(d['total_bytes'])}  {d['checked_path']}")
    m = result["memory"]
    print(f"主機實體記憶體 {gb(m['physical_bytes'])}，可用 {gb(m['available_bytes'])}，"
          f"cgroup 限額 {gb(m['cgroup_limit_bytes'])}，限額餘量 {gb(m['cgroup_headroom_bytes'])}")
    for gpu in result["gpus"]:
        print(f"GPU {gpu['index']}  {gpu['name']}  可用 {mib(gpu['free_mib'])} / "
              f"共 {mib(gpu['total_mib'])}  驅動 {gpu['driver']}")
    for note in result["notes"]:
        print("· " + note)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
        epilog="結束碼 0 所選檔案檢查通過，1 缺件或未通過，2 參數或清單錯誤。硬體只做提示。")
    parser.add_argument("--edition", required=True, choices=MANIFESTS)
    parser.add_argument("--models", type=Path, required=True, help="模型根目錄")
    parser.add_argument("--studio", type=Path, help="指向已安裝的 Studio，可省略以使用隨附或倉庫清單")
    parser.add_argument("--refiner", action="store_true", help="另查精修")
    parser.add_argument("--text-only", action="store_true", help="只查 INT8 文生影片")
    parser.add_argument("--verify", action="store_true", help="完整 SHA-256 校驗，不寫入 .ok")
    parser.add_argument("--json", action="store_true", help="以 JSON 輸出")
    args = parser.parse_args(argv)
    if args.studio is None:
        args.studio = default_studio()
        if not (args.studio / "resources").is_dir():
            parser.error("找不到清單。請使用完整的技能 ZIP，或加 --studio 指向 Studio 目錄")
    try:
        result = check(args)
    except (ValueError, OSError, RuntimeError) as exc:
        if args.json:
            print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        else:
            print(f"無法盤點  {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        human(result)
    return 0 if result["files_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
