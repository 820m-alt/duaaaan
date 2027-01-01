"""Assemble just the project-owned, verified download groups on the data drive."""
from pathlib import Path
import argparse,fcntl,os,json

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("what",choices=("support","lite","check"))
    what=ap.parse_args().what
    home=Path("/root/autodl-tmp/magi2")
    src=Path("/root/magi2-studio/resources")
    pro=home/"models"; extra=home/"lite/models"
    pro_files=json.loads((src/"models.json").read_text())
    lite_files=json.loads((src/"models-lite.json").read_text())
    def verify(root,rec):
        path=root/rec["path"]
        if not path.is_file() or path.is_symlink():raise ValueError(f"missing or symlink {rec['path']}")
        if path.stat().st_size!=rec["bytes"]:raise ValueError(f"size mismatch {rec['path']}")
        marker=path.with_name(path.name+".ok")
        if not marker.exists() or json.loads(marker.read_text())!=[rec["sha256"],path.stat().st_mtime_ns]:
            raise ValueError(f"file or marker changed {rec['path']}")
        return path
    def lock(root):
        fp=(root/".fetch.lock").open("r")
        fcntl.flock(fp,fcntl.LOCK_EX|fcntl.LOCK_NB)
        assert json.loads((root/".progress.json").read_text())['stage']=="完成"
        return fp
    if what=="support":
        group=home/"support"
        fp=lock(group)
        for f in pro_files:
            if f['path'].startswith('diffusion_models/'):continue
            verify(group if (group/f['path']).exists() else pro,f)
        for name in ("magi2","vae"):
            old=group/name;new=pro/name
            if old.is_dir() and not new.exists():
                old.rename(new)
            elif new.is_dir() and not old.exists():
                pass
            else:raise RuntimeError(f"conflicting dirs {old} {new}")
        for f in pro_files:
            if not f['path'].startswith('diffusion_models/'):verify(pro,f)
        print('SUPPORT_READY',sum(1 for f in pro_files if not f['path'].startswith('diffusion_models/')))
        fp.close()
        return
    holders=[lock(pro),lock(extra)]
    for f in pro_files:verify(pro,f)
    by_digest={f['sha256']:f for f in pro_files}
    linked=0
    for f in lite_files:
        if what=="lite" and f['sha256'] in by_digest:
            old=verify(pro,by_digest[f['sha256']]);new=extra/f['path']
            new.parent.mkdir(parents=True,exist_ok=True)
            if not new.exists():os.link(old,new)
            if not os.path.samefile(old,new):raise ValueError("different existing target")
            m=new.with_name(new.name+'.ok')
            if not m.exists():m.write_text(json.dumps([f['sha256'],new.stat().st_mtime_ns])+'\n')
            linked+=f['bytes']
        verify(extra,f)
    print('ALIGNED',len(pro_files),len(lite_files),'saved bytes',linked)
    for fp in holders:fp.close()
if __name__=='__main__':main()
