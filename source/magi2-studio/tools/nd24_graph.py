"""Create new 8-NFE / Original 16 toggle workflows from the known Lite example pairs."""
from __future__ import annotations
import argparse,copy,json,os,tempfile
from pathlib import Path
from studio_nd24_route import NAME,FAST,OPTIONS

def adapt(graph,ui,mode=FAST):
    if mode not in OPTIONS.values():raise ValueError('Unsupported mode')
    g=copy.deepcopy(graph);canvas=copy.deepcopy(ui)
    for k,expected in {'1':'UNETLoader','2':'MAGI2TextEncode','3':'MAGI2TextEncode','4':'EmptyMAGI2Latent',
         '5':'MAGI2Guider','6':'MAGI2Sigmas','7':'MAGI2SamplerUniPC','9':'SamplerCustomAdvanced','14':'SaveVideo'}.items():
        if g.get(k,{}).get('class_type')!=expected:
            raise ValueError('Expected the ND Lite example workflow')
    if g['1']['inputs']['unet_name']!='magi2_preview_nvfp4_comfy.safetensors':
        raise ValueError('Requires Preview NVFP4 Comfy checkpoint')
    prev=g['5']['inputs']
    if prev.get('cfg_rescale',0)!=0 or prev['model']!=['1',0] or prev['positive']!=['2',0] or prev['negative']!=['3',0]:
        raise ValueError('Unexpected guidance connections')
    vc,ac=prev['video_cfg'],prev['audio_cfg']
    g['5']={'class_type':NAME,'inputs':dict(model=['1',0],positive=['2',0],negative=['3',0],
          mode=mode,original_video_cfg=vc,original_audio_cfg=ac)}
    g['9']['inputs'].update(guider=['5',0],sampler=['5',1],sigmas=['5',2])
    del g['6']
    if '20' not in g:del g['7']
    g['14']['inputs']['filename_prefix']='ND24/'+g['14']['inputs']['filename_prefix'].split('/')[-1]
    nodes={str(n['id']):n for n in canvas['nodes'] if str(n['id']) in g}
    if set(nodes)!=set(g):raise ValueError('API and UI do not describe the same template')
    node=nodes['5']
    node.update(type=NAME,title='采样模式 · 蒸馏 8 次 / 原始 16–100 步',size=[427,232],
      pos=[1008,385 if '7' not in nodes else 934],
      inputs=[{'name':k,'type':v} for k,v in [('model','MODEL'),('positive','CONDITIONING'),('negative','CONDITIONING')]],
      outputs=[{'name':k,'type':v,'slot_index':i} for i,(k,v) in enumerate([
          ('guider','GUIDER'),('sampler','SAMPLER'),('sigmas','SIGMAS')])],
      widgets_values=[mode,vc,ac],properties={'Node name for S&R':NAME})
    nodes['14']['widgets_values'][0]=g['14']['inputs']['filename_prefix']
    for row in nodes.values():
        for port in row.get('inputs',[]):port['link']=None
        for port in row.get('outputs',[]):port['links']=None
    links=[]
    for dst,obj in nodes.items():
        for slot,inp in enumerate(obj.get('inputs',[])):
            link=g[dst]['inputs'].get(inp['name'])
            if not isinstance(link,list):continue
            src,idx=link
            out=nodes[src]['outputs'][idx]
            if out['type']!=inp['type'] and '*' not in [out['type'],inp['type']]:raise ValueError('Mismatched socket')
            n=len(links)+1
            if out['links'] is None:out['links']=[]
            out['links'].append(n)
            inp['link']=n
            links.append([n,int(src),idx,int(dst),slot,inp['type'] if out['type']=='*' else out['type']])
    canvas.update(nodes=list(nodes.values()),links=links,last_link_id=len(links),last_node_id=max(map(int,nodes)))
    canvas.setdefault('extra',{}).setdefault('studio',{}).update(
        edition='24g',changes='Dual-mode lazy negative prompt loader and isolated output prefix')
    return g,canvas

def examples(directory,destination):
    directory=Path(directory)
    destination=Path(destination).absolute()
    if destination.exists() or destination.is_symlink():raise FileExistsError('Use a fresh destination')
    with tempfile.TemporaryDirectory(dir=destination.parent,prefix='.nd24graphs-') as t:
        folder=Path(t)/'out';folder.mkdir()
        n=0
        for p in sorted(directory.glob('0[1-5]-*.api.json')):
            ui=p.with_name(p.name.replace('.api.json','.ui.json'))
            data=json.loads(p.read_text())
            g,canvas=adapt(data['prompt'],json.loads(ui.read_text()))
            data['prompt']=g
            recipe=p.with_name(p.name.replace('.api.json','.studio.json'))
            spec=json.loads(recipe.read_text())
            spec['request'].update(steps=8,name='24G · '+spec['request']['name'])
            for path,value in [(p,data),(ui,canvas),(recipe,spec)]:
                (folder/path.name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')
            n+=1
        for file in directory.glob('00-environment.*.json'):
            payload=json.loads(file.read_text())
            if "nodes" in payload:payload['extra']['studio']['edition']='24g'
            (folder/file.name).write_text(json.dumps(payload,indent=2,ensure_ascii=False)+'\n')
        if n!=5:raise ValueError('Expected the five Lite example pairs')
        if destination.exists() or destination.is_symlink():raise FileExistsError('Output exists')
        folder.rename(destination)
    print('Five 8-NFE / Original 16 API and canvas pairs written')
if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--lite',type=Path,required=True)
    cli.add_argument('--out',type=Path,required=True)
    a=cli.parse_args()
    examples(a.lite,a.out)
