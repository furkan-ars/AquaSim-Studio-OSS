"""Measure the application command queue through the first SIL physics step."""
from pathlib import Path
import json
import statistics
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from worker import Worker


def measure():
    worker = Worker(dict(geometric=True,trash_count=100,obstacle_count=20),[])
    values = []
    worker.start()
    try:
        worker.send("play",True)
        time.sleep(.1)
        for i in range(100):
            left = .2+.3*(i%2)
            start = time.monotonic()
            worker.send("cmd",dict(left=left,right=.4))
            while time.monotonic()-start < 1:
                frame = json.loads(worker.latest)
                if frame['left']==left:
                    values.append(frame['runtime']['command_ms'])
                    break
                time.sleep(.005)
            else:
                raise TimeoutError(worker.error)
            time.sleep(.001*(i%17))
        print(json.dumps(dict(samples=len(values),median_ms=statistics.median(values),
                              p95_ms=sorted(values)[94],max_ms=max(values))))
    finally:
        worker.send('quit')
        worker.join(2)


if __name__=='__main__':
    measure()
