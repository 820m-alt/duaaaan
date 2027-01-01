"""Generate an isolated, provenance-checked ND 24 GiB staging tree.
Never edits the upstream checkout, existing Studio directories or model weights.
All changes are limited to the pinned 114B Preview inference paths.
"""
from __future__ import annotations
import argparse,hashlib,json,os,shutil,tempfile,textwrap
from pathlib import Path

COMMIT="6e1c64eff17e1cd631332336bbb72b6e6ab1a491"
VENDOR="vendor/magi2/inference/"
QWEN="nvfp4_qwen.py"
NVFP4=VENDOR+"flash_mh_moe/nvfp4.py"
STATES=VENDOR+"model/qwen35.py"
CACHE="magi2_comfy_model.py"
ATTN=VENDOR+"model/magi2_preview.py"
MOVE=VENDOR+"utils/layer_offload.py"
AUDIO=VENDOR+"pipeline/audio_decoder.py"
EXPECTED={
    NVFP4:"74da748afced940c9d7b4e9b2daad31f35ebd4ed6562b9e1b8232774acc9e76e",
    STATES:"b1f7481b865d8cdba58bbf5f96d742fdd50603f743424b9f2acf39e4cc9133fc",
    CACHE:"4b326be91377948e538ec405039df50b893fa6389ebc334ee22a54e913bd4020",
    QWEN:"2d45bc7e3b12c7a7568638a7d7b7ab5e5c1a8fa19ed92bde5f35ff8f47248be2",
    ATTN:"5286bd0e045e46c335e4497af4b290a005b24d6c45f6b09995847b5f54b5b567",
    MOVE:"39aee2d5173d5c2955afa2de4b7088b040b3128e7476f828467ae93c9eea1fe1",
    AUDIO:"72a648a5ebd30d6d0549f47d9c465fcf66222c119b028484c3f861d933a79335",
}
def _once(source,before,after):
    if source.count(before)!=1: raise ValueError("Unexpected upstream structure")
    return source.replace(before,after)

# 256 exact values including subnormals, signed zero, exponent-15 finite
# values through +/−448, and the two NaNs. No device float8 arithmetic.
_LUT_HELPERS="""
from functools import lru_cache as _nd24_lru_cache

@_nd24_lru_cache(maxsize=8)
def _nd24_e4m3_lut(device):
    positive = [i / 512.0 if i < 8 else (8 + (i & 7)) * 2.0 ** ((i >> 3) - 10)
                for i in range(127)] + [float("nan")]
    with torch.inference_mode(False):
        return torch.tensor(positive + [-v for v in positive], dtype=torch.float32, device=device)


def _nd24_soft_fp8(device):
    return device.type == "cuda" and torch.cuda.get_device_capability(device) < (8, 9)

"""

def _ampere(source):
    source=_once(source,'__all__ = [',_LUT_HELPERS+'__all__ = [')
    source=_once(source,'''    out_ptr,
    n_bytes,
    HALF_N: tl.constexpr,''','''    out_ptr,
    n_bytes,
    e4m3_lut_ptr,
    SOFT_E4M3: tl.constexpr,
    HALF_N: tl.constexpr,''')
    source=_once(source,'''    s_hi = tl.load(bs_ptr + bs_offs, mask=mask, other=0.0).to(tl.float32)
    s_lo = tl.load(bs_ptr + bs_offs + 1, mask=mask, other=0.0).to(tl.float32)''','''    if SOFT_E4M3:
        # Studio ND24: Ampere has no fp8e4nv Triton type. Decode only the
        # active tile through a 1 KiB FP32 LUT, never an expanded scale bank.
        hi_code = tl.load(bs_ptr + bs_offs, mask=mask, other=0).to(tl.int32)
        lo_code = tl.load(bs_ptr + bs_offs + 1, mask=mask, other=0).to(tl.int32)
        s_hi = tl.load(e4m3_lut_ptr + hi_code, mask=mask, other=0.0)
        s_lo = tl.load(e4m3_lut_ptr + lo_code, mask=mask, other=0.0)
    else:
        s_hi = tl.load(bs_ptr + bs_offs, mask=mask, other=0.0).to(tl.float32)
        s_lo = tl.load(bs_ptr + bs_offs + 1, mask=mask, other=0.0).to(tl.float32)''')
    source=_once(source,'''    _nvfp4_dequant_kernel[(triton.cdiv(n_bytes, tile),)](
        codes_t,
        bscale_t.view(torch.float8_e4m3fn),
        scale,
        out,
        n_bytes,
        HALF_N=half,''','''    soft_fp8 = _nd24_soft_fp8(codes_t.device)
    _nvfp4_dequant_kernel[(triton.cdiv(n_bytes, tile),)](
        codes_t,
        bscale_t.view(torch.uint8 if soft_fp8 else torch.float8_e4m3fn),
        scale,
        out,
        n_bytes,
        _nd24_e4m3_lut(codes_t.device) if soft_fp8 else scale,
        SOFT_E4M3=soft_fp8,
        HALF_N=half,''')
    return source

