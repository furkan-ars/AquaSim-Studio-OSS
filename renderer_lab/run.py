"""Run isolated renderers in sequence using the live AquaSim SIL core."""
from pathlib import Path
import argparse, hashlib, json, math, os, re, shutil, socket, subprocess, sys, threading, time
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
BUILD=ROOT/'build/renderer-lab'
DATA=BUILD/'data'
sys.path.insert(0,str(ROOT))
from simulation import Simulation,CONFIG
from engine import DT
from math import sin,cos
MODES=['three','qt','forward_plus','mobile','gl_compatibility']
TEMP=BUILD/'sdk/osx-cpu-temp-1.1.0/osx-cpu-temp'

def scene():
    return Simulation(dict(CONFIG,seed=42,geometric=True,wave=1,trash_count=35,obstacle_count=7))

def packet(state,tick,stamp,amplitude=.047):
    t=state['t']
    def wave(x,z):
        return amplitude*(.55*sin(x*2.5+z+t*2)+.32*sin(3*z-t*1.7)+.13*sin(x*4-z*3+t))
    x,z,yaw=state['x'],-state['y'],state['yaw']
    a=yaw+.45+.44*sin(t*.44)
    eye=[x-4.5*cos(a),2.2,z+4.5*sin(a),x,.26,z]
    actors=[['vessel',x,wave(x,z)*.59,z,yaw,1]]
    for obj in state['trash']:
        actors.append([obj['kind'],obj['x'],.08+wave(obj['x'],-obj['y']),-obj['y'],obj['id']*11+.16*sin(t*.7),1])
    for obj in state['obstacles']:
        actors.append(['boat' if obj['vx'] or obj['vy'] else 'buoy',obj['x'],wave(obj['x'],-obj['y']),-obj['y'],math.atan2(obj['vy'],obj['vx']),obj['r']])
    return [tick,stamp,t,eye,min(1,abs(state['speed'])*.91),actors]

def step(sim,i):
    # Deterministic differential command, changing throughout the 30 second run.
    turn=.14*sin(i*DT*.50)+.055
    sim.cmd.update(left=.52-turn,right=.52+turn)
    sim.step()

def preview():
    sim=scene()
    frames=[]
    for i in range(750):
        frames.append(packet(sim.engine.state,i,0))
        step(sim,i)
    (DATA/'preview.json').write_text(json.dumps(frames,separators=(',',':')))
    baked=HERE/'godot/baked'
    baked.mkdir(exist_ok=True)
    (baked/'.gdignore').touch()
    for pattern in ('*.bin','*.gdshader','meshes.json','noise.rgba','preview.json'):
        for asset in DATA.glob(pattern):
            shutil.copyfile(asset,baked/asset.name)

def output(*cmd):
    try:return subprocess.check_output(cmd,stderr=subprocess.DEVNULL,timeout=2).decode(errors='replace')
    except (OSError,subprocess.SubprocessError):return ''

def sample(pid):
    rows=[line.split() for line in output('ps','-axo','pid=,ppid=,%cpu=,rss=').splitlines()]
    tree={pid}
    while True:
        kids={int(row[0]) for row in rows if len(row)==4 and int(row[1]) in tree}
        if kids<=tree:break
        tree.update(kids)
    hits=[row for row in rows if len(row)==4 and int(row[0]) in tree]
    result={}
    if hits:
        result.update(cpu=sum(float(r[2]) for r in hits),rss_mib=round(sum(int(r[3]) for r in hits)/1024,1))
    raw=output('ioreg','-r','-c','IOAccelerator','-d','1','-l')
    for group in raw.split('+-o '):
        if 'AMD' not in group[:90] and 'Intel' not in group[:90]:continue
        match=re.search(r'"PerformanceStatistics" = (.*)',group)
        if match:
            stat=match.group(1)
            gpu=re.search(r'"Device Utilization %"=(\d+)',stat)
            if gpu:result['amd_pct' if 'AMD' in group[:90] else 'intel_pct']=int(gpu[1])
            if 'AMD' in group[:90] and not result.get('amd_pct'):
                (BUILD/'amd-keys.txt').write_text('\n'.join(re.findall(r'"([^"]+)"=',stat)))
    if TEMP.exists():
        for key,val in re.findall(r'(CPU|GPU):\s*([0-9.]+)',output(str(TEMP),'-c','-g')):
            if float(val)>0:result[key.lower()+'_c']=float(val)
    m=re.search(r'CPU_Speed_Limit\s*=\s*(\d+)',output('pmset','-g','therm'))
    if m:result['speed_limit']=int(m[1])
    return result

