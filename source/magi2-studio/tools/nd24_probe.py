"""No downloads or model weights. Explicit CUDA smoke test of pinned ND Preview primitives.
CPU checks numerical contracts only. --device cuda runs actual GPU kernels on the chosen host.
"""
from __future__ import annotations
import argparse,contextlib,hashlib,importlib.util,json,logging,math,os,statistics,sys,time
from pathlib import Path

def require(condition,reason):
    if not condition:raise ValueError(reason)

def bench(torch,device,fn,reps=5):
    def sync():
        if device.type=='cuda':torch.cuda.synchronize(device)
    sync()
    start=time.perf_counter();out=fn();sync()
    cold=time.perf_counter()-start
    if out is None:return None,dict(available=False)
    times=[]
    for i in range(reps):
        sync()
        start=time.perf_counter()
        out=fn()
        sync()
        times.append((time.perf_counter()-start)*1000)
    return out,dict(available=True,first_ms=round(cold*1000,3),warm_median_ms=round(statistics.median(times),3))

def rel(torch,a,b):
    require(torch.isfinite(a).all().item() and torch.isfinite(b).all().item(),'nonfinite')
    return float((a.float()-b.float()).norm()/b.float().norm().clamp_min(1e-12))

def qwen_one(torch,device,nd):
    spec=importlib.util.spec_from_file_location('_probe_qwen',nd/'nvfp4_qwen.py')
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    # Qwen stores the even column in the LOW nibble. Preview expert file is different.
    packed=torch.randint(0,256,(256,512),device=device,dtype=torch.uint8)
    # E4M3FN 0x38 is exactly 1.0. Keep SM86 bytes away from device FP8 arithmetic.
    raw=torch.full((256,64),0x38,device=device,dtype=torch.uint8)
    soft=device.type=='cuda' and torch.cuda.get_device_capability(device)<(8,9)
    if soft:require(hasattr(m,'_nd24_soft_fp8'),'missing-qwen-ampere-patch')
    scales=raw if soft else raw.view(torch.float8_e4m3fn)
    multiplier=torch.tensor([.015625],device=device)
    actual=m._dequantize(packed,scales,multiplier,torch.bfloat16)
    bins=[0,.5,1,1.5,2,3,4,6]
    lut=torch.tensor(bins+[-x for x in bins],device=device)
    r=torch.empty_like(actual)
    r[:,::2]=(lut[(packed&15).long()]*multiplier).bfloat16()
    r[:,1::2]=(lut[(packed>>4).long()]*multiplier).bfloat16()
    require(torch.equal(actual,r),'qwen-codes')
    return {'layout':'low-even','checked':actual.numel(),'exact':True}

def attention(torch,device,n,sage):
    from inference.model import magi2_preview as nd
    h,d=24,128
    q,k,v=[torch.randn((1,h,n,d),device=device,dtype=torch.float32).bfloat16() for _ in range(3)]
    sink=torch.randn((3,h),device=device,dtype=torch.float32)
    scale=d**-.5
    # Evaluate the first 16 rows exactly, keeping memory bounded even on long inputs.
    rows=min(16,n)
    scores=q[:,:,:rows].float()@k.float().transpose(-1,-2)*scale
    scores=torch.cat((scores,sink.t().reshape(1,h,1,3).expand(1,h,rows,3)),dim=-1)
    reference=scores.softmax(-1)[...,:n]@v.float()
    sink_lse=sink.logsumexp(dim=0).view(h,1)
    reports={}
    if device.type=='cpu':
        def pair():
            a,b=torch.ops.aten._scaled_dot_product_flash_attention_for_cpu.default(q,k,v,0.,False,scale=scale)
            return a,b[0]
        fns={'cpu_pair_only':pair}
    else:
        fns={'cudnn_or_efficient':lambda:nd._try_sdpa_with_lse(q,k,v,scale)}
        if hasattr(nd,'_nd24_flash_lse'):
            fns['aten_flash']=lambda:nd._nd24_flash_lse(q,k,v,scale)
        if sage:
            if importlib.util.find_spec('sageattention') is not None:
                fns['sage']=lambda:nd._sage_with_lse(q,k,v,scale)
            else:reports['sage']={'available':False,'reason':'not_installed'}
    for mode,fn in fns.items():
        try:
            out,r=bench(torch,device,fn)
            if out is not None:
                a,lse=out
                got=a[:,:,:rows].float()*torch.sigmoid(lse[:,:rows].float()-sink_lse).view(1,h,rows,1)
                r['relative_l2_with_sink']=rel(torch,got,reference)
                r['within_tolerance']=r['relative_l2_with_sink']<(.075 if mode=='sage' else .01)
            reports[mode]=r
        except (ImportError,NotImplementedError,RuntimeError,TypeError,ValueError) as exc:
            if isinstance(exc,torch.cuda.OutOfMemoryError) or 'cuda error' in str(exc).lower():raise
            reports[mode]={'available':False,'reason':type(exc).__name__}
    return dict(shape=[1,h,n,d],paths=reports,valid_pair=any(rec.get('within_tolerance') for rec in reports.values()))

