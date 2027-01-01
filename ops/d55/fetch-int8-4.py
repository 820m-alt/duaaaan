import os,json,sys,fcntl,shutil
from types import SimpleNamespace
from pathlib import Path
os.environ['MAGI_EDITION']='pro'
sys.path.insert(0,'/root/magi2-studio')
from tools.models import Fetch,match
records=json.loads('[{"repo":"appmana/MAGI-2-preview-int8","revision":"14bd09837669a3921cb4c7d530ab5c20085d4097","bytes":42164140185,"file":"diffusion_models/magi2_preview_int8_convrot-00001-of-00003.safetensors","path":"diffusion_models/magi2_preview_int8_convrot-00001-of-00003.safetensors","sha256":"d3fd3bb9bee574e93b6d6647eb25884c5c6a1c8908a190063602998ffa3f9965","refiner":false},{"repo":"appmana/MAGI-2-preview-int8","revision":"14bd09837669a3921cb4c7d530ab5c20085d4097","bytes":42145020019,"file":"diffusion_models/magi2_preview_int8_convrot-00002-of-00003.safetensors","path":"diffusion_models/magi2_preview_int8_convrot-00002-of-00003.safetensors","sha256":"9d6f0df1bc30ca6a78c38e86cd45c01695779515a65d212d8d41153d12a64382","refiner":false},{"repo":"appmana/MAGI-2-preview-int8","revision":"14bd09837669a3921cb4c7d530ab5c20085d4097","bytes":31239344872,"file":"diffusion_models/magi2_preview_int8_convrot-00003-of-00003.safetensors","path":"diffusion_models/magi2_preview_int8_convrot-00003-of-00003.safetensors","sha256":"06109b39f81de428e4c1cdd95e898a36eaa48e53812af1b8b64e4a5422a65565","refiner":false},{"repo":"appmana/Qwen3.5-27B-int8","revision":"a266f9737edfef5faf6bcac207b5ae3a27406ec9","bytes":27929049739,"file":"text_encoders/qwen3.5_27b_int8_convrot.safetensors","path":"text_encoders/qwen3.5_27b_int8_convrot.safetensors","sha256":"0033628f544976be801a6bb4425de7b32677e46f63acd74792523d49655647a8","refiner":false}]')
base=Path('/root/autodl-tmp/INT8-shards')
base.mkdir(exist_ok=True)
assert shutil.disk_usage(base).total>=150*1024**3
assert sum(r['bytes'] for r in records)==143477554815
args=SimpleNamespace(verify=False,reuse=[],retries=22,source='cn',workers=8)
with (base/'.fetch.lock').open('a') as f:
 fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
 Fetch(base,records,args).run()
assert all(match(base/r['path'],r) for r in records)
print('4_VERIFIED')
