"""Read-only recovery of native SaveVideo files. No history, metadata or token store."""

from __future__ import annotations

import hashlib
import os
import re
import stat
from contextlib import ExitStack, closing
from pathlib import Path

# Only the bundled native output locations. Never walk output/Studio (the task
# archive), user-selected paths, arbitrary subdirectories or symlinks.
FOLDERS = ("PreviewStudio", "PreviewStudio/INT8", "ND24", "PreviewFITQ")
NAME = re.compile(r"[^/\\\x00-\x1f]{1,210}_[0-9]{5,12}_\.mp4")
DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
READ = os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW


def _complete(fd: int, size: int) -> bool:
    """Check MP4 top-level boundaries only. Never decode input or follow media URLs."""
    pos = 0
    found = set()
    for _ in range(32):
        header = os.pread(fd, 16, pos)
        if len(header) < 8:
            return False
        length = int.from_bytes(header[:4], "big")
        kind = header[4:8]
        if not pos and kind != b"ftyp":
            return False
        minimum = 8
        if length == 1:
            minimum = 16
            length = int.from_bytes(header[8:16], "big")
        if length < minimum or pos + length > size:
            return False
        if length > minimum:
            found.add(kind)
        pos += length
        if pos == size:
            return {b"ftyp", b"moov", b"mdat"} <= found
    return False


def _fingerprint(workspace, folder, name, info):
    # Replacing a file invalidates old links. Never expose arbitrary filenames.
    version = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
    value = (workspace, folder, name, version)
    return hashlib.sha256(repr(value).encode()).hexdigest()[:32]


def _files(output: Path, workspace: str, wanted=None):
    for folder in FOLDERS:
        try:
            with ExitStack() as stack:
                directory = os.open(output, DIRECTORY)
                stack.callback(os.close, directory)
                for component in folder.split("/"):
                    directory = os.open(component, DIRECTORY, dir_fd=directory)
                    stack.callback(os.close, directory)
                for item in stack.enter_context(os.scandir(directory)):
                    if not NAME.fullmatch(item.name):
                        continue
                    try:
                        info = item.stat(follow_symlinks=False)
                        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                            continue
                        key = _fingerprint(workspace, folder, item.name, info)
                        if wanted is not None and key != wanted:
                            continue
                        fd = os.open(item.name, READ, dir_fd=directory)
                        try:
                            fresh = os.fstat(fd)
                            if (
                                fresh.st_nlink != 1
                                or not stat.S_ISREG(fresh.st_mode)
                                or key != _fingerprint(workspace, folder, item.name, fresh)
                                or not _complete(fd, fresh.st_size)
                            ):
                                continue
                            yield key, folder, fresh, fd
                        finally:
                            os.close(fd)
                    except OSError:
                        continue  # Removed, inaccessible or replaced during enumeration.
        except OSError:
            continue


def list_files(output: Path, workspace: str, limit: int, offset: int) -> dict:
    rows = [
        {"id": key, "group": folder, "modified": info.st_mtime, "bytes": info.st_size}
        for key, folder, info, _ in _files(output, workspace)
    ]
    rows.sort(key=lambda x: (x["modified"], x["id"]), reverse=True)
    return {"total": len(rows), "items": rows[offset : offset + limit]}


def find_file(output: Path, workspace: str, key: str):
    if re.fullmatch("[0-9a-f]{32}", key):
        with closing(_files(output, workspace, key)) as files:
            for _, _, info, fd in files:
                # Stream the descriptor we checked, never reopen a path after validation.
                return os.fdopen(os.dup(fd), "rb"), info.st_size
    return None


def single_range(values: list[str], size: int) -> tuple[int, int] | None:
    """Return a half-open byte interval, None for a full response, or raise for 416."""
    if not values:
        return None
    if len(values) != 1:
        raise ValueError("multiple Range fields")
    unit, _, spec = values[0].strip().partition("=")
    if unit.lower() != "bytes":
        return None  # Ignore unknown range units.
    match = re.fullmatch(r"([0-9]*)-([0-9]*)", spec.strip())
    if not match or not any(match.groups()):
        raise ValueError("expected one byte range")

    def bounded(value):
        # Very large decimal endpoints are valid. Avoid unbounded integer parsing.
        digits = value.lstrip("0") or "0"
        return size if len(digits) > len(str(size)) else min(int(digits), size)

    left, right = match.groups()
    if left:
        start = bounded(left)
        stop = min(size, bounded(right) + 1) if right else size
    else:
        start, stop = size - bounded(right), size
    if start >= stop:
        raise ValueError("unsatisfiable range")
    return start, stop
