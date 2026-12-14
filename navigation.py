"""Shared SIL and offline shadow boundary. No actuator transport is installed."""
import json
from math import isfinite

from aquasim_native import NavigationCore
from coordinates import enu
from engine import DT
from sensors import TTL

MEASUREMENT = ("t", "x", "y", "yaw", "speed", "omega", "ranges", "detections",
               "gps_ok", "imu_ok", "lidar_ok", "camera_ok", "link_ok", "packet_ok",
               "motor_ok", "jam", "battery", "kg", "count", "full")
COMMAND = ("left", "right", "belt", "mode", "halt", "faults")
CONFIGURATION = ("kp", "ki", "kd", "hkp", "hki", "hkd", "target_speed", "model",
                 "eco", "capacity", "belt_speed", "area", "lidar_range", "home", "trash_count")


def selected(data, keys):
    return {k:data[k] for k in keys if k in data}


class Navigator:
    def __init__(self, cfg, points, chart):
        self.core = NavigationCore()
        self.configure(cfg)
        self.core.update_world(chart)
        self.core.set_mission(points)

    def configure(self, cfg):
        self.core.configure(selected(cfg, CONFIGURATION))

    def control(self, measurement, command, dt=DT):
        return self.core.step(selected(measurement, MEASUREMENT), selected(command, COMMAND), dt)


def shadow(rows, cfg, points, chart=()):
    """Read-only, time ordered measurement log. No simulated world is instantiated."""
    nav = Navigator(cfg, points, list(chart))
    previous = None
    stamps = {}
    for row in rows:
        data = row['sensor'].copy()
        t = data['t']
        if not isfinite(t) or t < 0 or (previous is not None and t <= previous):
            raise ValueError("Ölçümler artan zamanlı olmalı")
        if 'x' not in data or 'y' not in data:
            data['x'], data['y'] = enu(data['lat'], data['lon'], cfg['origin'])
        for name, ttl in TTL.items():
            stamp = data.get(name+'_t', -1.)
            ok = (data.get(name+'_ok') is True and stamp >= stamps.get(name,0.)
                  and 0 <= t-stamp <= ttl)
            if ok:
                stamps[name] = stamp
            data[name+'_ok'] = ok
        dt = DT if previous is None else t-previous
        previous = t
        if dt > .2 or any(k not in data for k in ('battery','kg','count','link_ok')):
            data['link_ok'] = False
        result = nav.control(data, row['cmd'], min(dt, .1))
        yield dict(t=t, **result)


def shadow_log(source, target):
    header = json.loads(next(source))
    for decision in shadow(map(json.loads,source), header['cfg'], header['waypoints'],
                           header.get('chart', [])):
        print(json.dumps(decision, ensure_ascii=False, allow_nan=False), file=target)
