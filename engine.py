"""Deterministic surface vessel simulation. SI units, east/north, CCW from east."""
from collections import deque
from heapq import heappop, heappush
from math import atan2, cos, dist, hypot, isfinite, pi, radians, sin
from random import Random
from hydro import advance, parameters

DT = 0.02
RADIUS = 1.25  # Circumscribed circle of the 2 x 1.5 m hull
MAX_SPEED = 1.5
DEFAULTS = dict(seed=42, model="dynamic", current=.05, current_dir=0,
                wind=0., wind_dir=90, wave=0, environment="lake",
                trash_count=35, obstacle_count=7, voltage=12., ah=10.,
                capacity=5., belt_speed=.6, mass=20, track=1.2,
                kp=1.8, ki=.5, kd=.3, hkp=1.5, hki=.04, hkd=.35,
                target_speed=1., eco=False, area=[-28,-18,28,18])
DEMO = [[14, 5], [20, -10], [-12, -12], [-18, 10], [0, 0]]
FAULTS = {"gps": "GPS sinyal kaybı", "lidar": "LiDAR arızası",
          "motor": "Motor arızası", "battery": "Düşük batarya",
          "jam": "Konveyör sıkıştı", "link": "Bağlantı kesildi",
          "imu": "Geçersiz IMU ölçümü", "packet": "Bozuk paket reddedildi"}


def clamp(x, low=-1., high=1.):
    return min(high, max(low, x))


def wrap(theta):
    return (theta + pi) % (2 * pi) - pi


class PID:
    """Filtered derivative of measurement, conditional integration at saturation."""
    def __init__(self):
        self.integral = self.filtered = 0.
        self.last = None

    def update(self, error, measurement, gains, feed=0., rate=None):
        p, i, d = gains
        if rate is None:
            rate = 0 if self.last is None else (measurement - self.last) / DT
        self.last = measurement
        self.filtered += (rate - self.filtered) * DT / (.12 + DT)
        command = feed + p * error + i * self.integral - d * self.filtered
        if i and (abs(command) < 1 or command * error < 0):
            self.integral = clamp(self.integral + error * DT, -1/i, 1/i)
        return clamp(command)


def clear(a, b, obstacles, pad=RADIUS + .55):
    """Test the entire segment, including between grid points."""
    dx, dy = b[0]-a[0], b[1]-a[1]
    norm = dx*dx + dy*dy
    for ob in obstacles:
        x, y = ob["x"]-a[0], ob["y"]-a[1]
        k = clamp((x*dx + y*dy)/norm, 0, 1) if norm else 0
        if hypot(x-k*dx, y-k*dy) < ob["r"] + pad:
            return False
    return True


def astar(start, goal, obstacles):
    """1 m grid with exact end points and line-of-sight path pruning."""
    start, goal = tuple(start), tuple(goal)
    if abs(goal[0]) > 30-RADIUS or abs(goal[1]) > 20-RADIUS:
        return []
    if not clear(goal, goal, obstacles, RADIUS):
        return []
    # Allow a tighter clearance when already close to an obstacle.
    pad = min([RADIUS + .55] + [dist(p, (o["x"], o["y"])) - o["r"]
                               for p in (start, goal) for o in obstacles]) - 1e-8
    pad = max(RADIUS-.00001, pad)
    if clear(start, goal, obstacles, pad):
        return [list(goal)]
    frontier = [(0, 0, start)]
    cost, parent = {start: 0}, {}
    while frontier:
        _, g, a = heappop(frontier)
        if g > cost[a]:
            continue
        if clear(a, goal, obstacles, pad):
            path = [goal]
            while a != start:
                path.append(a)
                a = parent[a]
            result = []
            while path:
                index = next(i for i, b in enumerate(path) if clear(a, b, obstacles, pad))
                a = path[index]
                result.append(list(a))
                path = path[:index]
            return result
        cx, cy = round(a[0]), round(a[1])
        for x in range(max(-28, cx-1), min(28, cx+1)+1):
            for y in range(max(-18, cy-1), min(18, cy+1)+1):
                b = x, y
                ng = g + dist(a, b)
                if ng < cost.get(b, float("inf")) and clear(a, b, obstacles, pad):
                    parent[b], cost[b] = a, ng
                    heappush(frontier, (ng + dist(b, goal), ng, b))
    return []


