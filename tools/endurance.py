"""Accelerated SIL endurance check with temporary logs, no GUI or user data."""
import json
from pathlib import Path
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from recording import Recorder
from simulation import Simulation


def exercise():
    start = time.monotonic()
    for seed in range(100):
        sim = Simulation(dict(seed=seed,geometric=True))
        sim.step()
        assert sim.frame()['t'] == .02
    with tempfile.TemporaryDirectory() as folder:
        log = Recorder(Path(folder)/'long.db')
        session = log.start(sim.engine.cfg)
        for mode, seconds in [('manual',600),('astar',1800),('lawn',1200)]:
            sim.cmd.update(mode=mode)
            for i in range(seconds*50):
                if mode == 'manual' and i%150 == 0:
                    sim.cmd.update(left=.3, right=.1 if i%300 else .65)
                sim.step()
                if i%5 == 0:
                    log.append(sim.frame())
            frame = sim.frame()
            json.dumps(frame,allow_nan=False)
            print(mode, {k:frame[k] for k in ('t','status','collisions','count','distance','wh')},flush=True)
        log.stop()
        assert log.sessions()[0]['count'] == 36000
        assert log.at(session,35999)['t'] > 3599
        assert log.db.execute('pragma integrity_check').fetchone()[0] == 'ok'
        log.close()
    print('elapsed', time.monotonic()-start)


if __name__ == '__main__':
    exercise()
