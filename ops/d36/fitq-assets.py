import os,sys,fcntl,shutil
from pathlib import Path
from types import SimpleNamespace
base=Path("/root/autodl-tmp/magi2")
root=base/"fitq/models"
os.environ["MAGI_EDITION"]="lite"
sys.path.insert(0,"/root/magi2-studio")
from tools.models import Fetch,match
name="magi2_preview_fitq2_ultra.safetensors"
data=dict(repo="IHaBiS/MAGI-2-preview-FITQ",revision="501f73582229c7af2afb81d36cc30b791303a3a2",
 file=name,path="diffusion_models/"+name,sha256="34903b0f1f8b53f36366c6db908089ab45c236ac01181f9dff550f1b70691d23",bytes=35409247244,refiner=False)
args=SimpleNamespace(verify=False,retries=20,workers=int(os.getenv("FITQ_WORKERS","2")),source='cn',reuse=[])
root.mkdir(parents=True,exist_ok=True)
with (root/'.fetch.lock').open('a') as f:
 fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
 Fetch(root,[data],args).run()
assert match(root/data['path'],data)
print("FITQ_PREVIEW_READY")
