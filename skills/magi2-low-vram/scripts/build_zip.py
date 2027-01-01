#!/usr/bin/env python3
"""Build the independent skill from a checkout, using only Python's standard library."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile, ZipInfo

import preflight

SKILL = Path(__file__).resolve().parents[1]
STUDIO = SKILL.parent.parent / "source/magi2-studio"
FILES = ("SKILL.md", "LICENSE", "agents/openai.yaml", "scripts/preflight.py", "tests/test_preflight.py")


def collect():
    files = {}
    for name in FILES:
        path = SKILL / name
        if not path.is_file() or path.resolve() != path:
            raise ValueError(f"Missing or linked skill file: {name}")
        files[name] = path.read_bytes()
    # Never glob an installation. Embedded adapters, local state and model files stay out.
    for name in sorted(set(preflight.MANIFESTS.values()) | {"adapter.json"}):
        path = STUDIO / "resources" / name
        if not path.is_file() or path.resolve() != path:
            raise ValueError(f"Missing or linked Studio manifest: {name}")
        data = preflight.read_json(path)
        if name == "adapter.json":
            preflight.validate([data])
            if not preflight.valid_path(data.get("file")):
                raise ValueError("Invalid adapter file")
        else:
            preflight.validate(data)
        files["resources/" + name] = path.read_bytes()
    return files


def build(out: Path):
    files = collect()
    out.parent.mkdir(parents=True, exist_ok=True)
    # Avoid zlib and host-specific timestamps, permission bits or directory entries.
    with ZipFile(out, "x", compression=ZIP_STORED) as archive:
        for name, content in sorted(files.items()):
            item = ZipInfo("magi2-low-vram/" + name, date_time=(1980, 1, 1, 0, 0, 0))
            item.create_system = 3
            item.external_attr = (0o100755 if name == "scripts/preflight.py" else 0o100644) << 16
            archive.writestr(item, content)
    return hashlib.sha256(out.read_bytes()).hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="new release ZIP file")
    args = parser.parse_args()
    try:
        digest = build(args.out)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"{digest}  {args.out.name}")
