"""Planar sensors. World axes are east/north. All angles are CCW radians."""

from math import atan2, cos, hypot, radians, sin, tan

from collections import deque
from coordinates import DEFAULT_ORIGIN, wgs84
import cv2
import numpy as np


# Matches the fixed forward camera in the Three.js scene.
_PITCH = radians(14)
_FORWARD = .12
_HEIGHT = .84 - .08  # camera to waste centroid
_TAN_HALF = tan(radians(55) / 2)
_RAYS = np.radians(np.arange(360))


def _world(s, forward, left):
    c, d = cos(s["yaw"]), sin(s["yaw"])
    return s["x"] + c * forward - d * left, s["y"] + d * forward + c * left


def _geometry(s, reach):
    c, d = cos(s["yaw"]), sin(s["yaw"])
    ox, oy = _world(s, _FORWARD, 0)
    for item in s["trash"]:
        dx, dy = item["x"] - ox, item["y"] - oy
        forward, left = c * dx + d * dy, c * dy - d * dx
        depth = forward * cos(_PITCH) + _HEIGHT * sin(_PITCH)
        down = _HEIGHT * cos(_PITCH) - forward * sin(_PITCH)
        distance = hypot(dx, dy)
        if (distance > reach or abs(down) > depth * _TAN_HALF
                or abs(left) > depth * _TAN_HALF * 16 / 9):
            continue
        for obj in s["obstacles"]:
            ax, ay = obj["x"] - ox, obj["y"] - oy
            u = min(1, max(0, (ax * dx + ay * dy) / distance**2))
            if hypot(ax - u * dx, ay - u * dy) <= obj["r"]:
                break
        else:
            yield {k: item[k] for k in ("x", "y", "kind")}


def _vision(s, jpeg, reach):
    """HSV segmentation, then intersect centroid rays with the waste plane."""
    try:
        frame = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
    except cv2.error:
        raise ValueError("Bozuk kamera karesi") from None
    if frame is None:
        raise ValueError("Bozuk kamera karesi")
    h, w = frame.shape[:2]
    f = h / (2 * _TAN_HALF)
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    for kind, low, high in (("bottle", 6, 21), ("can", 143, 168)):
        mask = cv2.inRange(hsv, (low, 105, 65), (high, 255, 255))
        _, _, stats, centers = cv2.connectedComponentsWithStats(mask)
        for (_, _, _, _, pixels), (u, v) in zip(stats[1:], centers[1:]):
            if pixels < 3:
                continue
            down = (v + .5 - h / 2) / f
            vertical = sin(_PITCH) + down * cos(_PITCH)
            if vertical <= 0:
                continue
            depth = _HEIGHT / vertical
            forward = depth * (cos(_PITCH) - down * sin(_PITCH))
            left = (w / 2 - u - .5) * depth / f
            if forward <= 0 or hypot(forward, left) > reach:
                continue
            x, y = _world(s, _FORWARD + forward, left)
            yield {"kind": kind, "x": float(x), "y": float(y)}


def _project(s, pose, items):
    """Transform ideal relative measurements using the measured robot pose."""
    c, d = cos(s["yaw"]), sin(s["yaw"])
    for item in items:
        dx, dy = item["x"] - s["x"], item["y"] - s["y"]
        x, y = _world(pose, c*dx + d*dy, c*dy - d*dx)
        yield dict(item, x=x, y=y)


def _matches(visible, detected):
    """Count one-to-one same-class matches within one metre."""
    remaining = visible.copy()
    for obj in detected:
        def distance(item):
            if item["kind"] != obj["kind"]:
                return float("inf")
            return hypot(obj["x"] - item["x"], obj["y"] - item["y"])
        if not remaining:
            break
        nearest = min(remaining, key=distance)
        if distance(nearest) <= 1:
            remaining.remove(nearest)
    return len(visible) - len(remaining)


def _scan(s, reach, sigma, rng):
    dx, dy = np.cos(_RAYS + s["yaw"]), np.sin(_RAYS + s["yaw"])
    # Distances to first shoreline along each ray.
    rx = (30 - np.sign(dx) * s["x"]) / np.maximum(abs(dx), 1e-12)
    ry = (20 - np.sign(dy) * s["y"]) / np.maximum(abs(dy), 1e-12)
    ranges = np.minimum(rx, ry)
    for obj in s["obstacles"]:
        x, y, r = obj["x"] - s["x"], obj["y"] - s["y"], obj["r"]
        if hypot(x, y) > reach + r:
            continue
        if x*x + y*y <= r*r:
            return [0.] * 360
        along = dx * x + dy * y
        disc = r*r - (dx * y - dy * x)**2
        hit = (disc >= 0) & (along > 0)
        ranges[hit] = np.minimum(ranges[hit], along[hit] - np.sqrt(disc[hit]))
    if sigma:
        ranges += np.where(ranges < reach, rng.normal(0, sigma, 360), 0)
    return np.clip(ranges, 0., reach).round(4).tolist()


# Maximum age in simulation seconds, including configured delay.
TTL = dict(gps=.6, imu=.12, lidar=.35, camera=1.)


