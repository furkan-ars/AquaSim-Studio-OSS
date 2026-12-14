"""Pure contract tests. No windows, devices, ports or mission logs."""
import copy
import json
from types import SimpleNamespace
from simulation import Simulation
from renderer_lab.studio import MobileWindow, encode


def test_packet_maps_world_without_altering_state():
    state = dict(Simulation({'wave':2}).frame(), generation=5)
    state.update(x=4., y=-7., yaw=1.2)
    before = copy.deepcopy(state)
    frame = json.loads(encode(state, 10, 0, True, 45, 2))
    assert state == before
    assert frame[5][0][1:5:2] == [4.,7.]
    assert len(frame[5])==43
    assert frame[6]['generation']==5 and frame[6]['fps']==45
    assert frame[6]['amplitude']==.095 and frame[6]['follow']==2
    assert frame[6]['route']==state['waypoints']


def test_large_world_and_replay():
    state = dict(Simulation({'trash_count':100,'obstacle_count':20}).frame(), generation=0)
    state['route']=[[12.345678912345678,-11.2134567890123456]]*1000
    raw=encode(state, 100, 42, False, 60, 0)
    assert len(raw)<60000
    frame=json.loads(raw)
    assert len(frame[5])==121
    assert frame[6]['session']==42 and not frame[6]['running']
    assert len(frame[6]['route'])==256
    state['trash'].pop()
    assert len(json.loads(encode(state,101,42,False,60,0))[5])==120


def test_viewer_input_and_release(monkeypatch):
    import renderer_lab.studio as studio
    monkeypatch.setattr(studio,'QApplication',SimpleNamespace(activeModalWidget=lambda:None))
    commands=[]
    w=SimpleNamespace(closing=False,endpoint=True,connected=True,running=True,replay=None,
        keys=set(),remote=False,drive=lambda a,b: commands.append((a,b)))
    w.stop_remote=lambda:MobileWindow.stop_remote(w)
    send=lambda msg:MobileWindow.message(w,msg)
    send('keys W')
    assert commands==[(70,70)] and w.remote
    send('release')
    send('release')
    assert commands[-1]==(0,0) and not w.remote
    send('keys unknown')
    w.replay=1
    send('keys D')
    w.replay=None
    w.running=False
    send('keys S')
    w.running=True
    w.keys.add(1)
    send('keys A')
    assert len(commands)==2


def test_belt_positions_pause_jam_resume_and_delivery():
    sim=Simulation(dict(trash_count=0,obstacle_count=0,belt_speed=.6))
    sim.engine.state['trash']=[dict(id=12,x=1.,y=0.,kind='bottle')]
    sim.cmd.update(belt=True)
    for _ in range(26):
        sim.step()
    active=copy.deepcopy(sim.frame())
    assert active['belt_travel']>0 and active['belt_load']==1
    assert abs(active['belt_cargo'][0][1]-.25)<1e-8
    sim.cmd.update(faults=['jam'])
    for _ in range(10):
        sim.step()
    frozen=sim.frame()
    assert not frozen['belt'] and frozen['belt_travel']==active['belt_travel']
    assert frozen['belt_cargo']==active['belt_cargo']
    sim.cmd.update(belt=False,faults=[])
    sim.step()
    assert sim.frame()['belt_travel']==active['belt_travel']
    sim.cmd.update(belt=True)
    for _ in range(80):
        sim.step()
    done=sim.frame()
    assert not done['belt_cargo'] and done['count']==1
    frame=json.loads(encode(dict(active,generation=2),1,22,False,60,0))
    assert frame[6]['travel']==active['belt_travel'] and frame[6]['cargo']==active['belt_cargo']


def test_embedded_channel_accepts_only_expected_scalar_packets():
    import struct
    from renderer_lab.mac_view import integer_message
    name=b'game_view:set_context_id'
    header=struct.pack('<4I',28,3,4,len(name))+name
    for number in (123,3344556677):
        data=header+struct.pack('<6I',2,1,28,1,2,number)
        assert integer_message(data)==(name,number)
        assert integer_message(data[:-1]) is None
        assert integer_message(data.replace(name,b'x'*len(name))) is None
    assert integer_message(b'') is None


def test_operator_settings_and_visibility_do_not_mutate_physics():
    state = dict(Simulation({}).frame(), generation=1)
    original = copy.deepcopy(state)
    camera = (.5, .25, 7, 'orbit', False, 65, 140, 'world', .1, -.4)
    payload = json.loads(encode(state, 10, 0, False, 60, 4, camera, 12))
    assert payload[6]['camera'] == list(camera)
    assert payload[6]['exposure'] == 12 and payload[6]['follow'] == 4
    assert state == original


def test_endurance_intervals_include_stalls_and_weight_real_time():
    from renderer_lab.endurance import summarize
    rows = [dict(gaps_us=[16000, 17000], fps=60., camera='orbit', step_deg=4),
            dict(gaps_us=[489391], fps=2., camera='follow', step_deg=7)]
    result = summarize(rows)
    assert result['frames'] == 3
    assert result['seconds'] == .522391
    assert result['fps'] == 3e6/522391
    assert result['worst_ms'] == result['p99_ms'] == 489.391
    assert result['above100'] == 1
    assert result['max_step_deg'] == 7
