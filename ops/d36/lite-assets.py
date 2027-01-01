import os,sys,json,pathlib,fcntl
from types import SimpleNamespace
D=pathlib.Path('/root/autodl-tmp/magi2')
P=pathlib.Path('/root/magi2-studio')
os.environ['MAGI_EDITION']='lite'
sys.path.insert(0,str(P))
from tools.models import FILES,Fetch
shared={f['sha256'] for f in json.loads((P/'resources/models.json').read_text())}
part=[f for f in FILES if f['sha256'] not in shared]
assert len(part)==2 and sum(i['bytes'] for i in part)==17654990848
root=D/'lite/models'
print('Preparing Lite only:',[i['path'] for i in part],flush=True)
args=SimpleNamespace(reuse=[],verify=False,workers=int(os.getenv("LITE_WORKERS","7")),retries=20,source='cn')
with (root/'.fetch.lock').open('a') as fp:
    fcntl.flock(fp.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
    Fetch(root,part,args).run()
print('LITE_EXTRAS_VERIFIED',flush=True)