def _qwen_compat(source):
    source=_once(source,'class NVFP4Linear(nn.Module):',_LUT_HELPERS+'class NVFP4Linear(nn.Module):')
    source=_once(source,'''        if packed.device != device:
            packed = packed.to(device, non_blocking=True)''','''        if _nd24_soft_fp8(device) and scales.dtype == torch.float8_e4m3fn:
            # Send raw bytes on sm80..sm88, not a Triton/CUDA fp8 tensor.
            scales = scales.view(torch.uint8)
        if packed.device != device:
            packed = packed.to(device, non_blocking=True)''')
    source=_once(source,'    step = max(1, (8 << 20) // max(half_k * 2, 1))','''    soft_fp8 = _nd24_soft_fp8(packed.device) and scales.dtype in (torch.uint8, torch.float8_e4m3fn)
    if soft_fp8:
        scales = scales.view(torch.uint8)
        fp8_table = _nd24_e4m3_lut(packed.device)
    step = max(1, (8 << 20) // max(half_k * 2, 1))''')
    return _once(source,'        block_scale = scales[start:end].to(torch.float32).unsqueeze(-1)','''        if soft_fp8:
            # One index per block of 16, at most 4 MiB of int64 indices per chunk.
            block_scale = fp8_table[scales[start:end].long()].unsqueeze(-1)
        else:
            block_scale = scales[start:end].to(torch.float32).unsqueeze(-1)''')

def _qwen(source):
    source=_qwen_compat(source)
    source=_once(source,"        self._files = {}",'''        self._files = {}
        # Studio ND24: one read-only mapping per safetensors file. The returned
        # CPU tensors keep the underlying storage alive after close().
        self._mapped = {}
        self._mode = os.environ.get("STUDIO_ND_QWEN_MEMORY", "mmap").strip().lower()
        if self._mode not in ("mmap", "plain", "stock"):
            raise ValueError("STUDIO_ND_QWEN_MEMORY must be mmap, plain or stock")
        log.info("[ND24] Qwen host storage=%s", self._mode)''')
    source=_once(source,"        handle = self._files.get(path)",'''        if self._mode == "mmap":
            from safetensors import safe_open
            if path not in self._mapped:
                handles = safe_open(path, framework="pt", device="cpu")
                handles.__enter__()
                self._mapped[path] = handles
            tensor = self._mapped[path].get_tensor(key)
            if tuple(tensor.shape) != tuple(info["shape"]) or tensor.dtype != _ST_DTYPE.get(info["dtype"]):
                raise RuntimeError("Qwen mmap dtype or shape mismatch")
            return tensor
        handle = self._files.get(path)''')
    source=_once(source,"        self._files.clear()",'''        self._files.clear()
        for handle in self._mapped.values():
            handle.__exit__(None, None, None)
        self._mapped.clear()''')
    source=_once(source,"    if tensor.device.type == \"cpu\" and torch.cuda.is_available():",'''    # Comfy's --disable-pinned-memory does not govern this custom pin().
    if os.environ.get("STUDIO_ND_QWEN_MEMORY", "mmap").strip().lower() != "stock":
        return tensor
    if tensor.device.type == "cpu" and torch.cuda.is_available():''')
    source=_once(source,'''        model.to_empty(device="cpu")
        model.to(dtype=torch.bfloat16)''','''        if store._mode == "stock":
            model.to_empty(device="cpu")
            model.to(dtype=torch.bfloat16)
        else:
            # While still on meta, choose the final dtype before allocating.
            model.to(dtype=torch.bfloat16)
            model.to_empty(device="cpu")''')
    return source

