"""Opt-in packaging of one inspected example from the built-in assets."""

import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

if __package__:
    from .exposure import inspect
else:
    from exposure import inspect

ROOT = Path(__file__).resolve().parents[1]
HOME = Path(os.getenv("MAGI_HOME", "/root/autodl-tmp/magi2"))


def publish_sample(report_dir):
    stats = json.loads((report_dir / "report.json").read_text())
    inputs = stats["params"]
    if inputs.get("image") not in (None, "snowline.png", "boat.png", "tea.png"):
        raise ValueError("Only built-in images may be included")
    if stats["edition"] not in ("lite", "pro", "stream", "int8", "fitq","24g"):
        raise ValueError("Unknown edition")
    if stats.get("storage_mode") == "int4-g16":
        raise ValueError("INT4 experimental media must not be advertised as native INT8")
    jid = (report_dir / "task.id").read_text().strip()
    if len(jid) != 32 or not jid.isalnum():
        raise ValueError("Bad task identifier")
    files = list((HOME / "output/Studio").glob(jid + "_*.mp4"))
    if len(files) != 1:
        raise ValueError("Expected exactly one task video")
    meta = stats["media"]
    if meta["audio_peak"] <= 0.00001 or meta["avg_adjacent_diff"] < 0.02 or meta["avg_frame_stddev"] < 1:
        raise ValueError("No evidence of audible moving content")
    with files[0].open("rb") as fp:
        if hashlib.file_digest(fp, "sha256").hexdigest() != meta["sha256"]:
            raise ValueError("Media changed after it was measured")
    exposure = inspect(files[0])
    if exposure["sha256"] != meta["sha256"] or exposure["review_flag"]:
        raise ValueError("Check the source and exposure before using this clip as an example")
    target = ROOT / "resources/samples" / stats["edition"]
    target.mkdir(parents=True, exist_ok=True)
    slug = (inputs.get("image") or "text").split(".")[0]
    if (target / (slug + ".mp4")).exists():
        raise FileExistsError("Sample already packaged")
    shutil.copyfile(files[0], target / (slug + ".mp4"))
    (target / (slug + ".json")).write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n")
    print("Included", slug, stats["media"]["sha256"])


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Pass one reviewed benchmark directory")
    publish_sample(Path(sys.argv[1]))
