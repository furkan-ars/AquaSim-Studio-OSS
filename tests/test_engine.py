"""Deterministic engineering acceptance scenarios, using virtual measurements."""
from math import dist, radians
import json

import pytest

from engine import DT, Engine, PID, RADIUS, astar, clear, wrap


def boat(**changes):
    return Engine(dict(dict(current=0., model="kinematic", obstacle_count=0,
                            trash_count=0), **changes))


def run(e, seconds, **command):
    for _ in range(round(seconds/DT)):
        e.step(e.state, command)
    return e.state


def test_repeatable_and_json_safe():
    a, b = Engine(), Engine()
    for e in (a, b):
        run(e, 1, left=.3, right=.6)
    assert json.dumps(a.state, allow_nan=False) == json.dumps(b.state, allow_nan=False)
    assert a.state["trash"] != Engine({"seed": 100}).state["trash"]


def test_kinematic_surge_turn_and_current():
    s = run(boat(), 10, left=2/3, right=2/3)
    assert (s["x"], s["y"], s["yaw"]) == pytest.approx((10.,0.,0.))
    s = run(boat(track=1), 1, left=-1/3, right=1/3)
    assert (s["distance"],s["omega"],s["yaw"]) == pytest.approx((0.,1.,1.))
    s = run(boat(current=.2,current_dir=90), 5)
    assert (s["x"],s["y"]) == pytest.approx((0.,1.))


def test_dynamic_response_has_inertia_and_drag():
    e = boat(model="dynamic")
    loaded = boat(model="dynamic", mass=40)
    first = run(e, .2, left=1,right=1)["speed"]
    assert 0 < run(loaded,.2,left=1,right=1)["speed"] < first < 1.5
    assert run(e,8,left=1,right=1)["speed"] == pytest.approx(1.5,abs=.001)
    assert 0 < run(e,2)["speed"] < 1


def test_saturation_and_heading_wrap():
    controller = PID()
    for _ in range(100):
        assert controller.update(20, 0, (1,1,0)) == 1
    assert controller.integral == 0.
    assert wrap(radians(-179-179)) == pytest.approx(radians(2))


def test_power_budget_and_battery_cutoff():
    e = boat()
    s = run(e,1,left=1,right=1,belt=True)
    assert s["power"] == 83
    assert s["wh"] == pytest.approx(83/3600)
    assert s["wh"] == sum(s["wh_parts"].values())
    assert s["battery"] == pytest.approx(100*(1-83/3600/96))
    e = boat(ah=.0001)
    s = run(e,2,left=1,right=1)
    assert s["battery"] == s["power"] == s["left"] == s["right"] == 0


@pytest.mark.parametrize("fault", ["gps","lidar","motor","imu","packet","link"])
def test_safe_stop_and_event_edge(fault):
    s = run(boat(),.1,left=1,right=1,belt=True,faults=[fault])
    assert s["left"] == s["right"] == 0 and not s["belt"]
    assert len(s["events"]) == 1


def test_battery_return_and_jam():
    e = boat()
    run(e,3,left=1,right=1)
    s = run(e,.5,belt=True,faults=["jam"])
    assert not s["belt"]
    s = run(e,15,belt=True,faults=["battery"])
    assert s["mode"] == "home" and s["reached"] == 1 and not s["belt"]
    assert dist((s["x"],s["y"]),(0,0)) < 1


def test_conveyor_time_capacity_and_missed_attempt():
    e = boat(capacity=.05)
    e.state["trash"] = [dict(x=1,y=0,kind="bottle",id=i) for i in range(2)]
    s = run(e,1,belt=True)
    assert s["belt_load"] == len(s["trash"]) == 1 and not s["count"]
    assert run(e,2,belt=True,faults=["jam"])["count"] == 0
    s = run(e,2,belt=True)
    assert s["kg"] == .05 and s["count"] == 1 and s["mode"] == "home"
    s = run(boat(trash_count=1),5,left=1,right=1,belt=False)
    assert s["missed"] == 1 and s["count"] == 0


def test_continuous_collision_is_a_single_incident():
    e = boat()
    e.state["obstacles"].append(dict(x=5,y=0,r=1,vx=0,vy=0))
    s = run(e,5,left=1,right=1)
    assert s["x"] == pytest.approx(5-1-RADIUS)
    assert s["collisions"] == s["encounters"] == 1
    assert run(e,3,left=-1,right=-1)["avoided"] == 0


def test_astar_detour_and_impossible_target():
    obstacles = [dict(x=5,y=0,r=1,vx=0,vy=0)]
    path = astar([0,0],[10,0],obstacles)
    assert len(path)>1 and path[-1] == [10,0]
    for a,b in zip([[0,0]]+path,path):
        assert clear(a,b,obstacles,RADIUS)
    assert not astar([0,0],[5,0],obstacles)
    e = boat(model="dynamic")
    e.state["obstacles"] = e.static = obstacles
    e.set_route([[10,0]])
    s = run(e,25,mode="astar")
    assert s["reached"] == 1 and not s["collisions"]


@pytest.mark.parametrize("model", ["dynamic","kinematic"])
def test_route_restart_and_lawn_coverage(model):
    e = boat(model=model, area=[-4,-3,4,3])
    with pytest.raises(ValueError):
        e.set_route([[float("nan"),0]])
    e.set_route([[5,0],[5,5]])
    assert run(e,25,mode="waypoint")["reached"] == 2
    e.restart()
    assert e.state["reached"] == 0
    s = run(e,110,mode="lawn")
    assert s["total"] == s["reached"] == 14
    assert s["coverage"] >= 85


def test_tracking_uses_detections():
    e = boat(model="dynamic",trash_count=1)
    s = run(e,1,mode="waste",belt=True)
    assert s["target"] is None and s["status"] == "Çöp aranıyor"
    for _ in range(600):
        e.step(dict(s,detections=s["trash"]),dict(mode="waste",belt=True))
    assert s["reached"] == s["count"] == 1


def test_explicit_halt_overrides_low_battery_return():
    e = boat()
    run(e, 3, left=1, right=1)
    s = run(e, .2, faults=["battery"], halt=True)
    assert s["left"] == s["right"] == 0 and s["status"] == "Güvenli duruş"
