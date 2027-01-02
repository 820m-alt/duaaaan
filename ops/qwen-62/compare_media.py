#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2027 820m-alt and contributors
"""Compare two trusted local MP4s by decoding both on one machine with PyAV."""
from pathlib import Path
import argparse
import hashlib
from itertools import zip_longest
import json
import numpy as np
import av


def read_video(file):
    with av.open(str(file)) as src:
        for f in src.decode(video=0):
            yield f.pts * f.time_base, f.to_ndarray(format="rgb24")


def read_audio(file):
    with av.open(str(file)) as src:
        if not src.streams.audio:
            return None
        return np.concatenate([f.to_ndarray() for f in src.decode(audio=0)], axis=-1)


def measure(a,b):
    frames = different = entries = count = total = maximum = square = 0
    ha,hb = hashlib.sha256(),hashlib.sha256()
    for left,right in zip_longest(read_video(a),read_video(b)):
        if left is None or right is None or left[0]!=right[0] or left[1].shape!=right[1].shape:
            raise ValueError("不同帧数、时间或分辨率，停止逐帧比较")
        x,y = left[1],right[1]
        ha.update(x.tobytes())
        hb.update(y.tobytes())
        delta = np.abs(x.astype(np.int32) - y)
        frames += 1
        entries += delta.size
        count += int(np.count_nonzero(delta))
        different += int(np.any(delta))
        total += int(delta.sum())
        square += int(np.square(delta).sum())
        maximum = max(maximum, int(delta.max()))
    if not frames:
        raise ValueError("没有可解码帧")
    data = dict(pyav=av.__version__, rgb="rgb24", frames=frames,
                sha256_rgb_a=ha.hexdigest(), sha256_rgb_b=hb.hexdigest(),
                differing_frames=different, differing_channels=count, channels=entries,
                mean_absolute_error=round(total/entries,8),
                rmse=round((square/entries)**.5,8), max_channel_difference=maximum)
    x,y = read_audio(a),read_audio(b)
    if x is not None and y is not None and x.shape==y.shape and x.dtype==y.dtype:
        data.update(audio_equal=np.array_equal(x,y),audio_format=str(x.dtype),
                    audio_max_absolute_error=float(np.max(np.abs(x.astype(np.float64)-y))))
    return data


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("left",type=Path)
    p.add_argument("right",type=Path)
    args=p.parse_args()
    print(json.dumps(measure(args.left,args.right),indent=2))