def _relocation(source):
    start='def _relocate(module, device, names=None):'
    source=_once(source,start,'''def _relocate(module, device, names=None):
    # Studio ND24: an OOM during the second copy must restore the first one.
    undos = []
    try:
        return _relocate_implemented(module, device, names, undos)
    except BaseException:
        _undo(undos)
        raise


def _relocate_implemented(module, device, names, undos):''')
    source=_once(source,'''    undos = []
    if module is None:
        return undos
    seen = {}''','''    if module is None:
        return undos
    seen = {}''')
    # modules_on() must include the relocation loop in its try/finally.
    seq='    for module in modules:\n        if module is None:'
    lo=source.index(seq)
    hi=source.index('    try:\n        yield\n    finally:',lo)
    old=source[lo:hi]+'    try:\n        yield\n'
    new='    try:\n'+textwrap.indent(source[lo:hi],'    ')+'        yield\n'
    source=_once(source,old,new)
    old='''        _finish_layer(device)
        _undo(undos)'''
    if source.count(old)!=4:raise ValueError("Unexpected relocation guards")
    return source.replace(old,'''        try:
            _finish_layer(device)
        finally:
            _undo(undos)''')

FAST='''
def _nd24_read_pair(result, q):
    if not isinstance(result, (tuple, list)) or len(result) < 2:
        return None
    output, lse = result[:2]
    if (not torch.is_tensor(output) or not torch.is_tensor(lse)
            or tuple(output.shape) != tuple(q.shape) or output.dtype != q.dtype
            or output.device != q.device or lse.device != q.device):
        return None
    lse = _normalize_lse(lse, q.shape[2])
    if tuple(lse.shape) != (q.shape[1], q.shape[2]) or lse.dtype != torch.float32:
        return None
    return output, lse


def _nd24_flash_lse(q, k, v, scale):
    # Optional private ATen entry point. Only for the pinned version and
    # tested layout. A normal SDPA call cannot return the sink's row LSE.
    if (not q.is_cuda or not str(torch.__version__).split("+", 1)[0] == "2.12.1"
            or q.dtype not in (torch.bfloat16, torch.float16)
            or q.ndim != 4 or q.shape[0] != 1 or q.shape[-1] != 128
            or k.shape != q.shape or v.shape != q.shape
            or any(t.dtype != q.dtype or t.device != q.device or t.stride(-1) != 1
                   for t in (q, k, v))):
        return None
    try:
        opt = torch.backends.cuda
        if not opt.is_flash_attention_available() or not opt.flash_sdp_enabled():
            return None
        params = opt.SDPAParams(q, k, v, None, 0.0, False, False)
        if not opt.can_use_flash_attention(params):
            return None
        raw = torch.ops.aten._scaled_dot_product_flash_attention.default(
            q, k, v, 0.0, False, False, scale=scale
        )
        return _nd24_read_pair(raw, q)
    except (RuntimeError, AttributeError, NotImplementedError, TypeError) as exc:
        if isinstance(exc, torch.cuda.OutOfMemoryError) or _poison(exc):
            raise
        return None


def _nd24_default_lse(q, k, v, scale, fn, need_lse, long):
    policy = os.environ.get("STUDIO_ND_ATTN", "stock").strip().lower()
    if policy not in ("single", "flash") or not need_lse:
        return None
    if _COMFY_ATTN.get() is not None or (fn is not None and getattr(fn, "__name__", "") != "attention_pytorch"):
        return None
    if long and _SKIP_LONG_SDPA:
        return None
    if policy == "flash":
        pair = _nd24_flash_lse(q, k, v, scale)
        if pair is not None:
            _note_backend("ND24 single flash attention + LSE")
            return pair
    pair = _try_sdpa_with_lse(q, k, v, scale)
    if pair is not None:
        _note_backend("ND24 single cuDNN or efficient attention + LSE")
    return pair

'''
def _attention(source):
    source=_once(source,'    return 0 < gib <= 20\n','''    # Studio ND24: respect the selected safe recipe even on a real 24 GiB card.
    mode = os.environ.get("STUDIO_ND_SPLIT", "auto").strip().lower()
    if mode == "1":
        return True
    if mode == "auto":
        from inference.utils.vram_budget import profile
        if profile().moe_heads == 1:
            return True
    return 0 < gib <= 20
''')
    anchor='def _fused_heads(q, k, v, scale, need_lse, long):'
    source=_once(source,anchor,FAST+anchor)
    source=_once(source,'''    fn = _preview_attn_fn()
    out = None
    lse = None''','''    fn = _preview_attn_fn()
    # Stock stays default. Never bypass per-model overrides or Sage/CK.
    pair = _nd24_default_lse(q, k, v, scale, fn, need_lse, long)
    if pair is not None:
        return pair
    out = None
    lse = None''')
    return source
