"""Measure foreground rendering and background simulation without taking focus."""
import json
import sys
import tempfile
import time
import traceback

from PySide6.QtCore import Qt, QTimer, Slot

from frame_test import summary
from scene_check import scene_sample, scene_image


def metrics(stamps, edges, end):
    """Match WebGL epoch timestamps to Qt visibility spans, including both edges."""
    intervals, resumes = [], []
    count = 0
    visible = 0.
    for i, (start, shown) in enumerate(edges):
        if not shown:
            continue
        stop = edges[i+1][0] if i+1 < len(edges) else end
        visible += stop-start
        draws = [t for t in stamps if start <= t < stop]
        count += len(draws)
        if i:
            resumes.append(round((draws[0] if draws else stop)-start, 1))
        intervals.extend(b-a for a, b in zip(draws, draws[1:]))
    result = dict(visible_s=round(visible/1000, 2), return_ms=resumes, fps=None)
    if len(intervals) >= 2:
        merged = [0.]
        for value in intervals:
            merged.append(merged[-1]+value)
        result.update(summary(merged))
        result['frames'] = count
    return result


def run(app, seconds):
    from main import Bridge, Window
    stamps, edges, gaps, samples, errors = [], [], [], [], []
    start = None
    last = initial = 0
    previous = None

    def log(event, **values):
        print(json.dumps(dict(event=event, elapsed=round(time.monotonic()-start, 3),
                              sim_s=round(w.state['t']-initial, 3), **values)), flush=True)

    class TimingBridge(Bridge):
        @Slot(str)
        def renderTiming(self, data):
            stamps.extend(json.loads(data))

    class TestWindow(Window):
        bridge_type = TimingBridge

        def set_covered(self, covered):
            nonlocal previous
            if start is not None and self.covered != covered:
                edges.append((time.time()*1000, not covered))
                log('exposure', visible=not covered, focused=self.isActiveWindow())
                previous = None
                if not covered:
                    # Sample only this window. A second sample checks for motion.
                    QTimer.singleShot(150, sample)
                    QTimer.singleShot(450, sample)
            super().set_covered(covered)

    def fail(*args):
        traceback.print_exception(*args)
        app.exit(1)

    def sample():
        nonlocal previous
        if start is None or w.covered or not w.windowHandle().isExposed():
            return
        pixels = scene_sample(scene_image(w))
        now = time.monotonic()
        samples.append(len(set(pixels)))
        if samples[-1] < 4:
            errors.append('blank')
        if previous and previous[0] == pixels:
            if now-previous[1] >= .25:
                errors.append('repeated')
        else:
            previous = pixels, now
        log('sample', colors=samples[-1])

    def pulse():
        nonlocal last
        now = time.monotonic()
        if now-last > .100:
            gaps.append(round((now-last)*1000, 1))
            log('gui_gap', ms=gaps[-1], visible=not w.covered)
        last = now

    def checkpoint():
        camera = w.state['sensor']['camera_source']
        log('check', visible=not w.covered, camera=camera, running=w.running,
            camera_s=w.state['sensor'].get('camera_t'), distance_m=round(w.state['distance'],2))
        if camera != 'opencv' or not w.running or not w.webgl:
            errors.append('drive')
        sample()

    def begin():
        nonlocal last, start, initial
        initial = w.state['t']
        start = last = time.monotonic()
        edges.append((time.time()*1000, not w.covered))
        log('begin', visible=not w.covered)
        beat.start(20)
        monitor.start(15000)
        QTimer.singleShot(300, sample)
        QTimer.singleShot(800, sample)
        finish_timer.start(seconds*1000)

    def finish():
        nonlocal start
        end = time.time()*1000
        beat.stop()
        monitor.stop()
        wall = time.monotonic()-start
        sim = w.state['t']-initial
        result = metrics(stamps, edges, end)
        camera = w.state['sensor']['camera_source']
        if sim < seconds*.98 or not w.running or not w.webgl or camera!='opencv':
            errors.append('drive')
        if gaps or max(result['return_ms'],default=0)>100 or result.get('over_100ms',0):
            errors.append('stall')
        if result['visible_s'] >= 2 and (result['fps'] is None or result['fps'] < 55
                or abs(result['visible_s']-result['seconds']) > 1):
            errors.append('rate')
        if len(samples)<2 or not result['return_ms']:
            errors.append('incomplete_visibility')
        log('result', wall_s=round(wall,2), samples=len(samples), gui_gaps=gaps,
            camera=camera, errors=sorted(set(errors)), **result)
        start = None
        w.close()
        app.exit(int(bool(errors)))

    sys.excepthook = fail
    with tempfile.TemporaryDirectory() as data:
        w = TestWindow(data)
        w.setWindowTitle('AquaSim · Geçiş testi · Diğer uygulamalara geçebilirsiniz')
        w.resize(1120,720)
        w.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        w.show()
        beat, monitor, finish_timer = (QTimer(w, timerType=Qt.TimerType.PreciseTimer) for _ in range(3))
        beat.timeout.connect(pulse)
        monitor.timeout.connect(checkpoint)
        finish_timer.setSingleShot(True)
        finish_timer.timeout.connect(finish)
        app.applicationStateChanged.connect(lambda state:
            log('focus', state=state.name,visible=not w.covered) if start is not None else None)
        def drive():
            assert w.webgl
            w.start_button.click()
            w.drive(46,67)
            QTimer.singleShot(2500,begin)
        QTimer.singleShot(4500,drive)
        QTimer.singleShot((seconds+45)*1000,lambda:app.exit(2))
        return app.exec()
