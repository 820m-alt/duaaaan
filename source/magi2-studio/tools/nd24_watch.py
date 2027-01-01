"""Local Linux status sampler for a single Comfy process. No prompts or credentials.
Use a known PID and a bounded number of snapshots. No cloud APIs, no process control.
"""
from __future__ import annotations
import argparse,json,os,re,shutil,subprocess,time
from pathlib import Path

def read_int(path):
    try:
        val=path.read_text().strip()
        return int(val) if val.isdecimal() else None
    except OSError:return None

def counters(path,names,kib=False):
    result={}
    try:lines=path.read_text().splitlines()
    except OSError:return result
    for line in lines:
        fields=line.split()
        if len(fields)<2:continue
        key=fields[0].rstrip(':')
        if key in names and fields[1].isdecimal():result[key]=int(fields[1])*(1024 if kib else 1)
    return result

def group_root(proc):
    prefix=Path('/sys/fs/cgroup')
    try:rows=(proc/'cgroup').read_text().splitlines()
    except OSError:rows=[]
    for row in rows:
        fields=row.split(':',2)
        if len(fields)!=3:continue
        if fields[0]=='0' and fields[1]=='':
            base=(prefix/fields[2].lstrip('/')).resolve()
            if base.is_relative_to(prefix) and (base/'memory.current').is_file():return base,2
        if 'memory' in fields[1].split(','):
            base=(prefix/'memory'/fields[2].lstrip('/')).resolve()
            if base.is_relative_to(prefix) and (base/'memory.usage_in_bytes').is_file():return base,1
    if (prefix/'memory.current').is_file():return prefix,2
    return prefix/'memory',1

def host(proc):
    d={}
    d.update(counters(Path('/proc/meminfo'),{'MemAvailable','MemTotal'},True))
    base,ver=group_root(proc)
    d['cgroup_version']=ver
    if ver==2:
        d['cgroup_limit']=read_int(base/'memory.max')
        d['cgroup_used']=read_int(base/'memory.current')
        d.update(counters(base/'memory.events',{'oom_kill','oom','high','max'}))
        d.update(counters(base/'memory.stat',{'anon','file','file_mapped','unevictable','pgmajfault','workingset_refault_file','inactive_file'}))
    else:
        cap=read_int(base/'memory.limit_in_bytes')
        d['cgroup_limit']=cap if cap is not None and cap<2**60 else None
        d['cgroup_used']=read_int(base/'memory.usage_in_bytes')
        d['cgroup_failcnt']=read_int(base/'memory.failcnt')
        d.update(counters(base/'memory.stat',{'rss','cache','mapped_file','pgmajfault','inactive_file'}))
    limits=[v for v in (d.get('MemTotal'),d.get('cgroup_limit')) if isinstance(v,int)]
    d['effective_limit_estimate']=min(limits) if limits else None
    return d

def gpu(index):
    exe=shutil.which('nvidia-smi')
    if not exe:return {}
    try:
        cmd=[exe,'-i',str(index),'--query-gpu=memory.total,memory.used,memory.free,utilization.gpu',
             '--format=csv,noheader,nounits']
        result=subprocess.run(cmd,capture_output=True,text=True,timeout=8,check=True).stdout
        vals=[int(v.strip()) for v in result.splitlines()[0].split(',')]
        if len(vals)!=4:return {}
        return dict(gpu_total=vals[0]<<20,gpu_used=vals[1]<<20,gpu_free=vals[2]<<20,gpu_util_pct=vals[3])
    except (ValueError,IndexError,subprocess.SubprocessError,OSError):return {}

def snapshot(pid,device=None):
    proc=Path('/proc')/str(pid)
    if not proc.is_dir():raise ProcessLookupError
    d=host(proc)
    d.update(counters(proc/'status',{'VmRSS','VmHWM','RssAnon','RssFile','VmLck','VmPin'},True))
    if 'VmRSS' not in d:raise ProcessLookupError
    d.update(counters(proc/'io',{'read_bytes','write_bytes'}))
    if device is not None:d.update(gpu(device))
    return d

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--pid',type=int,default=os.getpid())
    p.add_argument('--gpu',type=int,default=None,help='Optional nvidia-smi GPU index, no CUDA context')
    p.add_argument('--interval',type=float,default=5.)
    p.add_argument('--count',type=int,default=1)
    a=p.parse_args()
    if not 1<=a.count<=2880 or not 1<=a.interval<=3600 or a.pid<1:
        raise SystemExit('Invalid count, interval or PID')
    if a.gpu is not None and not 0<=a.gpu<=255:raise SystemExit('Invalid GPU index')
    start=time.monotonic()
    first=prev=None
    for i in range(a.count):
        if i:time.sleep(a.interval)
        try:row=snapshot(a.pid,a.gpu)
        except ProcessLookupError:
            print(json.dumps({'state':'process-ended-or-hidden','sample':i}),flush=True)
            return
        if first is None:first=row
        row['elapsed_s']=round(time.monotonic()-start,3)
        for key in ('oom_kill','oom','pgmajfault','workingset_refault_file','read_bytes','write_bytes','cgroup_failcnt'):
            if row.get(key) is not None and first.get(key) is not None:
                row['delta_'+key]=row[key]-first[key]
                if prev is not None and key=='read_bytes' and 'read_bytes' in prev:
                    row['read_MB_s']=round((row[key]-prev[key])/max(.001,row['elapsed_s']-prev['elapsed_s'])/1e6,2)
        print(json.dumps(row,sort_keys=True),flush=True)
        prev=row
if __name__=='__main__':main()
