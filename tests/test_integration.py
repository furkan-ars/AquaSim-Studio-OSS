import json
import zlib
from simulation import Simulation, Loopback, pid_stats, benchmark, score
from recording import Recorder

def test_transport_validation():
    transport=Loopback()
    data=json.dumps([1,3,{'x':1}]).encode()
    crc=zlib.crc32(data)
    assert transport.receive(data,crc^1,3) is None
    assert transport.receive(data,crc,3.3) is None
    assert transport.receive(data,crc,3.1)=={'x':1}
    assert transport.receive(data,crc,3.1) is None

def test_fault_recovery():
    sim=Simulation({'geometric':True})
    sim.cmd.update(loopback=True,left=.7,right=.7)
    for fault in ('link','packet'):
        sim.cmd['faults']=[fault]
        sim.step()
        assert not sim.link_ok and sim.frame()['left']==0
        sim.cmd['faults']=[]
        sim.step()
        assert sim.link_ok and sim.frame()['left']==.7

def test_replay_snapshot(tmp_path):
    db=Recorder(str(tmp_path/'db'))
    sim=Simulation({'geometric':True})
    sim.cmd.update(mode='astar')
    id=db.start(sim.engine.cfg)
    saved=[]
    for i in range(150):
        sim.step()
        if i%5==0:
            s=sim.frame()
            saved.append(json.loads(json.dumps(s)))
            db.append(s)
    db.stop()
    assert list(db.frames(id))==saved
    assert db.at(id,17)==saved[17]
    db.close()

def test_metrics():
    assert pid_stats([(0,0),(1,.1),(2,.9),(3,1.1),(4,1)],1)['Yükselme (s)']==1
    assert score(Simulation({}).frame())[0][1] is None
    first=list(benchmark({},1,[1]))
    assert len(first)==4
    assert first==list(benchmark({},1,[1]))


def test_60w_for_half_an_hour():
    import math
    import pytest
    sim=Simulation({})
    engine=sim.engine
    # 8 W electronics plus 52 W for the two thrusters.
    engine.ml=engine.mr=math.sqrt(52/60)
    for _ in range(30*60*50):
        engine._energy()
    assert engine.state['power']==pytest.approx(60)
    assert engine.state['wh']==pytest.approx(30)
    assert engine.state['battery']==pytest.approx(68.75)
