"""Headless simulation boundary. Only this layer may access the true pose."""
import json
import zlib
from typing import Protocol
from engine import PhysicsWorld, DEFAULTS
from navigation import Navigator
from coordinates import DEFAULT_ORIGIN
from sensors import Sensors

CONFIG = dict(DEFAULTS, version='1.4', home=[0.,0.], chart_known=True,
              origin=list(DEFAULT_ORIGIN), gps_bias_x=0., gps_bias_y=0., gps_drift=0., imu_bias=0.,
              gps_delay=0., imu_delay=0., lidar_delay=0., camera_delay=0.,
              gps_loss=0., imu_loss=0., lidar_loss=0., camera_loss=0., visibility='day', gps_noise=.08, imu_noise=.008,
              lidar_blind=0, lidar_noise=.02, lidar_range=14., geometric=False, area=[-26,-16,26,16])
ROUTE = [[14, 5], [20, -10], [-12, -12], [-18, 10], [0, 0]]
MODES = dict(manual='Manuel', waypoint='GPS noktaları', lawn='Paralel tarama',
             astar='A* rota', waste='Çöp takibi', home='Üsse dönüş')
FAULTS = dict(gps='GPS kaybı', lidar='LiDAR arızası', motor='Sol motor arızası',
              battery='Düşük batarya', jam='Konveyör sıkışması', link='Bağlantı kaybı',
              imu='IMU hatası', camera='Kamera kaybı', packet='Bozuk paket')

class Controller(Protocol):
    def control(self, sensor: dict, command: dict) -> dict: ...

class Loopback:
    """Virtual transport. Reject damaged, out-of-order and stale samples."""
    def __init__(self):
        self.seq = 0
        self.accepted = 0

    def receive(self, payload, crc, now):
        if zlib.crc32(payload) != crc:
            return None
        try:
            n, t, sensor = json.loads(payload)
            if type(n) is not int or not isinstance(sensor,dict) or n <= self.accepted or not 0 <= now-t <= .2:
                return None
        except (TypeError, ValueError, UnicodeError):
            return None
        self.accepted = n
        return sensor

    def control(self, sensor, command):
        faults = command['faults']
        self.seq += 1
        now = command['t']
        payload = json.dumps([self.seq, now, sensor], allow_nan=False).encode()
        crc = zlib.crc32(payload) ^ int('packet' in faults)
        data = self.receive(payload, crc, now + (.5 if 'link' in faults else 0))
        return dict(command, valid=data is not None, sensor=data)

class Simulation:
    def __init__(self, cfg, route=None):
        self.engine = PhysicsWorld(dict(CONFIG, **cfg))
        self.navigator = Navigator(self.engine.cfg, [], self.chart())
        self.set_route(ROUTE if route is None else route)
        self.sensors = Sensors(self.engine.cfg)
        self.transport = Loopback()
        self.cmd = dict(left=0., right=0., mode='manual', belt=False, faults=[], loopback=False)
        self.link_ok = True
        self.measurement = self.observe(None)

    def chart(self):
        if not self.engine.cfg['chart_known']:
            return []
        return [{k:o[k] for k in ('x','y','r')} for o in self.engine.static]

    def configure(self, changes):
        cfg = self.engine.cfg
        self.navigator.configure(cfg | changes)
        cfg.update(changes)
        if 'chart_known' in changes:
            self.navigator.core.update_world(self.chart())

    def set_route(self, points):
        self.navigator.core.set_mission(points)
        self.engine.state['waypoints'] = [list(p) for p in points]

    def restart(self):
        self.navigator.core.reset()

    def observe(self, jpeg):
        s = self.engine.state
        data = self.sensors.sample(s, self.cmd['faults'], jpeg)
        data.update(battery=s['battery'], kg=s['kg'], count=s['count'],
                    full=self.engine.returning, link_ok=True)
        return data

    def step(self, jpeg=None):
        s = self.engine.state
        c = self.cmd
        data = self.observe(jpeg)
        self.link_ok = True
        if c['loopback'] or set(c['faults']).intersection({'packet','link'}):
            result = self.transport.control(data, dict(c,t=s['t']))
            self.link_ok = result['valid']
            data = result['sensor'] if self.link_ok else dict(self.measurement,link_ok=False,t=s['t'])
        self.measurement = data
        action = self.navigator.control(data, c)
        for text in action.pop('events', ()):
            self.engine._event(text)
        s.update(action)
        self.engine.integrate()

    def frame(self):
        return dict(self.engine.state, sensor=self.measurement, cmd=self.cmd,
                    cfg=self.engine.cfg, link_ok=self.link_ok)

def score(s):
    def pct(n,d):
        return 100*n/d if d else None
    return [('GPS hedefleri',pct(s['reached'],s['total']) if s['mode'] in ('waypoint','astar') else None,90,'%'),
            ('Alan tarama',s['coverage'],85,'%'),
            ('Temassız geçiş',pct(s['avoided'],s['encounters']),90,'%'),
            ('Toplanan nesne',pct(s['count'],s['cfg']['trash_count']),80,'%'),
            ('Çalışma süresi',s['t']/60,30,'dk')]

def pid_stats(samples, target):
    if not samples or target <= 0:
        return {}
    t0 = samples[0][0]
    def first(v):
        return next((t for t,y in samples if y>=v),None)
    a,b = first(.1*target),first(.9*target)
    last = max((i for i,(_,y) in enumerate(samples) if abs(y-target)>.02*target),default=-1)
    return {'Aşım (%)':max(0.,100*(max(y for t,y in samples)/target-1)),
            'Yükselme (s)':b-a if b is not None and a is not None else None,
            'Yerleşme ±%2 (s)':samples[last+1][0]-t0 if last+1<len(samples) else None,
            'Son hata (m/s)':target-samples[-1][1]}

def benchmark(cfg, duration=120, seeds=range(1,11), modes=('waypoint','astar','lawn','waste')):
    for seed in seeds:
        for mode in modes:
            sim = Simulation(dict(cfg,seed=seed,geometric=True))
            sim.cmd.update(mode=mode,belt=True)
            for _ in range(round(duration*50)):
                sim.step()
                if sim.engine.state['battery']<=0:
                    break
            s = sim.frame()
            yield dict(seed=seed,mode=mode,**{k:s[k] for k in ('distance','wh','t','count','collisions')},
                       **{label:value for label,value,_,_ in score(s)})

if __name__=='__main__':
    import argparse, csv, sys
    p=argparse.ArgumentParser()
    p.add_argument('--seconds',type=float,default=120)
    args=p.parse_args()
    for i,row in enumerate(benchmark({},args.seconds)):
        if not i:
            writer=csv.DictWriter(sys.stdout,fieldnames=row)
            writer.writeheader()
        writer.writerow(row)
