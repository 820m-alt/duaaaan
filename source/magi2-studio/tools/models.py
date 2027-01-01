"""Pinned MAGI-2 Preview downloads. No credentials, no remote code, explicit sources."""

from __future__ import annotations

import argparse
import concurrent.futures
import fcntl
import hashlib
import json
import os
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EDITION = os.getenv("MAGI_EDITION") or (
    (ROOT / "edition.txt").read_text().strip() if (ROOT / "edition.txt").is_file() else "pro"
)
if EDITION not in ("pro", "lite", "stream", "int8", "fitq", "24g"):
    raise ValueError("Unknown MAGI_EDITION")
MANIFEST = {
    "pro": "models.json",
    "lite": "models-lite.json",
    "stream": "models-lite.json",
    "24g":"models-lite.json",
    "int8": "models-int8.json",
    "fitq": "models-fitq.json",
}[EDITION]
FILES = json.loads((ROOT / "resources" / MANIFEST).read_text())
PAGED = EDITION == "int8" and os.getenv("STUDIO_INT4") == "1"
if PAGED:
    FILES = [r for r in FILES if not r["path"].startswith("diffusion_models/magi2_preview_int8_convrot")]
ADAPTER = json.loads((ROOT / "resources/adapter.json").read_text())
EMBEDDED = Path(os.getenv("STUDIO_LEGACY_ROOT", ROOT)) / "resources/adapter" / ADAPTER["file"]


def has_embedded():
    if EDITION not in ("stream","24g") or not EMBEDDED.is_file() or EMBEDDED.stat().st_size != ADAPTER["bytes"]:
        return False
    with EMBEDDED.open("rb") as fp:
        return hashlib.file_digest(fp, "sha256").hexdigest() == ADAPTER["sha256"]


BUNDLED = has_embedded()
if EDITION in ("stream","24g") and not BUNDLED:
    FILES = [ADAPTER, *FILES]
MiB = 1 << 20
PART = 64 * MiB
SPARE = 3 * 2**30
DEFAULT = Path(os.getenv("MAGI_HOME", "/root/autodl-tmp/magi2")) / "models"
PUBLIC_MOUNT = Path("/.autodl")
PUBLIC_HINTS = json.loads((ROOT / "resources/autodl-candidates.json").read_text())


