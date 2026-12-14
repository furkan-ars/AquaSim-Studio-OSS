"""Single-writer simulation loop, independent of GUI polling and rendering."""
import copy
import json
import threading
import time
import traceback
from collections import deque

from engine import DT
from simulation import Simulation


class Worker(threading.Thread):
    def __init__(self, cfg, points):
        super().__init__(name='aquasim-sil', daemon=True)
        self.sim = Simulation(copy.deepcopy(cfg), points)
        self.pending = deque()
        self.signal = threading.Condition()
        self.latest = self.error = self.jpg = None
        self.motion = None
        self.active = False
        self.generation = self.overruns = 0
        self.command_time = None
        self.command_ms = 0.
        self.publish()

    def send(self, kind, value=None):
        now = time.monotonic()
        with self.signal:
            if kind == 'jpeg':
                # Never queue camera images behind control commands.
                if self.active:
                    self.jpg = (now, value)
                return
            value = copy.deepcopy(value)
            if kind == 'quit':
                self.pending.clear()
            if self.pending and self.pending[-1][0] == kind and kind in ('cfg','cmd','route'):
                _, prev, then = self.pending[-1]
                if kind != 'cmd' or prev.get('halt') == value.get('halt'):
                    self.pending.pop()
                    if kind != 'route':
                        value = prev | value
            self.pending.append((kind, value, now))
            self.signal.notify()

    def publish(self):
        self.motion = None
        self.latest = json.dumps(dict(self.sim.frame(),generation=self.generation,
            runtime=dict(command_ms=self.command_ms,overruns=self.overruns)),
            allow_nan=False, separators=(',',':'))

    def run(self):
        try:
            self.drive()
        except Exception:
            self.error = traceback.format_exc()

    def drive(self):
        tick = frame = time.monotonic()
        while True:
            with self.signal:
                self.signal.wait_for(lambda: self.pending,
                    timeout=max(0,tick-time.monotonic()) if self.active else None)
                changes, self.pending = self.pending, deque()
                jpg, self.jpg = self.jpg, None
            for kind, value, when in changes:
                if kind == 'quit':
                    return
                if kind == 'reset':
                    cfg, points, self.generation = value
                    self.sim = Simulation(cfg,points)
                    self.active = False
                    self.command_time = jpg = None
                    self.command_ms = self.overruns = 0
                elif kind == 'play':
                    self.active = value
                    tick = frame = time.monotonic()
                    if not self.active:
                        self.command_time = jpg = None
                elif kind == 'cfg':
                    self.sim.configure(value)
                elif kind == 'cmd':
                    self.sim.cmd.update(value)
                    if self.active:
                        self.command_time = when
                elif kind == 'route':
                    self.sim.set_route(value)
                elif kind == 'restart':
                    self.sim.restart()
            now = time.monotonic()
            stepped = self.active and now >= tick
            if stepped:
                self.sim.step(jpg[1] if jpg and now-jpg[0] < .25 else None)
                if self.command_time is not None:
                    self.command_ms = round((time.monotonic()-self.command_time)*1000, 3)
                    self.command_time = None
                if now-tick > .1:
                    self.overruns += 1
                    tick = now
                tick += DT
            elif jpg and self.active:
                with self.signal:
                    self.jpg = self.jpg or jpg
            if not self.active or now >= frame:
                self.publish()
                frame = max(frame+.05,now+.001)
            elif stepped and self.sim.engine.state['mode']=='manual':
                # Between 20 Hz reports, send only the completed physics pose
                # and moving objects. Match by report identity across resets.
                state = self.sim.engine.state
                self.motion = (self.latest, copy.deepcopy({k:state[k] for k in (
                    't','x','y','yaw','speed','omega','left','right','belt',
                    'belt_load','belt_travel','belt_cargo','trash','obstacles')}))
