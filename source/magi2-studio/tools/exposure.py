"""Screen for severe near-black or near-white output. This never scores aesthetics."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


class Exposure:
    """Streaming statistics over full-size 8-bit gray frames, independent of resizing."""

    def __init__(self):
        self.pixels = self.frames = self.total = self.low = self.high = 0
        self.minimum = self.maximum = None

    def add(self, frame):
        self.count(frame.size, int(frame.sum()), int((frame < 16).sum()), int((frame > 239).sum()))

    def count(self, pixels, total, low, high):
        if not (pixels > 0 and 0 <= total <= 255 * pixels and min(low, high) >= 0 and low + high <= pixels):
            raise ValueError("Invalid frame statistics")
        self.frames += 1
        self.pixels += pixels
        self.total += total
        self.low += low
        self.high += high
        level = total / pixels
        self.minimum = level if self.minimum is None else min(level, self.minimum)
        self.maximum = level if self.maximum is None else max(level, self.maximum)

    def result(self):
        if not self.frames:
            raise ValueError("No decoded video frames")
        low, high = self.low / self.pixels, self.high / self.pixels
        mean = self.total / self.pixels
        flag = None
        if low >= 0.95 and mean <= 8:
            flag = "near_black"
        elif high >= 0.95 and mean >= 247:
            flag = "near_white"
        return {
            "method": "pyav-full-gray8-v1",
            "frames": self.frames,
            "mean_gray": round(mean, 6),
            "min_frame_mean": round(self.minimum, 6),
            "max_frame_mean": round(self.maximum, 6),
            "fraction_below_16": round(low, 8),
            "fraction_above_239": round(high, 8),
            "review_flag": flag,
        }


def inspect(path):
    import av

    exposure = Exposure()
    with av.open(str(path)) as clip:
        for frame in clip.decode(video=0):
            exposure.add(frame.to_ndarray(format="gray"))
    with path.open("rb") as fp:
        digest = hashlib.file_digest(fp, "sha256").hexdigest()
    return {"sha256": digest, "pyav": av.__version__, **exposure.result()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path, help="Trusted local MP4")
    args = parser.parse_args()
    if args.video.suffix.lower() != ".mp4" or not args.video.is_file():
        parser.error("Use an existing local MP4")
    data = inspect(args.video.resolve())
    print(json.dumps(data, indent=2))
    return int(bool(data["review_flag"]))


if __name__ == "__main__":
    raise SystemExit(main())
