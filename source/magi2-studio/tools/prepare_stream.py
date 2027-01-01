"""Prepare a private copy of the ND fork for the Stream edition.
Keep the Git source intact. Only the audio container staging device changes.
"""

import hashlib
import shutil
import sys
from pathlib import Path


def prepare(pack, root):
    src = pack / "vendor/magi2"
    candidate = src / "inference/pipeline/audio_decoder.py"
    original = candidate.read_text()
    token = "full_state_dict = load_file(weights_path, device=self.device)"
    if original.count(token) != 1:
        raise ValueError("Unexpected upstream audio loader revision")
    vendor = root / "stream_runtime"
    # Controlled derived tree, never edit the original Git checkout or user workflows.
    if not vendor.exists():
        shutil.copytree(src, vendor, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    elif not (vendor / "STUDIO_CHANGES.txt").exists():
        raise ValueError(f"Unmanaged path {vendor}")
    edited = original.replace(
        token,
        """# Studio Stream modification: map the complete container on CPU.
        # Only the extracted decoder moves to the inference device below.
        full_state_dict = load_file(weights_path, device="cpu")""",
    )
    dest = vendor / candidate.relative_to(src)
    dest.write_text(edited)
    (vendor / "STUDIO_CHANGES.txt").write_text(
        "Based on neural-dreamer/comfyui-nd-magi2-offload 6e1c64ef vendor/magi2.\n"
        "Studio Stream routes the full Stable Audio Open file through CPU memory before selecting the audio VAE.\n"
        "Only inference/pipeline/audio_decoder.py changed. Apache-2.0.\n"
        "Upstream SHA-256 " + hashlib.sha256(original.encode()).hexdigest() + "\n"
    )
    compile(edited, str(dest), "exec")
    return vendor


if __name__ == "__main__":
    print(prepare(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()))
