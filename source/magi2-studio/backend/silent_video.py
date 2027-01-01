"""On-demand, video-only remux of a completed Studio H.264 task."""

from __future__ import annotations

import errno
import os
import re
import shutil
import stat
import tempfile
import threading
from contextlib import ExitStack, contextmanager

from fastapi import HTTPException

MAX_BYTES = 256 * 1024**2
SLOT = threading.BoundedSemaphore(1)


class _LimitedOutput:
    """A seekable MP4 sink with a hard file-size limit, including the final trailer."""

    def __init__(self, stream):
        self.stream = stream

    def tell(self):
        return self.stream.tell()

    def seek(self, offset, whence=0):
        return self.stream.seek(offset, whence)

    def write(self, data):
        if self.tell() + len(data) > MAX_BYTES:
            raise OSError(errno.EFBIG, "silent export limit")
        return self.stream.write(data)


def _remux(source, target):
    import av

    options = {"enable_drefs": "0", "use_absolute_path": "0", "protocol_whitelist": "file"}
    with av.open(source, "r", format="mp4", options=options) as movie:
        if len(movie.streams.video) != 1 or movie.streams.video[0].codec_context.name != "h264":
            raise ValueError("expected one H.264 stream")
        video = movie.streams.video[0]
        options = {"avoid_negative_ts": "disabled", "fflags": "+bitexact"}
        with av.open(_LimitedOutput(target), "w", format="mp4", options=options) as out:
            track = out.add_stream_from_template(video)
            track.time_base = video.time_base
            out.metadata.clear()
            track.metadata.clear()
            count = 0
            for packet in movie.demux(video):
                if not packet.size:
                    continue
                if packet.pts is None or packet.dts is None:
                    raise ValueError("missing timestamps")
                packet.stream = track
                out.mux(packet)
                count += 1
            if not count or (video.frames and count != video.frames):
                raise ValueError("incomplete video")
    target.flush()


@contextmanager
def _source(root, job):
    name = job["media"].get("filename", "")
    jid = job["id"]
    if not re.fullmatch("[0-9a-f]{32}", jid) or not re.fullmatch(jid + r"_[0-9]{5,12}_\.mp4", name):
        raise HTTPException(410, "任务影片名称无效")
    with ExitStack() as stack:
        try:
            flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
            base = os.open(root, flags)
            stack.callback(os.close, base)
            folder = os.open("Studio", flags, dir_fd=base)
            stack.callback(os.close, folder)
            fd = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=folder)
            stack.callback(os.close, fd)
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or not info.st_size:
                raise HTTPException(410, "任务影片不可用")
            if info.st_size != job["media"].get("bytes", info.st_size):
                raise HTTPException(410, "影片已发生变化")
            if info.st_size > MAX_BYTES:
                raise HTTPException(413, "无声导出仅支持不超过 256 MiB 的影片")
            source = stack.enter_context(os.fdopen(fd, "rb", closefd=False))
        except OSError as exc:
            raise HTTPException(410, "原影片不可用") from exc
        yield source, info.st_size


@contextmanager
def export(output, state, job):
    if job["kind"] != "generation" or job["status"] != "done" or not job.get("media"):
        raise HTTPException(404, "仅支持已完成的生成任务")
    if not SLOT.acquire(blocking=False):
        raise HTTPException(429, "已有无声影片正在导出，请稍后再试")
    with ExitStack() as cleanup:
        cleanup.callback(SLOT.release)
        try:
            with _source(output, job) as (source, size):
                if state.resolve() != state or shutil.disk_usage(state).free < size + 16 * 1024**2:
                    raise HTTPException(507, "请检查工作区临时空间")
                # This is unlinked at creation on Linux. The descriptor stays open until send finishes.
                target = cleanup.enter_context(tempfile.TemporaryFile(dir=state, mode="w+b"))
                _remux(source, target)
                total = os.fstat(target.fileno()).st_size
                if not 0 < total <= MAX_BYTES:
                    raise ValueError("invalid export size")
        except ImportError as exc:
            raise HTTPException(503, "当前环境缺少 PyAV，请使用原片下载") from exc
        except OSError as exc:
            if exc.errno in (errno.ENOSPC, errno.EFBIG, errno.EDQUOT):
                raise HTTPException(507, "临时文件空间不足或超出导出上限") from exc
            raise HTTPException(422, "无法读取或封装原片") from exc
        except (ValueError, RuntimeError, OverflowError) as exc:
            raise HTTPException(422, "无声导出需要完整的 H.264 MP4 影片") from exc
        yield target, total
