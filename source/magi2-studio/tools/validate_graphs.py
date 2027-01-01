"""CPU-only structural validation with the real ComfyUI validator. Never executes a prompt.
Only the model file list is supplied by the pinned manifest. This is not a GPU test.
"""

import asyncio
import json
import os
import shutil
import sys
import tempfile
import uuid
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
EDITION = os.getenv("MAGI_EDITION", "pro")
COMFY_DIR = Path(os.getenv("COMFY_DIR", "/root/ComfyUI")).resolve()
sys.path[:0] = [str(COMFY_DIR), str(ROOT)]
sys.argv = [str(COMFY_DIR / "main.py"), "--cpu", "--offline", "--disable-dynamic-vram"]
import comfy.options

comfy.options.enable_args_parsing()
import execution
import folder_paths
import nodes

from backend.graph import Job, graph, probe_graph
from tools.models import FILES


async def run():
    with tempfile.TemporaryDirectory(prefix="studio-validate-") as folder:
        folder_paths.set_input_directory(folder)
        folder_paths.set_output_directory(folder)
        image = ROOT / "frontend/dist/snowline.png"
        if not image.exists():
            image = ROOT / "frontend/public/snowline.png"
        shutil.copyfile(image, Path(folder) / "snowline.png")
        if os.getenv("NODE_DIR"):
            custom = Path(folder) / "custom"
            custom.mkdir()
            folder_paths.folder_names_and_paths["custom_nodes"] = ([str(custom)], set())
            node = Path(os.environ["NODE_DIR"]).resolve()
            (custom / node.name).symlink_to(node)
            (custom / "studio_probe.py").symlink_to(ROOT / "tools/studio_probe.py")
            if EDITION in ("stream","24g"):
                (custom / "stream_nodes.py").symlink_to(ROOT / "tools/stream_nodes.py")
            if EDITION=="24g":
                (custom / "studio_nd24_route.py").symlink_to(ROOT/"tools/studio_nd24_route.py")
            if EDITION == "fitq":
                (custom / "preview_fitq").symlink_to(ROOT / "extensions/preview_fitq")
        import server

        folder_paths.set_user_directory(folder)
        from app.assets.manager import default_asset_manager

        server.PromptServer(asyncio.get_running_loop(), default_asset_manager())
        await nodes.init_extra_nodes(init_custom_nodes=True, init_api_nodes=False)
        real = folder_paths.get_filename_list

        def names(group):
            return sorted(
                set(real(group))
                | {f["path"].split("/", 1)[1] for f in FILES if f["path"].startswith(group + "/")}
            )

        graphs = {"probe": probe_graph("dummy", EDITION)}
        for p in ("draft", "standard", "refine"):
            for tall in ("wide", "tall"):
                for image in (None, "snowline.png"):
                    job = Job(prompt="雪林", preset=p, aspect=tall, image=image, steps=8, seed=0)
                    graphs[f"{p}_{tall}_{image or 't2v'}"] = graph(job, "dummy", EDITION)
                    if EDITION=="24g":
                        for count in (16,32,50,100):
                            extra=job.model_copy(update={"steps":count})
                            graphs[f"{p}_{tall}_{image}_{count}"]=graph(extra,"dummy",EDITION)
        with patch.object(folder_paths, "get_filename_list", side_effect=names):
            for case, g in graphs.items():
                ok, err, _, details = await execution.validate_prompt(str(uuid.uuid4()), g, None)
                if not ok or details:
                    raise RuntimeError(
                        json.dumps([case, err, details], ensure_ascii=False, default=str)[:1400]
                    )
            print(
                f"VALID {EDITION} {len(graphs)} graphs · real validator + virtual file list · no inference"
            )


if __name__ == "__main__":
    asyncio.run(run())
