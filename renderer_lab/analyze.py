"""Check that all runs drew the same scene before reporting numerical results."""
import argparse
import csv
import json
import shutil
import statistics
from pathlib import Path
import numpy as np
from PySide6.QtGui import QImage

HERE=Path(__file__).resolve().parent
NAMES={'three':'Three.js · QtWebEngine','qt':'Qt Quick 3D · Metal','forward_plus':'Godot · Forward+','mobile':'Godot · Mobile','gl_compatibility':'Godot · Compatibility'}

def rgb(path):
    im=QImage(str(path)).convertToFormat(QImage.Format.Format_RGBA8888)
    if im.width()!=1280 or im.height()!=720:raise ValueError(f'{path}: size')
    return np.frombuffer(im.constBits(),np.uint8).reshape(720,1280,4)[:,:,:3].astype('f')

def stats(folder,ref):
    mode=folder.name.split('-',1)[1]
    raw=json.loads((folder/'result.json').read_text())
    info=raw['info']
    if mode not in ('three','qt') and info['method']!=mode:raise ValueError('renderer fallback')
    if info.get('size') != [1280,720]:raise ValueError('resolution')
    a=rgb(folder/'scene.png')
    b=rgb(folder/'end.png')
    mae=np.mean(abs(a-ref))
    movement=np.mean(abs(a-b))
    if mae>3 or movement<2 or a.std()<12:raise ValueError(f'frame mismatch {mae:.2f}, motion {movement:.2f}')
    frames=np.array(raw['frames'],dtype='d')
    physical=json.loads((folder/'physics.json').read_text())
    resources=[json.loads(t) for t in (folder/'resources.jsonl').read_text().splitlines()]
    duration=physical['seconds']
    if len(frames)<3:raise ValueError('no render samples')
    intervals=np.diff(frames[:,0])
    if min(intervals)<0 or min(np.diff(frames[:,1]))<0:raise ValueError('invalid timestamp order')
    idx=np.unique(frames[:,1],return_index=True)[1]
    age=frames[idx,0]-frames[idx,2]
    count=len(physical['steps_ms'])
    def avg(key):
        values=[r[key] for r in resources if key in r and r['seconds']<=duration]
        return statistics.mean(values) if values else None
    def peak(key):
        return max((r[key] for r in resources if key in r),default=None)
    hidden=0
    edges=info.get('exposure',[])
    for (stamp,visible), (end,_) in zip(edges,edges[1:]+[[frames[-1,0],True]]):
        if not visible:
            hidden+=max(0,min(end,frames[-1,0])-max(stamp,frames[0,0]))
    row=dict(name=mode,run=int(folder.name.split('-')[0]),n=len(frames),seconds=duration,
             fps=len(frames)/duration,median_ms=np.median(intervals),
             p95_ms=np.percentile(intervals,95),p99_ms=np.percentile(intervals,99),
             low1=1000/np.mean(np.sort(intervals)[-int(np.ceil(len(intervals)*.01)):]),
             worst_ms=np.max(intervals),above100=int(sum(intervals>100)),
             cpu_pct=avg('cpu'),amd_pct=avg('amd_pct'),rss_mib=avg('rss_mib'),peak_mib=peak('rss_mib'),
             cpu_c=avg('cpu_c'),gpu_c=avg('gpu_c'),cpu_peak=peak('cpu_c'),gpu_peak=peak('gpu_c'),
             speed_min=min((r['speed_limit'] for r in resources if 'speed_limit' in r),default=None),
             latency_ms=np.median(age),latency95_ms=np.percentile(age,95),
             samples_pct=100*len(idx)/count,sim95_ms=np.percentile(physical['steps_ms'],95),
             mae=mae,motion=movement,covered_s=hidden/1000 if edges else None,hash=physical['hash'])
    return {k:round(float(v),3) if isinstance(v,(float,np.floating)) else v for k,v in row.items()}

def save(rows,path):
    with path.open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)

def analyze(src,export=None):
    ref=rgb(next(src.glob('*-three/scene.png')))
    rows=[]
    invalid=[]
    for folder in sorted(src.glob('*-*')):
        if not folder.is_dir() or folder.name.partition('-')[2] not in NAMES:continue
        try:r=stats(folder,ref)
        except Exception as exc:
            print('INVALID',folder.name,exc)
            invalid.append(folder.name)
            continue
        rows.append(r)
        print(folder.name,*(f'{k}={r[k]}' for k in ('fps','p99_ms','cpu_pct','amd_pct','latency_ms','samples_pct','mae','covered_s')))
    if not export:return
    if invalid or not rows:raise ValueError('Incomplete or invalid measurements')
    rounds={r['run'] for r in rows}
    if len(rows)!=len(NAMES)*len(rounds):raise ValueError('One or more modes missing')
    if len({r['hash'] for r in rows})!=1:raise ValueError('Different physics trajectories')
    export.mkdir(exist_ok=True,parents=True)
    save(rows,export/'runs.csv')
    combined=[]
    for key in NAMES:
        matches=[r for r in rows if r['name']==key]
        if not matches:continue
        new={}
        for k in matches[0]:
            vals=[m[k] for m in matches if m[k] is not None]
            if k in ('hash','name'):new[k]=matches[0][k]
            elif k=='run':new['runs']=len(matches)
            elif not vals:new[k]=None
            elif k in ('n','above100'):new[k]=sum(vals)
            elif k in ('cpu_peak','gpu_peak','peak_mib','worst_ms'):new[k]=max(vals)
            elif k=='speed_min':new[k]=min(vals)
            else:new[k]=round(statistics.mean(vals),3)
        combined.append(new)
        shutil.copyfile(src/f"{matches[0]['run']}-{key}"/'scene.png',export/(key+'.png'))
    save(combined,export/'average.csv')
    text=(HERE/'report.html').read_text()
    # Keep data inside the script even when a label contains HTML delimiters.
    data=json.dumps(dict(rows=combined,names=NAMES,runs=rows)).replace('<',r'\u003c')
    (export/'index.html').write_text(text.replace('__REPORT_DATA__',data),encoding='utf-8')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('src',type=Path)
    p.add_argument('--export',type=Path)
    args=p.parse_args()
    analyze(args.src,args.export)
