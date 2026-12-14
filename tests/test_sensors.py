import json
import math

import cv2
import numpy as np
import pytest

from sensors import Sensors


def world(**kw):
    return dict(t=0., x=0., y=0., yaw=0., speed=0., omega=0.,
                trash=[], obstacles=[]) | kw


IDEAL = dict(gps_noise=0, imu_noise=0, lidar_noise=0, lidar_range=25)


def test_lidar_ccw_nearest_shore_and_finite_limits():
    sensors = Sensors(IDEAL)
    sample = sensors.sample(world(yaw=math.pi/2, obstacles=[
        dict(x=-6., y=0., r=2.), dict(x=-3., y=0., r=.8),
        dict(x=0., y=-4., r=1.),
    ]), [])
    ray = sample["ranges"]
    assert len(ray) == 360
    assert ray[0::90] == pytest.approx([20, 2.2, 3, 25])
    assert min(ray) >= 0 and max(ray) <= 25


def test_seed_and_fault_freeze_recovery():
    a, b = Sensors({}), Sensors({})
    sample = a.sample(world(), [])
    assert sample == b.sample(world(), [])
    off = a.sample(world(t=.02, x=4., yaw=2.), ["gps", "imu", "lidar"])
    assert not any(off[k] for k in ("gps_ok", "imu_ok", "lidar_ok"))
    for key in ("x", "y", "yaw", "ranges", "lat", "lon", "omega"):
        assert off[key] == sample[key]
    json.dumps(off, allow_nan=False)
    on = a.sample(world(t=.04, x=4., yaw=2.), [])
    assert all(on[k] for k in ("gps_ok", "imu_ok", "lidar_ok"))
    assert on["x"] == pytest.approx(4., abs=.5)


def test_gps_sample_hold_and_body_acceleration():
    sensors = Sensors(IDEAL)
    start = sensors.sample(world(), [])
    step = sensors.sample(world(t=.02, x=.1, speed=.1), [])
    assert step["x"] == start["x"] and step["accel"] == pytest.approx(5.)
    fix = sensors.sample(world(t=.2, x=1., y=1.), [])
    assert fix["lat"] > start["lat"] and fix["lon"] > start["lon"]


def test_geometric_occlusion_fov_and_visibility():
    items = [dict(kind="can", x=x, y=y) for x, y in [(4, 0), (8, -4), (4, 2), (-4, 0)]]
    scene = world(trash=items, obstacles=[dict(x=2., y=0., r=.5)])
    day = Sensors(dict(IDEAL, geometric=True)).sample(scene, [])
    fog = Sensors(dict(IDEAL, geometric=True, visibility="fog")).sample(scene, [])
    assert day["detections"] == items[1:3]
    assert fog["detections"] == items[2:3]


def test_opencv_jpeg_pinhole_projection_and_cache():
    canvas = np.zeros((180, 320, 3), dtype=np.uint8)
    # Principal point intersects the waste plane at x = .12 + .76/tan(14°).
    cv2.rectangle(canvas, (155, 85), (164, 94), (0, 98, 255), -1)
    cv2.rectangle(canvas, (122, 85), (131, 94), (192, 0, 255), -1)
    jpeg = cv2.imencode(".jpg", canvas)[1].tobytes()
    sensors = Sensors(IDEAL)
    scene = world(trash=[dict(kind="bottle", x=3.17, y=0.)])
    observation = sensors.sample(scene, [], jpeg)
    assert observation["matched_count"] == observation["visible_count"] == 1
    bottle, can = observation["detections"]
    assert bottle["kind"] == "bottle" and can["kind"] == "can"
    assert bottle["x"] == pytest.approx(3.17, abs=.1)
    assert abs(bottle["y"]) < .05 and can["y"] > .5
    assert sensors.sample(world(t=.02), [])["detections"] == [bottle, can]
    assert sensors.sample(world(t=.04), [], b"invalid")["detections"] == []


def test_aft_blind_sector():
    scan = Sensors(dict(IDEAL, lidar_blind=60)).sample(
        world(obstacles=[dict(x=-4., y=0., r=1.)]), [])
    assert scan['ranges'][180] == 25
    assert scan['ranges'][90] == 20
    assert scan['lidar_blind'] == 60
