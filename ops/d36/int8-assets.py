import os,sys,json,pathlib,fcntl,shutil
from types import SimpleNamespace
D=pathlib.Path('/root/autodl-tmp/magi2')
P=pathlib.Path('/root/magi2-studio')
os.environ['MAGI_EDITION']='pro'
sys.path.insert(0,str(P))
from tools.models import FILES,Fetch,match,atomic
shared={r["sha256"]:r for r in FILES}
rows=json.loads((D/"staging/models-int8.json").read_text())
assert sum(r['bytes'] for r in rows)==158376365402
root=D/"int8/models"
assert shutil.disk_usage(D).total>330_000_000_000
for r in rows:
 if r["sha256"] in shared:
  prev=shared[r["sha256"]]; src=D/'models'/prev['path'];dest=root/r['path']
  assert match(src,prev)
  dest.parent.mkdir(exist_ok=True,parents=True)
  if not dest.exists():os.link(src,dest)
  assert src.samefile(dest)
  atomic(dest.with_name(dest.name+'.ok'),[r['sha256'],dest.stat().st_mtime_ns])
aux=[r for r in rows if r['bytes']<=10_000_000_000]
from_peer=[r for r in rows if r not in aux]
assert sum(r['bytes'] for r in from_peer)==143477554815
inputs=[r for r in aux if r['sha256'] not in shared]
inputs.sort(key=lambda r:(r['tier']!='text',r['bytes']))
print('INT8',len(inputs),'new files',sum(r['bytes'] for r in inputs),'bytes',flush=True)
args=SimpleNamespace(reuse=[],verify=False,workers=int(os.getenv("WORKERS","4")),retries=20,source="cn")
with (root/".fetch.lock").open("a") as fp:
 fcntl.flock(fp.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
 Fetch(root,inputs,args).run()
assert all(match(root/r['path'],r) for r in aux)
print("INT8_AUX_READY")