def sha256(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def atomic(path, obj):
    # Use a unique file on the same disk. Never follow an old .new link.
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as fp:
        tmp = Path(fp.name)
        try:
            json.dump(obj, fp, ensure_ascii=False)
            fp.write("\n")
            fp.flush()
            os.fsync(fp.fileno())
            fp.close()
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def match(p, rec):
    try:
        if not p.is_file() or p.stat().st_size != rec["bytes"]:
            return False
        info = json.loads(p.with_name(p.name + ".ok").read_text())
        return info == [rec["sha256"], p.stat().st_mtime_ns]
    except (OSError, ValueError):
        return False


def check(p, rec):
    marker = p.with_name(p.name + ".ok")
    first = p.stat() if p.is_file() else None
    valid = first is not None and first.st_size == rec["bytes"] and sha256(p) == rec["sha256"]
    last = p.stat() if p.is_file() else None
    if (not valid or last is None or not os.path.samestat(first, last)
            or first.st_size != last.st_size or first.st_mtime_ns != last.st_mtime_ns):
        # Invalidate a matching but untrustworthy claim. Preserve the actual checkpoint.
        if match(p, rec):
            atomic(marker, {"status": "verification_failed"})
        raise ValueError(f"校验未通过 {p.name}，请核对内容及是否仍有进程写入")
    atomic(marker, [rec["sha256"], last.st_mtime_ns])


def source_urls(f, source):
    path = f"{f['repo']}/resolve/{f['revision']}/{f['file']}"
    official = "https://huggingface.co/" + path
    if source == "hf":
        return [official] + (source_urls(f["alternate"], source) if f.get("alternate") else [])
    urls = []
    if f.get("ms_commit"):
        urls.append(f"https://www.modelscope.cn/models/{f['repo']}/resolve/{f['ms_commit']}/{f['file']}")
    if f.get("alternate"):
        urls.extend(source_urls(f["alternate"], source))
    urls.append("https://hf-mirror.com/" + path)
    return urls


def known_names(rec):
    names = [rec["path"], rec["file"], Path(rec["path"]).name]
    alt = rec.get("alternate") or {}
    if alt.get("file"):
        names.extend([alt["file"], "magi2/" + alt["file"]])
    return list(dict.fromkeys(names))


def mounted_candidates(root, rows):
    """Inspect only documented model names at fixed, operator-controlled locations.
    Matching file sizes are hints. No file is linked until the complete SHA-256 matches.
    """
    installed = Path(os.getenv("COMFY_DIR", ROOT.parent / "ComfyUI")) / "models"
    roots = [installed]
    for name in os.getenv("STUDIO_MODEL_CACHE", "").split(os.pathsep):
        if name and Path(name).is_absolute():
            roots.append(Path(name))
    try:
        locations = [d.resolve() for d in roots if d.is_dir() and d.resolve() != root.resolve()]
        public = PUBLIC_MOUNT.resolve() if PUBLIC_MOUNT.is_dir() else None
    except (OSError, RuntimeError):
        return {}
    matches = {}
    for rec in rows:
        path = rec["path"]
        dest = root / path
        if dest.exists() or dest.is_symlink() or dest.with_name(dest.name + ".part").exists():
            continue
        candidates = [(folder, folder / name) for folder in locations for name in known_names(rec)]
        rel = PUBLIC_HINTS.get(rec["sha256"])
        if public and rel:
            candidates.append((public, public / rel))
        for directory, item in candidates:
            try:
                full = item.resolve(strict=True)
                if (
                    not full.is_relative_to(directory)
                    or not full.is_file()
                    or full.stat().st_size != rec["bytes"]
                ):
                    continue
                if full not in matches.setdefault(path, []):
                    matches[path].append(full)
            except (OSError, RuntimeError):
                continue
    return matches


def disk_budget(root, rows):
    """A sparse .part has full logical size from byte 1. Count only allocated blocks."""
    extra = 0
    unverified = []
    for rec in rows:
        p = root / rec["path"]
        if p.exists():
            if not match(p, rec):
                unverified.append(rec["path"])
            continue
        partial = p.with_name(p.name + ".part")
        try:
            allocated = partial.stat().st_blocks * 512 if not partial.is_symlink() else 0
        except OSError:
            allocated = 0
        extra += max(rec["bytes"] - allocated, 0)
    return {
        "additional_bytes": extra,
        "required_free_bytes": extra + SPARE if extra > 0 else 0,
        "unverified": unverified,
    }


def inventory(root, refiner=False, *, files=None):
    rows = [i for i in (FILES if files is None else files) if refiner or not i["refiner"]]
    missing = [i for i in rows if not match(root / i["path"], i)]
    return {
        "count": len(rows),
        "missing": [i["path"] for i in missing],
        "bytes": sum(i["bytes"] for i in rows),
        "missing_bytes": sum(i["bytes"] for i in missing),
        **disk_budget(root, missing),
    }


def job_inventory(root, job, edition):
    if edition == "int8":
        from backend.int8_graph import required_paths

        paths = set(required_paths(job))
        if PAGED:
            paths = {p for p in paths if not p.startswith("diffusion_models/magi2_preview_int8_convrot")}
        files = [f for f in FILES if f["path"] in paths]
        if len(files) != len(paths):
            raise RuntimeError("INT8 清单与节点所需文件不同")
        return inventory(root, job.preset == "refine", files=files)
    return inventory(root, job.preset == "refine")


def resume_guard(path, rec, minimum):
    """No network or writes. Run under the downloader lock, never on a shared writable replica."""
    if path.is_symlink():
        raise ValueError("严格续传不接受软链接目标")
    marker = path.with_name(path.name + ".ok")
    tmp = path.with_name(path.name + ".part")
    meta = path.with_name(path.name + ".parts")
    for item in (marker, tmp, meta):
        if item.is_symlink() or (item.exists() and (not item.is_file() or item.stat().st_nlink != 1)):
            raise ValueError("续传元数据或临时文件不是独立普通文件，已停止")
    if path.exists():
        if not path.is_file():
            raise ValueError("目标不是普通文件")
        return None  # Always rehash the final file below; do not rely on .ok.
    if not tmp.is_file() or not meta.is_file() or tmp.stat().st_size != rec["bytes"]:
        raise ValueError("严格续传需要原 .part 和 .parts 及正确的预分配长度")
    if meta.stat().st_size > 8 * MiB:
        raise ValueError("分段记录过大")
    info = json.loads(meta.read_text())
    if (not isinstance(info, dict) or info.get("sha") != rec["sha256"]
            or type(info.get("unit")) is not int or info["unit"] != PART
            or not isinstance(info.get("starts"), list)):
        raise ValueError("分段记录不匹配，拒绝从头下载")
    offsets = info["starts"]
    if any(type(i) is not int or not 0 <= i < rec["bytes"] or i % PART for i in offsets):
        raise ValueError("分段起点异常")
    done = set(offsets)
    if len(done) != len(offsets) or len(done) < minimum:
        raise ValueError("已记录区段数不足或重复，保留原文件并停止")
    progress = sum(min(PART, rec["bytes"] - i) for i in done)
    print(f"仅续传，记录 {len(done)} 段，待补 {rec['bytes'] - progress} bytes，最终仍以完整 SHA-256 为准")
    return done


class Fetch:
    """Write only validated byte ranges. A .parts file survives interrupted downloads."""

    def __init__(self, root, files, args):
        self.root, self.files, self.args = root, files, args
        self.total = sum(x["bytes"] for x in files)
        self.got = self.prev = 0
        self.tick = time.monotonic()
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.state = root / ".progress.json"
        self.local = threading.local()

    def report(self, stage, filename="", force=False):
        t = time.monotonic()
        if not force and t - self.tick < 4:
            return
        rate = max(0, self.got - self.prev) / max(0.1, t - self.tick) if not force else 0
        self.tick, self.prev = t, self.got
        data = dict(
            stage=stage,
            file=filename,
            received=self.got,
            total=self.total,
            mbps=round(rate / 1e6, 2),
            remaining_seconds=round((self.total - self.got) / rate) if rate > 0 else None,
            time=int(time.time()),
        )
        atomic(self.state, data)
        print(
            f"{stage}  {self.got / 1e9:.3f}/{self.total / 1e9:.3f} GB  {rate / 1e6:.1f} MB/s  {filename}",
            flush=True,
        )

    def read(self, rec, fd, start, end):
        import requests

        if not hasattr(self.local, "session"):
            self.local.session = requests.Session()
        urls = source_urls(rec, self.args.source)
        offset = start
        for i in range(self.args.retries):
            if self.stop.is_set():
                return
            try:
                with self.local.session.get(
                    urls[i % len(urls)],
                    stream=True,
                    timeout=(12, 60),
                    headers={
                        "Range": f"bytes={offset}-{end}",
                        "Accept-Encoding": "identity",
                    },
                ) as r:
                    expected = f"bytes {offset}-{end}/{rec['bytes']}"
                    if r.status_code == 206:
                        if r.headers.get("Content-Range") != expected:
                            raise ValueError("服务器返回错误区间")
                    elif r.status_code != 200 or offset != 0 or end + 1 != rec["bytes"]:
                        raise ValueError(f"HTTP {r.status_code}，需要分段下载支持")
                    for b in r.iter_content(512 * 1024):
                        if self.stop.is_set():
                            return
                        if offset + len(b) > end + 1:
                            raise ValueError("响应超出指定区间")
                        if os.pwrite(fd, b, offset) != len(b):
                            raise OSError("写入失败")
                        offset += len(b)
                        with self.lock:
                            self.got += len(b)
                            self.report("下载", Path(rec["path"]).name)
                    if offset != end + 1:
                        raise ValueError("下载不完整")
                    return
            except (requests.RequestException, ValueError) as exc:
                if offset == end + 1:
                    return
                err = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
                if i + 1 == self.args.retries:
                    raise RuntimeError(f"{rec['path']} 起点 {start}，重试失败 ({err})") from None
                print(f"重试 {i + 1}  {rec['path']}  @{start}  {err}", flush=True)
                self.stop.wait(min(20, 2**i))

    def fetch(self, rec):
        p = self.root / rec["path"]
        minimum = getattr(self.args, "resume_min_blocks", 0)
        if minimum:
            if p.parent.resolve() != p.parent.absolute():
                raise ValueError("严格续传拒绝间接目录链接")
            guarded = resume_guard(p, rec, minimum)
        else:
            p.parent.mkdir(parents=True, exist_ok=True)
        if p.is_symlink() and not p.exists():
            raise ValueError(f"软链接目标不存在 {p.name}，请先挂载原目录")
        if p.exists():
            if minimum or self.args.verify or not match(p, rec):
                self.report("校验", p.name, True)
                check(p, rec)
            self.got += rec["bytes"]
            return
        if self.args.verify:
            raise RuntimeError("缺少 " + rec["path"])
        tmp = p.with_name(p.name + ".part")
        meta = p.with_name(p.name + ".parts")
        total = rec["bytes"]
        done = set()
        if tmp.is_symlink() or meta.is_symlink():
            raise ValueError("临时文件不能为符号链接")
        if minimum:
            if guarded is None:
                raise ValueError("文件在检查期间发生变化，已停止")
            done = guarded
        elif tmp.is_file() and meta.is_file():
            saved = json.loads(meta.read_text())
            if saved["sha"] == rec["sha256"] and saved["unit"] == PART:
                done = {
                    i
                    for i in saved["starts"]
                    if 0 <= i < total and i % PART == 0 and min(total, i + PART) <= tmp.stat().st_size
                }
        self.got += sum(min(PART, total - i) for i in done)
        self.report("下载", p.name, True)
        with tmp.open("r+b" if minimum or tmp.exists() else "w+b") as out:
            if not minimum:
                out.truncate(total)
            elif os.fstat(out.fileno()).st_size != total:
                raise ValueError("文件在检查期间发生变化，已停止")

            def block(start):
                if self.stop.is_set():
                    return
                end = min(total, start + PART) - 1
                self.read(rec, out.fileno(), start, end)
                if self.stop.is_set():
                    return
                with self.lock:
                    if minimum:
                        os.fsync(out.fileno())
                    done.add(start)
                    atomic(meta, dict(sha=rec["sha256"], unit=PART, starts=sorted(done)))
                    self.report("下载", p.name)

            with concurrent.futures.ThreadPoolExecutor(self.args.workers) as pool:
                tasks = [pool.submit(block, i) for i in range(0, total, PART) if i not in done]
                try:
                    for future in concurrent.futures.as_completed(tasks):
                        future.result()
                except BaseException:
                    self.stop.set()
                    for f in tasks:
                        f.cancel()
                    raise
            os.fsync(out.fileno())
        self.report("校验", p.name, True)
        if sha256(tmp) != rec["sha256"]:
            raise ValueError(
                f"完整 SHA-256 不符 {p.name}，保留两个断点文件，不自动重下。请比对可信分块清单"
            )
        os.replace(tmp, p)
        atomic(p.with_name(p.name + ".ok"), [rec["sha256"], p.stat().st_mtime_ns])
        meta.unlink(missing_ok=True)

    def reuse(self, external):
        """Link only fully verified data, never overwrite existing model files."""
        root = external.expanduser().resolve()
        if not root.is_dir():
            raise ValueError(f"找不到已有模型目录 {root}")
        for rec in self.files:
            target = self.root / rec["path"]
            if target.exists():
                continue
            for name in known_names(rec):
                candidate = (root / name).resolve()
                if not candidate.is_file() or candidate.stat().st_size != rec["bytes"]:
                    continue
                self.report("校验已有模型", candidate.name, True)
                if sha256(candidate) != rec["sha256"]:
                    print(f"跳过内容不同的文件 {candidate.name}", flush=True)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                target.symlink_to(candidate)
                atomic(target.with_name(target.name + ".ok"), [rec["sha256"], target.stat().st_mtime_ns])
                print(f"已链接 {rec['path']}", flush=True)
                break

    def link_mounted(self):
        options = mounted_candidates(self.root, self.files)
        self.total = sum(r["bytes"] for r in self.files if r["path"] in options)
        linked = 0
        self.report("校验已有模型", "", True)
        for rec in self.files:
            choices = options.get(rec["path"])
            if not choices:
                continue
            target = self.root / rec["path"]
            for candidate in choices:
                self.report("校验已有模型", target.name, True)
                initial = candidate.stat()
                digest = sha256(candidate)
                current = candidate.stat()
                if (
                    digest != rec["sha256"]
                    or current.st_mtime_ns != initial.st_mtime_ns
                    or current.st_ino != initial.st_ino
                ):
                    continue
                if target.exists() or target.is_symlink():
                    break
                target.parent.mkdir(parents=True, exist_ok=True)
                target.symlink_to(candidate)
                atomic(target.with_name(target.name + ".ok"), [digest, current.st_mtime_ns])
                linked += 1
                print("已核验并链接", rec["path"], flush=True)
                break
            self.got += rec["bytes"]
        self.report(
            "复用完成",
            f"发现 {len(options)} 项，已通过完整校验并链接 {linked} 项。其余文件未改变。",
            True,
        )

    def run(self):
        if getattr(self.args, "link_cache", False):
            self.link_mounted()
            return
        for external in self.args.reuse:
            self.reuse(external)
        budget = disk_budget(self.root, self.files)
        needed = budget["additional_bytes"]
        free = shutil.disk_usage(self.root).free
        if not self.args.verify and free < budget["required_free_bytes"]:
            raise RuntimeError(
                f"磁盘空间不足，还需 {needed / 1e9:.1f} GB 加 3 GiB 余量，空闲 {free / 1e9:.1f} GB"
            )
        for rec in self.files:
            self.fetch(rec)
        self.report("完成", "", True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, default=Path(os.getenv("WEIGHTS_DIR", DEFAULT)))
    ap.add_argument("--source", choices=["cn", "hf"], default="cn")
    ap.add_argument("--workers", type=int, default=6, choices=range(1, 17))
    ap.add_argument("--retries", type=int, default=12, choices=range(1, 21))
    ap.add_argument("--refiner", action="store_true", help="另下高分辨率精修模型")
    ap.add_argument("--resume-min-blocks", type=int, metavar="N",
                    help="仅续传一个主模型，至少已有 N 个已记录分段。拒绝新建或重置断点")
    ap.add_argument("--verify", action="store_true", help="仅做完整的 SHA-256 校验，标记可用文件")
    ap.add_argument(
        "--reuse",
        type=Path,
        action="append",
        default=[],
        help="尝试校验并链接已有目录，可多次提供。与 --verify 合用不下载",
    )
    ap.add_argument("--plan", action="store_true", help="显示缺失文件，不下载")
    ap.add_argument(
        "--link-cache",
        action="store_true",
        help="仅核验并链接已有的 ComfyUI、指定缓存与平台公共文件，不下载",
    )
    ap.add_argument(
        "--only",
        choices=["core", "support", "all", "small", "adapter", "text"],
        default="all",
        help="core 主模型，support 编码器与 VAE，small 小文件，adapter 蒸馏适配器，text 仅限 INT8 文生视频",
    )
    args = ap.parse_args()
    if args.link_cache and (args.reuse or args.verify):
        ap.error("--link-cache 请单独使用，可加 --plan、--refiner 或 --only")
    if args.only == "text" and EDITION != "int8":
        ap.error("--only text 仅适用于 INT8 版")
    files = [
        x
        for x in FILES
        if (args.refiner or not x["refiner"])
        and (
            args.only == "all"
            or (args.only == "text" and (x.get("tier") == "text" or x["refiner"]))
            or (args.only == "adapter" and x["path"].startswith("loras/"))
            or (args.only == "small" and x["bytes"] < 30 * MiB)
            or (args.only == "support" and not x["path"].startswith("diffusion_models/"))
            or (args.only == "core" and x["path"].startswith("diffusion_models/"))
        )
    ]
    root = args.root.expanduser().resolve()
    if args.resume_min_blocks is not None:
        if (args.resume_min_blocks < 1 or args.only != "core" or len(files) != 1 or args.refiner
                or args.verify or args.link_cache or args.reuse or args.plan or not root.is_dir()):
            ap.error("--resume-min-blocks 需为正整数，配合 --only core 和现有目录，仅支持单个主模型续传")
    if args.plan:
        details = inventory(root, args.refiner, files=files)
        details["possible_cache"] = list(mounted_candidates(root, files))
        print(json.dumps(details, indent=2, ensure_ascii=False))
        return 0
    root.mkdir(parents=True, exist_ok=True)
    lock = (root / ".fetch.lock").open("a")
    try:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("另一个下载或校验任务仍在进行")
        return 2
    print(f"目标 {root} · {len(files)} 个文件 · {sum(f['bytes'] for f in files) / 1e9:.2f} GB")
    fetch = Fetch(root, files, args)
    try:
        fetch.run()
    except (Exception, KeyboardInterrupt) as exc:
        fetch.report("暂停", str(exc)[:220], True)
        return 1
    finally:
        lock.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
