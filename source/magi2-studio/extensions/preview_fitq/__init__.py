"""ComfyUI entry point for a single, pinned MAGI-2 Preview checkpoint."""
import os
import logging
import torch
from .bridge import FILENAME, PreviewFITQLoader

def _apply_test_cap():
    requested=os.getenv("FITQ_LIMIT_GIB")
    if os.getenv("MAGI_EDITION")!="fitq" or not requested or not torch.cuda.is_available():
        return
    total=torch.cuda.get_device_properties(0).total_memory
    fraction=min(1.0,float(requested)*2**30/total)
    if not 0 < fraction <= 1:
        raise ValueError("invalid FITQ_LIMIT_GIB")
    torch.cuda.set_per_process_memory_fraction(fraction,0)
    logging.warning("Studio FITQ PyTorch allocator cap %.2f GiB, other allocations are separate",total*fraction/2**30)

_apply_test_cap()

NODE_CLASS_MAPPINGS = {"PreviewFITQLoader": PreviewFITQLoader}
NODE_DISPLAY_NAME_MAPPINGS = {"PreviewFITQLoader": "MAGI-2 Preview · FITQ Ultra"}
__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]