def _audio(source):
    return _once(source,'full_state_dict = load_file(weights_path, device=self.device)',
        'full_state_dict = load_file(weights_path, device="cpu")  # Studio ND24, only selected decoder moves')

def _states(source):
    return _once(source,'        outputs = self.text_model(\n','''        # Studio ND24: request just the state at the input of the penultimate
        # decoder layer. Keep the full stock route as default for compatibility.
        import os
        layers = getattr(self.text_model, "layers", None)
        if (os.environ.get("STUDIO_ND_QWEN_STATES", "stock") == "target"
                and self.skip_layer == 2 and layers is not None and len(layers) > 2
                and type(self.text_model).__name__ == "Qwen3_5TextModel"):
            wanted = []
            def capture(module, args, kwargs):
                value = args[0] if args else kwargs.get("hidden_states")
                if torch.is_tensor(value) and not wanted:
                    wanted.append(value.detach().clone())
            handle = layers[-2].register_forward_pre_hook(capture, with_kwargs=True)
            try:
                self.text_model(
                    input_ids=inputs["input_ids"],
                    attention_mask=inputs["attention_mask"],
                    output_hidden_states=False,
                    use_cache=False, return_dict=True,
                )
            finally:
                handle.remove()
            if wanted:
                return wanted[0]
        outputs = self.text_model(
''')

def _cache(source):
    source=_once(source,'        if slot.get("rate_v") is None:',
        '''        if slot.get("rate_v") is None or (slot["norm_a"] > 1e-3 and slot.get("rate_a") is None):''')
    anchor='            cache_cfg = (transformer_options or {}).get("magi2_step_cache")'
    return _once(source,anchor,anchor+'''
            # Studio ND24: threshold 0 must not copy any residuals to CPU.
            if cache_cfg is not None and float(cache_cfg.get("threshold", 0.0)) <= 0:
                cache_cfg = None
            if cache_cfg is None and getattr(self, "_magi2_step_state", None) is not None:
                self._magi2_step_state = None''')

TRANSFORMS={NVFP4:_ampere,STATES:_states,CACHE:_cache,ATTN:_attention,MOVE:_relocation,QWEN:_qwen,AUDIO:_audio}

def render(pack):
    pack=Path(pack)
    result={}
    for name,expected in EXPECTED.items():
        blob=(pack/name).read_bytes()
        if hashlib.sha256(blob).hexdigest()!=expected:raise ValueError('Pinned ND source mismatch for '+name)
        text=TRANSFORMS[name](blob.decode())
        compile(text,name,'exec')
        result[name]=text
    return result

def build(pack,destination):
    """Make a separate install tree containing the custom node and the Stream runtime."""
    pack=Path(pack).resolve()
    dest=Path(destination).absolute()
    if dest.exists() or dest.is_symlink():raise FileExistsError("Choose a fresh ND24 directory")
    if not dest.parent.is_dir() or dest.resolve().is_relative_to(pack):raise ValueError("Use a separate parent")
    texts=render(pack)
    node_name='comfyui-nd-magi2-offload'
    with tempfile.TemporaryDirectory(prefix='.nd24-',dir=dest.parent) as td:
        stage=Path(td)/'staging'
        node=stage/node_name
        shutil.copytree(pack,node,ignore=shutil.ignore_patterns('.git','__pycache__','*.pyc','.venv','*.safetensors','*.pt','*.pth','*.ckpt'))
        for key,value in texts.items():(node/key).write_text(value,encoding='utf-8')
        (stage/'stream_runtime').symlink_to(node_name+'/vendor/magi2',target_is_directory=True)
        info=dict(upstream='neural-dreamer/comfyui-nd-magi2-offload',commit=COMMIT,source_sha256=EXPECTED,
                  modified_sha256={k:hashlib.sha256(v.encode()).hexdigest() for k,v in texts.items()},
                  changes=['sm80..sm88 E4M3FN byte scales for all NVFP4 experts and Qwen','mmap Qwen and optional original pinning','CPU audio staging','rollback partial layer moves',
                           'optional targeted Qwen state capture','inactive cache cleanup and absent audio rate guard',
                           'honor small-card profile on 24 GiB','opt-in single-pass attention with LSE'])
        (node/'STUDIO_CHANGES.json').write_text(json.dumps(info,indent=2)+'\n')
        if dest.exists() or dest.is_symlink():raise FileExistsError('Destination appeared during staging')
        stage.rename(dest)
    return dest/node_name

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--nd',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    build(args.nd,args.out)
    print('Prepared isolated ND24 preview tree. No model or original file modified.')
if __name__=='__main__':main()