def lawn(obstacles, area):
    """Alternating 1 m swaths, split into free runs around charted obstacles."""
    xmin, ymin, xmax, ymax = map(round, area)
    points = []
    for y in range(max(-18,ymin), min(18,ymax)+1):
        row, start = [], None
        end = min(28, xmax)
        for x in range(max(-28,xmin), end+2):
            if x <= end and clear((x,y), (x,y), obstacles):
                if start is None:
                    start = x
            elif start is not None:
                row.append([start,y])
                if x-1 != start:
                    row.append([x-1,y])
                start = None
        points.extend(reversed(row) if y % 2 else row)
    return points


class PhysicsWorld:
    def __init__(self, config=None):
        self.cfg = c = {**DEFAULTS, **(config or {})}
        self.rng = Random(c["seed"])
        self.state = s = dict(t=0., x=0., y=0., yaw=0., speed=0., omega=0.,
            left=0., right=0., belt=False, wh=0., power=0., battery=100.,
            kg=0., count=0, missed=0, distance=0., collisions=0, coverage=0.,
            reached=0, total=0, avoided=0, encounters=0, route=[], trash=[],
            obstacles=[], events=[], mode="manual", status="Hazır", target=None,
            waypoints=[], belt_load=0, belt_travel=0., belt_cargo=[],
            power_parts=dict(motors=0., belt=0., electronics=0.),
            wh_parts=dict(motors=0., belt=0., electronics=0.))
        self._populate()
        self.static = [o for o in s["obstacles"] if o["vx"] == o["vy"] == 0]
        self.seen, self.contacts, self.near, self.failed = set(), set(), set(), set()
        self.intake, self.belt_items = set(), []
        free = {(x, y) for x in range(-28,29) for y in range(-18,19)
                if clear((x,y), (x,y), self.static, RADIUS)}
        self.reachable = set()
        pending = [(0,0)]
        while pending:
            x,y = pending.pop()
            if (x,y) in free:
                free.remove((x,y))
                self.reachable.add((x,y))
                pending.extend(((x+1,y),(x-1,y),(x,y+1),(x,y-1)))
        self.area = None
        self.sway = self.ml = self.mr = 0.
        self.tick = 0
        self.faults = set()
        self.returning = False
        self.hydro = parameters(c.get("hydro", {}))
        s.update(sway=0., ml=0., mr=0.)

    def _populate(self):
        s, c, rng = self.state, self.cfg, self.rng
        obs, trash = s["obstacles"], s["trash"]
        for i in range(c["obstacle_count"]):
            r = rng.uniform(.6, 1.6)
            for _ in range(500):
                x, y = rng.uniform(-26,26), rng.uniform(-16,16)
                if (clear((x,y), (x,y), obs, r+2)
                    and all(dist((x,y), p) > r+3 for p in DEMO)
                    and dist((x,y), (5,0)) > r+3):
                    break
            else:
                raise ValueError("Engeller yerleştirilemedi")
            moving = i % 4 == 3
            obs.append(dict(x=x, y=y, r=r, vx=rng.choice([.32,-.32]) if moving else 0.,
                            vy=rng.choice([.16,-.16]) if moving else 0.))
        for i in range(c["trash_count"]):
            x, y = (5., 0.) if i == 0 else (0., 0.)
            while hypot(x,y) < 2 or not clear((x,y), (x,y), obs):
                x, y = rng.uniform(-27,27), rng.uniform(-17,17)
            trash.append(dict(id=i, x=x, y=y, kind=rng.choice(["bottle","can"])))

    def _event(self, msg):
        events = self.state["events"]
        events.append(f'{self.state["t"]:.2f} s · {msg}')
        del events[:-100]

    def _flow(self, y):
        c = self.cfg
        angle = radians(c["current_dir"])
        u = c["current"]
        if c["environment"] == "river":
            u *= 1-(y/20)**2
        return u*cos(angle), u*sin(angle)

    def _move(self, wind):
        s, c = self.state, self.cfg
        left, right, track = s["left"], s["right"], c["track"]
        h, v, w = s["yaw"], s["speed"], s["omega"]
        ch, sh = cos(h), sin(h)
        if c["model"] == "kinematic":
            self.ml, self.mr = left, right
            v, w = MAX_SPEED*(left+right)/2, MAX_SPEED*(right-left)/track
            self.sway = 0.
        else:
            p = self.hydro
            self.ml += (left-self.ml)*DT/p["motor_tau"]
            self.mr += (right-self.mr)*DT/p["motor_tau"]
            wx, wy = wind
            external = (.18*(wx*ch+wy*sh),
                        .3*(-wx*sh+wy*ch) + 1.2*c["wave"]*sin(2.1*s["t"]),
                        .45*c["wave"]*sin(1.7*s["t"]))
            v, self.sway, w = advance((v,self.sway,w), (self.ml,self.mr), external,
                                      c["mass"]+s["kg"], track, p, DT)
        fx, fy = self._flow(s["y"])
        vx, vy = v*ch-self.sway*sh+fx, v*sh+self.sway*ch+fy
        x, y, vx, vy = self._resolve(s["x"]+DT*vx, s["y"]+DT*vy, vx, vy)
        s["distance"] += dist((s["x"],s["y"]), (x,y))
        if self.contacts:
            # Keep tangential velocity and convert back to water-relative body axes.
            v = (vx-fx)*ch+(vy-fy)*sh
            self.sway = -(vx-fx)*sh+(vy-fy)*ch
        s.update(x=x, y=y, speed=v, yaw=wrap(h+w*DT), omega=w)
        s.update(sway=self.sway, ml=self.ml, mr=self.mr)
        area = tuple(c["area"])
        if self.area != area:
            self.area = area
            a,b,d,e = area
            self.cells = {(i,j) for i,j in self.reachable if a<=i<=d and b<=j<=e}
            self.seen.clear()
        cell = round(x), round(y)
        if cell in self.cells:
            self.seen.add(cell)
        s["coverage"] = 100*len(self.seen)/max(1,len(self.cells))

    def _resolve(self,x,y,vx,vy):
        s = self.state
        contacts, near = set(), set()
        for i, o in enumerate(s["obstacles"]):
            dx, dy = x-o["x"], y-o["y"]
            d, limit = hypot(dx,dy), o["r"] + RADIUS
            if d < limit+2.5:
                near.add(i)
            if d < limit:
                contacts.add(i)
                a = atan2(dy,dx)
                nx, ny = cos(a), sin(a)
                x, y = o["x"]+limit*nx, o["y"]+limit*ny
                inward = min(0., (vx-o["vx"])*nx+(vy-o["vy"])*ny)
                vx, vy = vx-inward*nx, vy-inward*ny
        if abs(x) > 30-RADIUS or abs(y) > 20-RADIUS:
            contacts.add(-1)
            if abs(x) > 30-RADIUS and x*vx>0:
                vx = 0.
            if abs(y) > 20-RADIUS and y*vy>0:
                vy = 0.
            x, y = clamp(x,-28.75,28.75), clamp(y,-18.75,18.75)
        if contacts-self.contacts:
            self._event("Çarpışma")
            s["collisions"] += len(contacts-self.contacts)
        self.failed.update(contacts & near)
        s["encounters"] += len(near-self.near)
        s["avoided"] += len((self.near-near)-self.failed)
        self.failed &= near
        self.contacts, self.near = contacts, near
        return x, y, vx, vy

    def _world(self, wind):
        s = self.state
        for o in s["obstacles"]:
            for k, bound in (("x",30), ("y",20)):
                o[k] += DT*o["v"+k]
                limit = bound-o["r"]
                if abs(o[k]) > limit:
                    o["v"+k] *= -1
                    o[k] = clamp(o[k], -limit, limit)
        for item in s["trash"]:
            fx, fy = self._flow(item["y"])
            x = item["x"] + DT*(fx+.015*wind[0])
            y = item["y"] + DT*(fy+.015*wind[1])
            # Shoreline eddy keeps the item reachable at the edge.
            item.update(x=clamp(x,-28.3,28.3), y=clamp(y,-18.3,18.3))

    def _collect(self):
        s, c = self.state, self.cfg
        step = DT*c["belt_speed"] if s["belt"] else 0.
        s["belt_travel"] += step
        while self.belt_items and self.belt_items[0][0] <= step:
            _, kg, _ = self.belt_items.pop(0)
            s["kg"] = round(s["kg"]+kg, 6)
            s["count"] += 1
            self._event("Hazneye aktarıldı")
        for item in self.belt_items:
            item[0] -= step
        room = c["capacity"] - s["kg"] - sum(q[1] for q in self.belt_items)
        ch, sh = cos(s["yaw"]), sin(s["yaw"])
        inside, keep = set(), []
        for item in s["trash"]:
            dx, dy = item["x"] - s["x"], item["y"] - s["y"]
            ahead, side = dx*ch+dy*sh, -dx*sh+dy*ch
            if .55 <= ahead <= 1.15 and abs(side) <= .5:
                kg = .05 if item["kind"] == "bottle" else .025
                if step and s["speed"] >= -.05 and room + 1e-8 >= kg:
                    self.belt_items.append([1.2,kg,item["kind"]])
                    room -= kg
                    self.intake.discard(item["id"])
                    continue
                inside.add(item["id"])
            keep.append(item)
        s["missed"] += len(self.intake-inside)
        self.intake = inside
        s.update(trash=keep, belt_load=len(self.belt_items),
                 belt_cargo=[[kind, 1.-left/1.2] for left, _, kind in self.belt_items])
        if not self.belt_items and room < .025-1e-8 and not self.returning:
            self.returning = True
            self._event("Hazne dolu")

    def _energy(self):
        s, c = self.state, self.cfg
        capacity = .8*c["voltage"]*c["ah"]
        parts = s["power_parts"]
        parts.update(motors=30*(abs(self.ml)**2 + abs(self.mr)**2),
                     belt=15*c["belt_speed"]/.6 if s["belt"] else 0., electronics=8.)
        demand = sum(parts.values())
        fraction = clamp((capacity-s["wh"])*3600/(demand*DT),0,1)
        for name in parts:
            parts[name] *= fraction
            s["wh_parts"][name] += parts[name]*DT/3600
        s["power"] = sum(parts.values())
        s["wh"] = min(capacity, sum(s["wh_parts"].values()))
        s["battery"] = max(0., 100*(1-s["wh"]/capacity))
        if s["battery"] < 1e-9:
            s.update(battery=0., wh=capacity, left=0., right=0., belt=False,
                     status="Enerji tükendi")

    def integrate(self):
        """Advance the plant with the already arbitrated actuators."""
        wind = self.cfg["wind"]
        angle = radians(self.cfg["wind_dir"])
        vector = wind*cos(angle), wind*sin(angle)
        self._world(vector)
        self._move(vector)
        self._collect()
        self._energy()
        self.tick += 1
        self.state["t"] = self.tick*DT


