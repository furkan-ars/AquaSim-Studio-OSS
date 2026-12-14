import json
import math
import time

import pytest

from coordinates import enu, wgs84, load_route
from engine import PhysicsWorld
from hydro import DEFAULT_HYDRO
from lab import calibrate, synthetic, summarize, trials
from navigation import shadow
from recording import AsyncRecorder, Recorder
from simulation import CONFIG, Simulation
from worker import Worker


def test_delayed_sensors_and_drops():
    sim = Simulation(dict(geometric=True, gps_delay=.1, imu_delay=.02, lidar_delay=.06))
    sim.cmd.update(left=.7,right=.7)
    for _ in range(5):
        sim.step()
        assert sim.frame()['authority']=='safety'
    sim.step()
    assert sim.frame()['left']==.7
    assert sim.measurement['gps_t']==0.
    sim.configure({'gps_loss':1.})
    for _ in range(31):
        sim.step()
    assert sim.frame()['safety_reason']=='gps' and sim.frame()['right']==0
    sim.configure({'gps_loss':0.})
    for _ in range(18):
        sim.step()
    assert sim.frame()['left']==.7


def test_measured_shadow_and_hidden_world():
    sim = Simulation(dict(geometric=True,chart_known=False))
    assert sim.chart()==[]
    sim.cmd.update(mode='astar')
    rows, controls = [], []
    for i in range(60):
        sim.step()
        rows.append(dict(sensor=sim.measurement|dict(trash=[1],obstacles=[2],gps_error=123),
                         cmd=sim.cmd.copy(),x=99.,y=99.))
        controls.append(sim.frame()['left'])
    results = list(shadow(rows,sim.engine.cfg,sim.frame()['waypoints']))
    assert [r['left'] for r in results]==pytest.approx(controls)
    with pytest.raises(ValueError):
        list(shadow([rows[0],rows[0]],CONFIG,[]))
    rows[1]['sensor']['gps_t']=5
    assert list(shadow(rows[:2],CONFIG,[]))[1]['safety_reason']=='gps'


def test_shore_does_not_pin_inward_thrust():
    world = PhysicsWorld(dict(current=.05,trash_count=0,obstacle_count=0))
    world.state.update(x=28.75,yaw=math.pi,left=1.,right=1.)
    for _ in range(100):
        world.integrate()
    assert world.state['x']<28


def test_geographic_files(tmp_path):
    origin = (41.,29.)
    lat,lon = wgs84(5.,-7.,origin)
    assert enu(lat,lon,origin)==pytest.approx([5.,-7.],abs=1e-7)
    geo = tmp_path/'a.geojson'
    geo.write_text(json.dumps(dict(type='LineString',coordinates=[[lon,lat]])))
    gpx = tmp_path/'a.gpx'
    gpx.write_text(f'<gpx xmlns="urn:gpx"><rte><rtept lat="{lat}" lon="{lon}"/></rte></gpx>')
    for path in (geo,gpx):
        assert load_route(path,origin)[0]==pytest.approx([5.,-7.],abs=1e-7)
        with pytest.raises(ValueError):
            load_route(path,(42.,29.))


def test_known_drag_recovery_and_validation(tmp_path):
    data = tmp_path/'trial.csv'
    expected = DEFAULT_HYDRO | dict(du=11., qu=8.,dv=27.,qv=18.,dr=12.,qr=3.)
    synthetic(data,CONFIG|dict(hydro=expected))
    result = calibrate(data,CONFIG)
    assert result['hydro']==pytest.approx(expected)
    assert all(err['after']<err['before'] for err in result['errors'].values())
    data.write_text('t,u,v,r,ml,mr\n'+'0,0,0,0,0,0\n'*100)
    with pytest.raises(ValueError):
        calibrate(data,CONFIG)


def test_monte_carlo_paired_draws():
    rows = list(trials(CONFIG,2,1))
    assert rows==list(trials(CONFIG,2,1))
    assert len(set(r['current'] for r in rows[:4]))==1
    assert rows[0]['current'] != rows[4]['current']
    assert all(r['n']==2 for r in summarize(rows).values())


def test_async_record_commit_and_old_file(tmp_path):
    path = tmp_path/'db'
    old = Recorder(path)
    first = old.start({})
    old.append({'t':0.})
    old.close()
    writer = AsyncRecorder(path)
    new = writer.start(CONFIG)
    for t in range(100):
        writer.append(dict(t=t))
    writer.stop()
    assert writer.at(first,0)=={'t':0.}
    assert writer.at(new,99)=={'t':99}
    writer.close()


def test_worker_pause_route_reset():
    worker = Worker(dict(geometric=True),[])
    worker.start()
    def until(test):
        end = time.monotonic()+2
        while time.monotonic()<end:
            assert worker.error is None
            state = json.loads(worker.latest)
            if test(state):
                return state
            time.sleep(.005)
        pytest.fail('worker did not publish')
    try:
        worker.send('play',True)
        worker.send('cmd',dict(left=.5,right=.5))
        until(lambda s:s['left']==.5)
        worker.send('play',False)
        worker.send('route',[[1,2]])
        state = until(lambda s:s['waypoints']==[[1,2]])
        time.sleep(.07)
        assert json.loads(worker.latest)['t']==state['t']
        worker.send('reset',({},[],1))
        assert until(lambda s:s['generation']==1)['t']==0.
    finally:
        worker.send('quit')
        worker.join(2)
        assert not worker.is_alive()


def test_manual_motion_snapshot_is_detached_and_cleared_on_pause():
    worker = Worker(dict(geometric=True),[])
    worker.start()
    try:
        worker.send('play',True)
        worker.send('cmd',dict(left=.4,right=.6))
        end=time.monotonic()+2
        while worker.motion is None and time.monotonic()<end:
            time.sleep(.002)
        motion=worker.motion
        assert motion is not None
        raw,pose=motion
        assert json.loads(raw)['t'] < pose['t']
        saved=json.dumps(pose)
        worker.send('play',False)
        while (worker.active or worker.motion is not None) and time.monotonic()<end:
            time.sleep(.002)
        assert not worker.active and worker.motion is None
        assert pose['trash'] is not worker.sim.engine.state['trash']
        assert json.dumps(pose)==saved
    finally:
        worker.send('quit')
        worker.join(2)
