"""Measure the complete desktop application with a temporary database and real WebGL."""
import json
import math
import statistics
import sys
import tempfile
import time
import traceback

from PySide6.QtCore import Qt, QTimer, Slot


def summary(stamps):
    intervals = sorted(b-a for a,b in zip(stamps, stamps[1:]))
    n = len(intervals)
    if n < 2 or intervals[0] < 0 or intervals[-1] == 0:
        raise ValueError("Not enough ordered frames")
    return dict(frames=len(stamps), seconds=round(sum(intervals)/1000,2),
                fps=round(1000/statistics.mean(intervals),2),
                low1_fps=round(1000/statistics.mean(intervals[-math.ceil(n*.01):]),2),
                p95_ms=round(intervals[math.ceil(n*.95)-1],2),
                p99_ms=round(intervals[math.ceil(n*.99)-1],2),
                max_ms=round(intervals[-1],2),
                over_25ms=sum(t>25 for t in intervals),
                over_100ms=sum(t>100 for t in intervals))


def run(app, seconds, continuous=False):
    from main import Bridge, Window
    from scene_check import MotionCheck, check_scene

    class MeasurementBridge(Bridge):
        @Slot(str)
        def renderTiming(self, data):
            stamps.extend(json.loads(data))

        @Slot(str)
        def renderGap(self, data):
            print('WebGL gap',data,flush=True,file=sys.stderr)

    class MeasurementWindow(Window):
        bridge_type = MeasurementBridge

    def fail(*args):
        traceback.print_exception(*args)
        app.exit(1)

    sys.excepthook = fail
    stamps, rates = [], []
    with tempfile.TemporaryDirectory() as folder:
        w = MeasurementWindow(folder)
        w.setWindowTitle("AquaSim Studio · Otomatik sürüş testi · Pencereyi açık tutun")
        w.resize(1280,780)
        w.show()
        # Distinguish the GUI thread stalling from gaps in the 3D renderer.
        last = time.monotonic()
        def heartbeat():
            nonlocal last
            now = time.monotonic()
            if now-last > .100:
                print('GUI gap',round(1000*(now-last),1),w.state['t'],
                      app.applicationState().name, 'exposed', w.windowHandle().isExposed(),
                      'minimized', w.isMinimized(), flush=True,file=sys.stderr)
            last = now
        beat = QTimer(w)
        beat.timeout.connect(heartbeat)
        beat.start(20)
        app.applicationStateChanged.connect(lambda state:
            print('Window state',state.name,w.state['t'],file=sys.stderr,flush=True))
        w.frame_rate.connect(rates.append)
        scenarios = ('manual',) if continuous else ('manual', 'astar', 'dense')
        stages = iter(scenarios)
        late = []
        def stage():
            name = next(stages,None)
            if name is None:
                w.stop_record()
                w.close()
                app.exit(int(bool(late)))
                return
            assert w.webgl
            if name=='dense':
                w.set_running(False)
                w.controls['trash_count'].setValue(100)
                w.controls['obstacle_count'].setValue(20)
                w.reset()
                QTimer.singleShot(500,lambda: start(name))
            else:
                start(name)

        def start(name):
            if name=='dense':
                w.record_toggle()
                assert w.db.active
            w.cards['manual' if name=='manual' else 'astar'].click()
            w.start_button.click()
            if name=='manual':
                w.drive(46,67)
                orbit.start()
            else:
                orbit.stop()
                w.follow()
            QTimer.singleShot(2500,lambda: measure(name))

        def measure(name):
            # Verify presentation outside the timed interval. A WebGL callback
            # can report 60 FPS even if the window is completely blank.
            motion = MotionCheck()
            motion.observe(check_scene(w, name+'-start'), time.monotonic())
            print('Measuring',name,w.state['t'],flush=True,file=sys.stderr)
            stamps.clear()
            rates.clear()
            t0 = time.monotonic()
            initial = w.state
            checks = 0
            last_batch = 0
            def checkpoint():
                nonlocal checks,last_batch
                checks += 1
                state = w.state
                motion.observe(check_scene(w, f'check-{checks}'), time.monotonic())
                assert w.running and state['generation']==initial['generation']
                assert w.activity is None or w.activity.active
                assert state['sensor']['camera_source']=='opencv'
                batch = summary(stamps[last_batch:])
                last_batch = len(stamps)-1
                print(json.dumps(dict(elapsed=round(time.monotonic()-t0,1),
                      sim_s=round(state['t']-initial['t'],2),distance_m=round(state['distance'],1),
                      expanded=w.immersive,focused=w.isActiveWindow(),
                      exposed=w.windowHandle().isExposed(),repeat_ms=motion.longest_ms,
                      fps=batch['fps'],max_ms=batch['max_ms'],
                      over_100ms=batch['over_100ms'])),flush=True)
                # Exercise layout transitions and return-to-follow during the
                # same uninterrupted drive. No reset or pause between checks.
                if checks%4==1:
                    w.maximize_scene()
                elif checks%4==2:
                    orbit.stop()
                    w.follow()
                elif checks%4==3:
                    w.exit_scene()
                else:
                    orbit.start()
            monitor = QTimer(w, timerType=Qt.TimerType.PreciseTimer)
            if continuous:
                monitor.timeout.connect(checkpoint)
                monitor.start(15000)
            def finish():
                monitor.stop()
                wall = time.monotonic()-t0
                motion.observe(check_scene(w, name+'-end'), time.monotonic())
                assert w.webgl and w.state['sensor']['camera_source']=='opencv'
                expected = 'manual' if name=='manual' else 'astar'
                assert w.state['mode']==expected, (expected, w.state['mode'], w.state['status'])
                if name=='dense':
                    assert w.db.active and len(w.state['obstacles'])==20
                result = summary(stamps)
                # The last checkpoint and finish can land on the same display frame.
                result["repeat_ms"] = motion.longest_ms
                if motion.longest_ms >= 500:
                    late.append(name)
                if continuous:
                    result.update(checks=checks+2,sim_s=round(w.state['t']-initial['t'],2),
                                  distance_m=round(w.state['distance']-initial['distance'],1))
                    assert w.running and w.state['generation']==initial['generation']
                    if result['sim_s']<.98*seconds or result['distance_m']<=0:
                        late.append(name)
                result.update(stage=name, median_fps=round(statistics.median(rates),2),
                              worst_second=round(min(rates),2), wall_s=round(wall,2),
                              overruns=w.state['runtime']['overruns'])
                print(json.dumps(result),flush=True)
                if result['over_100ms'] or abs(result['seconds']-wall)>1 or result['fps']<55:
                    late.append(name)
                stage()
            duration=QTimer(w)
            duration.setTimerType(Qt.TimerType.PreciseTimer)
            duration.setSingleShot(True)
            duration.timeout.connect(finish)
            duration.start(seconds*1000)

        orbit=QTimer(w)
        orbit.setInterval(50)
        orbit.timeout.connect(lambda:w.bridge.gesture.emit('orbit',2.0,0.0))
        QTimer.singleShot(4500,stage)
        QTimer.singleShot((seconds*len(scenarios)+40)*1000,lambda:app.exit(2))
        return app.exec()