class Sensors:
    def __init__(self, cfg):
        self.cfg = cfg
        streams = np.random.SeedSequence(cfg.get("seed", 42)).spawn(8)
        self.gps, self.imu, self.lidar, self.drift = map(np.random.default_rng, streams[:4])
        self.loss = {k: np.random.default_rng(seed) for k,seed in zip(TTL,streams[4:])}
        self.pending = {k: deque() for k in TTL}
        self.next = dict.fromkeys(TTL, 0.)
        self.last = dict(x=0., y=0., speed=0., yaw=0., omega=0., accel=0.,
                         ranges=[cfg.get("lidar_range", 15.)]*360, lidar_blind=0,
                         detections=[], camera_source="waiting", matched_count=0, visible_count=0)
        self.bias = 0.
        self.offset = np.zeros(2)
        self.previous = self.geometric = None
        self.poses = deque(maxlen=55)

    def _push(self, name, t, **data):
        loss = self.cfg.get(name+'_loss', 0.)
        if loss and self.loss[name].random() < loss:
            return
        delay = self.cfg.get(name+'_delay', 0.)
        if not 0 <= delay <= 10:
            raise ValueError("Sensör gecikmesi 0–10 s aralığında olmalı")
        self.pending[name].append((t+delay, t, data))

    def _read(self, name, out, t, faults):
        pending, key = self.pending[name], name+'_t'
        if name in faults:
            pending.clear()
            self.next[name] = t
            out.pop(key, None)
        while pending and pending[0][0] <= t+1e-9:
            _, stamp, data = pending.popleft()
            out.update(data)
            out[key] = stamp
        out[name+'_ok'] = key in out and 0 <= t-out[key] <= TTL[name]

    def sample(self, state, faults, jpeg=None):
        cfg, t = self.cfg, state["t"]
        out = self.last.copy()
        out['t'] = t
        dt = 0 if self.previous is None else max(0., t-self.previous[0])
        if "gps" not in faults and t+1e-9 >= self.next['gps']:
            nx, ny, nv = self.gps.normal(0, cfg.get("gps_noise", .1), 3)
            self.offset += self.drift.normal(0, cfg.get('gps_drift',0.)*.2**.5, 2)
            self._push("gps", t, x=float(state["x"]+nx+self.offset[0]+cfg.get("gps_bias_x",0.)),
                       y=float(state["y"]+ny+self.offset[1]+cfg.get("gps_bias_y",0.)),
                       speed=float(state["speed"]+nv*.05))
            self.next['gps'] = t+.2
        if "imu" not in faults and t+1e-9 >= self.next['imu']:
            ny, nw, na, drift = self.imu.normal(0, cfg.get("imu_noise", .005), 4)
            self.bias += float(drift)*dt**.5*.05
            yaw = state["yaw"]+ny+self.bias+cfg.get("imu_bias",0.)
            accel = (state["speed"]-self.previous[1])/dt if dt else 0.
            self._push("imu", t, yaw=atan2(sin(yaw),cos(yaw)),
                       omega=float(state["omega"]+nw), accel=float(accel+na))
            self.next['imu'] = t+.02
        self.previous = t, state["speed"]
        if "lidar" not in faults and t+1e-9 >= self.next['lidar']:
            reach = cfg.get("lidar_range", 15.)
            ranges = _scan(state, reach, cfg.get("lidar_noise", .02), self.lidar)
            blind = int(cfg.get('lidar_blind', 0))
            if blind:
                start = 180-blind//2
                ranges[start:start+blind] = [reach]*blind
            self._push("lidar", t, ranges=ranges, lidar_blind=blind)
            self.next['lidar'] = t+.1
        for name in ('gps','imu','lidar'):
            self._read(name, out, t, faults)
        out['lat'], out['lon'] = wgs84(out['x'], out['y'], cfg.get('origin',DEFAULT_ORIGIN))
        out['gps_error'] = hypot(out["x"]-state["x"], out["y"]-state["y"])
        geometric = cfg.get("geometric", False)
        self.poses.append((t, {k:out[k] for k in ('x','y','yaw')}))
        capture_time, estimate = t, out
        if not geometric and isinstance(jpeg,tuple):
            capture_time, jpeg = jpeg
            if not 0 <= t-capture_time <= TTL['camera'] or capture_time <= out.get('camera_t',-1.):
                jpeg = None
            else:
                _, estimate = min(self.poses,key=lambda pair:abs(pair[0]-capture_time))
        if self.geometric != geometric:
            self.geometric = geometric
            self.pending['camera'].clear()
            self.next['camera'] = t
            out.pop('camera_t', None)
        if "camera" not in faults and ((geometric and t+1e-9 >= self.next['camera'])
                                        or (not geometric and jpeg)):
            distance = {"night":9., "fog":6.}.get(cfg.get("visibility"),15.)
            visible = list(_geometry(state,distance))
            try:
                detected = (list(_project(state,out,visible)) if geometric
                            else list(_vision(estimate,jpeg,distance)))
            except ValueError:
                faults = [*faults, 'camera']
            else:
                self._push('camera', capture_time, detections=detected,
                           camera_source="geometric" if geometric else "opencv",
                           visible_count=len(visible), matched_count=_matches(visible,detected))
            self.next['camera'] = t+.1
        self._read('camera', out, t, faults)
        if not out['camera_ok']:
            out.update(detections=[], camera_source="waiting", matched_count=0, visible_count=0)
        self.last = out
        return out.copy()
