"""NavigationCore boundary and regression checks against the 1.1 Python controller."""
from math import inf, nan

import pytest

from aquasim_native import NavigationCore
from engine import DT, Engine


def frame(**changes):
    return dict(dict(x=0., y=0., yaw=0., speed=0., omega=0., t=0.,
                     gps_ok=True, lidar_ok=True, imu_ok=True, link_ok=True, camera_ok=True,
                     ranges=[14.] * 360, detections=[], battery=100., kg=0.,
                     count=0, full=False), **changes)


@pytest.mark.parametrize("model", ["kinematic", "dynamic"])
@pytest.mark.parametrize("mode", ["manual", "waypoint", "astar", "lawn", "waste", "home"])
def test_reference_trace(mode, model):
    """Both controllers get identical observations from one test plant."""
    reference = Engine(dict(model=model, obstacle_count=0, trash_count=1,
                            area=[-4,-3,4,3], lidar_range=14.))
    route = [[10,0],[10,4]]
    reference.set_route(route)
    core = NavigationCore()
    core.configure(reference.cfg)
    core.set_mission(route)
    if mode == "astar":
        chart = [dict(x=5.,y=0.,r=1.)]
        core.update_world(chart)
        reference.static = chart
    if mode == "home":
        reference.state["x"] = -7.
    command = dict(mode=mode, left=.35, right=.8, faults=[], belt=True)
    for _ in range(600):
        s = reference.state
        data = frame(**{k:s[k] for k in ("x","y","yaw","speed","omega","t","battery","kg","count")})
        if mode == "waste":
            data["detections"] = [dict(x=item["x"],y=item["y"]) for item in s["trash"]]
        decision = core.step(data,command,DT)
        reference.step(data,command)
        for key in ("mode","belt","status","route","target","reached","total"):
            assert decision[key] == s[key]
        for key in ("left","right"):
            assert decision[key] == pytest.approx(s[key], abs=1e-8, rel=0)


@pytest.mark.parametrize("fault", ["gps","imu","lidar","motor","packet","link"])
def test_critical_fault_overrides_return_with_edge_events(fault):
    core = NavigationCore()
    data = frame(x=-10.,battery=12.)
    cmd = dict(mode="manual",belt=True,left=1.,right=1.,faults=[fault])
    out = core.step(data,cmd,DT)
    assert out["safety_reason"] == fault and out["authority"] == "safety"
    assert out["left"] == out["right"] == 0 and not out["belt"]
    assert out["events"] and not core.step(data,cmd,DT)["events"]
    out = core.step(data,dict(cmd,faults=[]),DT)
    assert out["authority"] == "return" and out["target"] == [0.,0.] and not out["belt"]


def test_arbitration_and_unavailable_home():
    core = NavigationCore()
    core.configure({"home":[5.,1.]})
    cmd = dict(mode="manual",belt=True,left=1.2,right=-1.3)
    out = core.step(frame(jam=True),cmd,DT)
    assert (out["left"],out["right"],out["belt"]) == (1.,-1.,False)
    assert core.step(frame(full=True),cmd,DT)["target"] == [5.,1.]
    assert core.step(frame(full=True),dict(cmd,halt=True),DT)["authority"] == "halt"
    assert core.step(frame(battery=0.),cmd,DT)["safety_reason"] == "depleted"
    core.configure({"home":None})
    out = core.step(frame(full=True),cmd,DT)
    assert out["safety_reason"] == "home_unavailable" and not out["left"] and not out["right"]
    assert core.step(frame(camera_ok=False),cmd,DT)["authority"] == "manual"
    out = core.step(frame(camera_ok=False),dict(cmd,mode="waste"),DT)
    assert out["safety_reason"] == "camera" and not out["belt"]


def test_pause_reset_and_live_configuration():
    core = NavigationCore()
    core.set_mission([[0,0],[5,2]])
    cmd = dict(mode="waypoint",belt=True)
    assert core.step(frame(),cmd,DT)["reached"] == 1
    core.configure({"target_speed":.7})
    core.pause()
    out = core.step(frame(x=5.,y=2.),cmd,DT)
    assert out["reached"] == 1 and out["authority"] == "pause" and not out["belt"]
    core.resume()
    out = core.step(frame(x=5.,y=2.),cmd,DT)
    assert out["reached"] == out["total"] == 2
    core.reset()
    out = core.step(frame(x=-2.),cmd,DT)
    assert out["reached"] == 0 and out["total"] == 2


@pytest.mark.parametrize("measurement,command,dt", [
    ({"speed":nan},{},DT), ({"x":inf},{},DT), ({"yaw":"bad"},{},DT),
    ({"ranges":[5.]*359},{},DT), ({"ranges":[nan]*360},{},DT),
    ({"detections":[{"x":1}]},{},DT), ({"battery":101},{},DT),
    ({"gps_ok":"true"},{},DT), ({},{"mode":"unspecified"},DT),
    ({},{"left":nan},DT), ({},{"faults":["unknown"]},DT), ({},{},0.), ({},{},nan),
])
def test_invalid_inputs_inhibit_both_motors_and_belt(measurement, command, dt):
    core = NavigationCore()
    out = core.step(frame(**measurement),dict(dict(left=1.,right=1.,belt=True),**command),dt)
    assert out["safety_reason"] == "invalid"
    assert out["left"] == out["right"] == 0 and not out["belt"]


def test_atomic_config_chart_and_mission_validation():
    core = NavigationCore()
    core.set_mission([[7,2]])
    with pytest.raises(ValueError):
        core.configure(dict(area=[0,1,2],target_speed=nan))
    with pytest.raises(ValueError):
        core.configure(dict(kd=nan))
    with pytest.raises(ValueError):
        core.update_world([dict(x=1.,y=1.,r=-1.)])
    with pytest.raises(ValueError):
        core.update_world([dict(x=1.,y=1.,r=1.,vx=.2)])
    with pytest.raises(ValueError):
        core.set_mission([[2,3],[1,nan]])
    assert core.step(frame(),dict(mode="astar"),DT)["target"] == [7,2]


def test_evaluation_fields_cannot_steer_waste_tracking():
    cmd = dict(mode="waste",belt=True)
    data = frame()
    decision = NavigationCore().step(data,cmd,DT)
    assert decision["target"] is None
    extra = dict(data,trash=[dict(x=3,y=4)],obstacles=[dict(x=1,y=2,r=1)],
                 true_pose=[1,2,3],matched_count=4,visible_count=8,gps_error=3)
    assert NavigationCore().step(extra,cmd,DT) == decision
    data["detections"] = [dict(x=4.,y=1.,kind="bottle")]
    assert NavigationCore().step(data,cmd,DT)["target"] == [4.,1.]


@pytest.mark.parametrize("missing", ["ranges","gps_ok","imu_ok","lidar_ok","link_ok","battery"])
def test_missing_required_measurement_is_not_assumed_healthy(missing):
    core = NavigationCore()
    data = frame()
    del data[missing]
    out = core.step(data,dict(left=1.,right=1.,belt=True),DT)
    assert out["safety_reason"] == "invalid"
    assert not out["left"] and not out["right"] and not out["belt"]
