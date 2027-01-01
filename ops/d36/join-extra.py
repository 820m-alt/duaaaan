"""Join completed, pinned model groups safely. Shared weights use real hardlinks."""
import argparse,json,os,fcntl,sys
from pathlib import Path
from contextlib import ExitStack
p=argparse.ArgumentParser()
p.add_argument('target',choices=('fitq','int8'))
p.add_argument('--incoming',type=Path)
p.add_argument('--rehash',action='store_true')
a=p.parse_args()
d=Path('/root/autodl-tmp/magi2')
P=Path('/root/magi2-studio')
os.environ['MAGI_EDITION']=a.target
sys.path.insert(0,str(P))
from tools.models import FILES,match,check,sha256,atomic
dest=d/a.target/'models'
if a.target=='fitq':
 src=d/'lite/models'
 sources=json.loads((P/'resources/models-lite.json').read_text())
else:
 assert a.incoming and a.incoming.is_dir() and a.incoming.resolve().is_relative_to(d.parent)
 src=a.incoming.resolve()
 sources=[r for r in FILES if r['bytes']>10e9]
 assert len(sources)==4 and sum(r['bytes'] for r in sources)==143477554815
bysha={s['sha256']:s for s in sources}
with ExitStack() as stack:
 for group in (src,dest):
  lock=stack.enter_context((group/'.fetch.lock').open('a'))
  fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
 for r in FILES:
  target=dest/r['path']
  if r['sha256'] in bysha:
   record=bysha[r['sha256']]
   old=src/record['path']
   assert not old.is_symlink() and old.is_file() and old.stat().st_size==record['bytes'],old
   if a.rehash or not match(old,record):
    print('Checking',old.name,flush=True)
    check(old,record)
   assert match(old,record)
   target.parent.mkdir(exist_ok=True,parents=True)
   if not target.exists():os.link(old,target)
   assert old.samefile(target)
   atomic(target.with_name(target.name+'.ok'),[r['sha256'],target.stat().st_mtime_ns])
  assert not target.is_symlink() and match(target,r),target
  print('OK',r['path'],r['bytes'],flush=True)
 print('ALIGNED',a.target,len(FILES),sum(r['bytes'] for r in FILES))