def moe_reference(torch,x,routing,matrices,experts):
    ids,probs,offsets=routing
    offsets=offsets.cpu().tolist()
    dst=torch.zeros_like(x,dtype=torch.float32)
    for i in range(len(offsets)-1):
        span=slice(offsets[i],offsets[i+1])
        rows=ids[span].long()
        if not len(rows):continue
        head=i//experts
        features=x[:,head].index_select(0,rows).float()
        gate,up,down=[w[i].float() for w in matrices]
        a=(features@gate).clamp_max(7.)
        b=(features@up).clamp(-7.,7.)
        hidden=(a*torch.sigmoid(1.702*a)*(b+1)).to(torch.bfloat16)
        val=((hidden.float()@down)*probs[span,None].float()).to(torch.bfloat16)
        dst[:,head].index_add_(0,rows,val.float())
    return dst.bfloat16()

def moe(torch,device,full):
    from inference.flash_mh_moe import (flash_mh_moe_global_sort as sort,compute_topk_probs_and_indices as route,
                                         flash_mh_moe_fwd as forward)
    from inference.flash_mh_moe.nvfp4 import nvfp4_dequant_reference as ref,nvfp4_dequant_experts as fast
    cuda=device.type=='cuda'
    if full:
        require(cuda,'full-case-cuda-only')
        require(torch.cuda.mem_get_info(device)[0]>(12<<30),'insufficient-free-vram')
    h,e=(12,256) if full else (2,8)
    s=64
    x=torch.randn((s,h,256),device=device).bfloat16()
    top_p,top_i=route(torch.randn((h,s,e),device=device),6,'sigmoid')
    routing=sort(top_p*4.9,top_i,e)
    packed=[]
    for k,o in [(256,1280),(256,1280),(1280,256)]:
        q=torch.randint(0,256,(h*e,k,o//2),device=device,dtype=torch.uint8)
        scale=torch.randint(40,65,(h*e,k//16,o),device=device,dtype=torch.uint8)
        gain=torch.full((h*e,),.0078125,device=device)
        packed.append((q,scale,gain))
        # Compare a real 256x1280-sized expert plane, including subnormals.
        if cuda:
            actual=fast(q[:1],scale[:1],gain[:1])
            wanted=ref(q[:1],scale[:1],gain[:1])
            require(torch.equal(actual,wanted),'expert-nvfp4')
    def unpack(start,end):
        return [(fast if cuda else ref)(q[start:end],sc[start:end],scale[start:end]) for q,sc,scale in packed]
    meta={'heads':h,'experts':e,'ep_size':1,'top_k':6,'packed_bytes':sum(t.nbytes for m in packed for t in m),
          'dequantized_bytes':h*e*3*256*1280*2,'measured_cuda':cuda}
    if cuda:torch.cuda.reset_peak_memory_stats(device)
    def all_at_once():
        matrices=unpack(0,h*e)
        if cuda:return forward(x,*routing,*matrices,deterministic=False)
        return moe_reference(torch,x,routing,matrices,e)
    base,meta['full_bank']=bench(torch,device,all_at_once,2 if cuda else 1)
    if cuda:
        meta['whole_peak_bytes']=torch.cuda.max_memory_allocated(device)
        torch.cuda.reset_peak_memory_stats(device)
    def by_head():
        ids,p,offset=routing
        limits=offset.cpu().tolist()
        y=torch.zeros_like(x)
        for head in range(h):
            lo=head*e;hi=lo+e
            block=slice(limits[lo],limits[hi])
            local=(ids[block],p[block],offset[lo:hi+1]-offset[lo])
            matrices=unpack(lo,hi)
            if cuda:forward(x,*local,*matrices,head_offset=head,num_heads=1,out=y,deterministic=False)
            else:y[:,head:head+1]=moe_reference(torch,x[:,head:head+1],local,matrices,e)
            del matrices
        return y
    grouped,meta['one_head']=bench(torch,device,by_head,2 if cuda else 1)
    meta['second_path_relative_l2']=rel(torch,grouped,base)
    require(meta['second_path_relative_l2']<(.025 if cuda else 1e-7),'moe-one-head-mismatch')
    if cuda:
        meta['head_peak_bytes']=torch.cuda.max_memory_allocated(device)
        from inference.flash_mh_moe.triton import mh_moe_fwd as k
        meta['tile']=getattr(k,'_LOGGED_CONFIG',None)
        if not full:
            reference=moe_reference(torch,x,routing,unpack(0,h*e),e)
            meta['torch_reference_relative_l2']=rel(torch,base,reference)
            require(meta['torch_reference_relative_l2']<.035,'moe-reference-mismatch')
    return meta

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--nd',type=Path,required=True)
    ap.add_argument('--runtime',type=Path,help='Override ND vendor/magi2 with an existing Studio stream_runtime')
    ap.add_argument('--device',choices=('cpu','cuda'),default='cpu')
    ap.add_argument('--tokens',type=int,default=512)
    ap.add_argument('--full-layer',action='store_true')
    ap.add_argument('--sage',action='store_true')
    a=ap.parse_args()
    require(32<=a.tokens<=8192,'bad-sequence')
    require(a.device=='cuda' or not a.full_layer,'full-case-cuda-only')
    nd=a.nd.resolve()
    require((nd/'fork_env.py').is_file(),'missing-nd')
    runtime=a.runtime.resolve() if a.runtime else nd/'vendor/magi2'
    require((runtime/'inference/flash_mh_moe/nvfp4.py').is_file(),'missing-nd-runtime')
    os.environ.update(MAGI2_FORK_DIR=str(runtime),MAGI2_ATTN_BACKEND='sdpa',
                     MAGI2_LAYER_OFFLOAD='1',MAGI2_VERBOSE='1',HF_HUB_OFFLINE='1',
                     TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_IMPLICIT_TOKEN='1',OTEL_SDK_DISABLED='true')
    if a.device=='cpu':os.environ['CUDA_VISIBLE_DEVICES']=''
    import torch
    torch.set_num_threads(1)
    torch.manual_seed(312)
    device=torch.device(a.device)
    if device.type=='cpu':torch.backends.mkldnn.enabled=False
    sys.path.insert(0,str(nd))
    import fork_env
    fork_env.prepare_fork_import()
    output=dict(torch=str(torch.__version__),device=a.device,synthetic_only=True)
    if a.device=='cuda':
        require(torch.cuda.is_available() and torch.cuda.is_bf16_supported(),'bf16-required')
        gpu=torch.cuda.get_device_properties(0)
        if (gpu.major,gpu.minor)<(8,9):
            from inference.flash_mh_moe import nvfp4
            require(hasattr(nvfp4,'_nd24_soft_fp8'),'missing-expert-ampere-patch')
        output['gpu']={'name':gpu.name,'sm':[gpu.major,gpu.minor],'total_bytes':gpu.total_memory,
                       'free_bytes':torch.cuda.mem_get_info()[0]}
    with torch.inference_mode():
        output['qwen']=qwen_one(torch,device,nd)
        output['attention']=attention(torch,device,a.tokens,a.sage)
        output['moe']=moe(torch,device,a.full_layer)
    output['ok']=output['attention']['valid_pair']
    print(json.dumps(output,indent=2,sort_keys=True))
    if not output['ok']:raise SystemExit(2)
if __name__=='__main__':
    try:main()
    except Exception as exc:
        code=str(exc) if type(exc)==ValueError and str(exc).replace('-','').isalnum() else type(exc).__name__
        print(json.dumps({'ok':False,'failure':code}))
        raise SystemExit(1) from None