class Engine(PhysicsWorld):
    """1.1 reference controller for regression tests only."""
    def __init__(self, config=None):
        super().__init__(config)
        self.set_route(DEMO)

    def set_route(self, points):
        out = []
        for x, y in points:
            if not (isfinite(x) and isfinite(y) and abs(x) <= 30 and abs(y) <= 20):
                raise ValueError("Rota su alanının dışında")
            out.append([float(x), float(y)])
        self.state["waypoints"] = out
        self._reset_route(self.state["mode"])

    def _reset_route(self, mode):
        s = self.state
        if mode == "home":
            points = [[0.,0.]]
        elif mode == "lawn":
            points = lawn(self.static, self.cfg["area"])
        elif mode in ("waypoint", "astar"):
            points = list(s["waypoints"])
        else:
            points = []
        self.goals = deque(points)
        self.path = []
        self.refresh = 0
        self.spd, self.turn = PID(), PID()
        self.throttle = 0.
        s.update(mode=mode, route=points, target=None, reached=0, total=len(points))
        if mode == "waste":
            s["total"] = len(s["trash"]) + len(self.belt_items)
            self.baseline = s["count"]
            self.search_start = self.tick
            self.patrol = deque([[x,y] for y in (-13,0,13) for x in (-23,0,23)
                                 if clear((x,y),(x,y),self.static)])

    def restart(self):
        self._reset_route(self.state["mode"])

    def _waste(self, pos, sensor):
        s = self.state
        s["reached"] = s["count"] - self.baseline
        if s["reached"] >= s["total"]:
            return False
        seen = [[d["x"],d["y"]] for d in sensor.get("detections", [])
                if abs(d["x"]) <= 28.75 and abs(d["y"]) <= 18.75
                and clear((d["x"],d["y"]), (d["x"],d["y"]), self.static, RADIUS)]
        previous = self.goals[0] if self.goals else None
        if previous and (dist(pos, previous) < .55 or self.tick > self.lost):
            self.goals.clear()
            self.path.clear()
            previous = None
        if seen:
            target = min(seen, key=lambda p: dist(p, previous or pos))
            if not previous or dist(target, previous) < 1.5:
                if not previous:
                    self.refresh = 0
                self.goals = deque([target])
                self.lost = self.tick+150
                self.search_start = self.tick
        return True

    def _drive(self, sensor):
        s, c = self.state, self.cfg
        pos = sensor["x"], sensor["y"]
        mode = s["mode"]
        searching = False
        if mode == "waste":
            if self._waste(pos, sensor) and not self.goals:
                s.update(status="Çöp aranıyor", route=[], target=None)
                if self.tick-self.search_start < 500 or not self.patrol:
                    return -.27, .27
                if dist(pos, self.patrol[0]) < 1:
                    self.patrol.rotate(-1)
                    self.refresh = 0
                searching = True
        elif self.goals and dist(pos, self.goals[0]) <= .75:
            self.goals.popleft()
            s["reached"] += 1
            self.path.clear()
            self.refresh = 0
            if not self.goals:
                self._event("Rota tamamlandı")
        if not self.goals and not searching:
            s.update(status="Görev tamamlandı" if s["total"] else "Rota bekleniyor",
                     route=[], target=None)
            return 0., 0.
        goal = self.patrol[0] if searching else self.goals[0]
        if self.tick >= self.refresh:
            self.refresh = self.tick + 25
            # Waypoint uses direct legs, with local replanning only near hazards.
            obs = [o for o in self.static if mode != "waypoint"
                   or dist(pos,(o["x"],o["y"])) < o["r"]+6]
            # Project nearby LiDAR returns onto the chart. No ground-truth
            # moving obstacle positions are available to the controller.
            for i, value in enumerate(sensor.get("ranges", [])[::12]):
                if value >= min(c.get("lidar_range",15)-.1, 5.):
                    continue
                angle = sensor["yaw"]+radians(12*i)
                x,y = pos[0]+value*cos(angle), pos[1]+value*sin(angle)
                if abs(x)<29.6 and abs(y)<19.6 and clear((x,y),(x,y),obs,.45):
                    obs.append(dict(x=x,y=y,r=.3))
            self.path = astar(pos, goal, obs)
            if not self.path and s["status"] != "Yol kapalı":
                self._event("Yol kapalı")
        if not self.path:
            s.update(status="Yol kapalı", target=None, route=list(self.goals))
            return 0., 0.
        if len(self.path) > 1 and dist(pos, self.path[0]) < .5:
            self.path.pop(0)
        target = self.path[0]
        s.update(status="Çöp aranıyor" if searching else "Eve dönüyor" if mode == "home" else "Rota izleniyor",
                 target=target, route=self.path + list(self.goals)[1:])
        err = wrap(atan2(target[1]-pos[1], target[0]-pos[0]) - sensor["yaw"])
        turn = self.turn.update(err, sensor["yaw"], (c["hkp"],c["hki"],c["hkd"]),
                                rate=sensor["omega"])
        speed = min(c["target_speed"], .85 if c["eco"] else MAX_SPEED,
                    max(.35, .65*dist(pos,target))) * max(0,cos(err))**3
        scan = sensor.get("ranges", [])
        if scan:
            ahead = min(min(scan[:13]), min(scan[-12:]))
            if ahead < min(c.get("lidar_range", 15), 2.5):
                speed *= clamp((ahead-RADIUS-.15)/1.1, 0, 1)
                if abs(err) < .25 and speed < .1:
                    turn = .5 if sum(scan[15:60]) >= sum(scan[-60:-15]) else -.5
        drive = self.spd.update(speed-sensor["speed"], sensor["speed"],
                                (c["kp"],c["ki"],c["kd"]), speed/MAX_SPEED)
        if c["model"] == "kinematic":
            # Smooth only the automatic throttle. An instantaneous plant
            # otherwise differentiates its own command at each sensor update.
            self.throttle += (drive-self.throttle)*DT/.7
            drive = self.throttle
        return clamp(drive-turn), clamp(drive+turn)

    def _command(self, sensor, cmd):
        s, c = self.state, self.cfg
        faults = set(cmd.get("faults", []))
        for k in ("gps","imu","lidar"):
            if not sensor.get(k+"_ok", True):
                faults.add(k)
        if s["battery"] <= 15:
            faults.add("battery")
        for name in sorted(faults ^ self.faults):
            self._event(FAULTS.get(name, name) + ("" if name in faults else " giderildi"))
        self.faults = faults
        returning = ("battery" in faults or s["kg"] >= c["capacity"] or self.returning)
        mode = "home" if returning else cmd.get("mode","manual")
        if mode != s["mode"]:
            self._reset_route(mode)
        if cmd.get("halt") or s["battery"] <= 0 or faults & {"gps","lidar","motor","link","imu","packet"}:
            self.spd, self.turn = PID(), PID()
            self.throttle = 0.
            s.update(status="Enerji tükendi" if s["battery"] <= 0 else "Güvenli duruş",
                     left=0., right=0., belt=False)
            return
        if mode == "manual":
            left, right = clamp(cmd.get("left",0)), clamp(cmd.get("right",0))
            s["status"] = "Manuel kontrol"
        else:
            left, right = self._drive(sensor)
        s.update(left=left, right=right, belt=bool(cmd.get("belt",False)
                 and "jam" not in faults and not returning and c["belt_speed"] > 0))

    def step(self, sensor, cmd):
        self._command(sensor, cmd)
        self.integrate()