def telemetry(pid,ev,dst,start):
    with (dst/'resources.jsonl').open('w') as f:
        while not ev.is_set():
            row=sample(pid)
            print(json.dumps(dict(seconds=round(time.perf_counter()-start,2),**row)),file=f,flush=True)
            ev.wait(.86)

def run(mode,dst,seconds):
    dst.mkdir(parents=True)
    if mode in MODES[:2]:
        cmd=[sys.executable,'-B',str(HERE/'client.py'),mode,str(dst)]
    else:
        godot=Path('/Applications/Godot.app/Contents/MacOS/Godot')
        if not godot.exists():godot=HERE/'Godot.app/Contents/MacOS/Godot'
        cmd=[str(godot),'--path',str(HERE/'godot'),'--rendering-method',mode,'--audio-driver','Dummy','res://Lake.tscn','--',str(dst),str(DATA)]
    with (dst/'run.log').open('w') as log, socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as udp:
        child=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,env=dict(os.environ,QT_LOGGING_RULES='qt.rhi.general=true'))
        event=threading.Event()
        th=None
        try:
            until=time.monotonic()+100
            while not (dst/'ready').exists() or not (dst/'ready').stat().st_size:
                if child.poll()!=None or time.monotonic()>until:raise RuntimeError('Renderer did not start')
                time.sleep(.05)
            endpoint=('127.0.0.1',int((dst/'ready').read_text()))
            def send(data):
                udp.sendto(json.dumps(data,separators=(',',':')).encode(),endpoint)
            sim=scene()
            initial=packet(sim.engine.state,-1,0)
            for i in range(450):
                if child.poll()!=None:raise RuntimeError('Renderer stopped during warmup')
                if (dst/'scene.png').exists():break
                initial[0]=-2 if i>=10 else -1
                send(initial)
                time.sleep(.1)
            else:raise RuntimeError('No reference frame')
            initial[0]=-1
            for i in range(75):
                send(initial)
                time.sleep(.04)
            start=time.perf_counter()
            th=threading.Thread(target=telemetry,args=(child.pid,event,dst,start))
            th.start()
            costs=[]
            digest=hashlib.sha256()
            for i in range(round(seconds/DT)):
                if i%50==0 and child.poll()!=None:raise RuntimeError('Renderer stopped')
                time.sleep(max(0,start+i*DT-time.perf_counter()))
                issued=time.time()*1000
                ts=time.perf_counter()
                step(sim,i)
                costs.append((time.perf_counter()-ts)*1000)
                frame=packet(sim.engine.state,i,issued)
                send(frame)
                frame[1]=0
                digest.update(json.dumps(frame,separators=(',',':')).encode())
            time.sleep(max(0,start+seconds-time.perf_counter()))
            event.set()
            (dst/'physics.json').write_text(json.dumps(dict(seconds=seconds,hash=digest.hexdigest(),steps_ms=costs)))
            for i in range(45):
                if child.poll()!=None or (dst/'result.json').exists():break
                send([-3])
                time.sleep(.10)
            if child.wait(timeout=6)!=0 or not (dst/'result.json').exists():raise RuntimeError('No output')
            result=json.loads((dst/'result.json').read_text())
            print(dst.name,result['info'].get('method'),result['info'].get('size'),len(result['frames']),flush=True)
        finally:
            event.set()
            if th:th.join(timeout=4)
            if child.poll() is None:
                child.terminate()
                try:child.wait(timeout=3)
                except subprocess.TimeoutExpired:child.kill();child.wait()

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--seconds',type=int,default=30,choices=range(2,101),metavar='2..100')
    p.add_argument('--rounds',type=int,default=2)
    p.add_argument('--modes',nargs='+',choices=MODES,default=MODES)
    p.add_argument('--preview',action='store_true')
    args=p.parse_args()
    if args.preview:
        preview()
        sys.exit()
    out=BUILD/time.strftime('%Y%m%d-%H%M%S')
    out.mkdir()
    print(out,flush=True)
    bad=[]
    for i in range(args.rounds):
        for mode in args.modes[::1 if i%2==0 else -1]:
            try:run(mode,out/f'{i+1}-{mode}',args.seconds)
            except Exception as exc:
                print(mode,exc,flush=True)
                bad.append(mode)
    sys.exit(int(bool(bad)))
