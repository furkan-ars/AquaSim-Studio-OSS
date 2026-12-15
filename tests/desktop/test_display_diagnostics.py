"""Test diagnostic decisions with a virtual clock, without measuring host FPS."""
import heapq
import itertools
import json
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from PySide6.QtGui import QImage

import frame_test
import main
import scene_check
import switch_test
from tools import check_display


class Scheduler:
    """Dispatch Qt-style timers in deadline order and advance the synthetic feed."""
    def __init__(self):
        self.ms = 0
        self.pending = []
        self.serial = itertools.count()
        self.result = None
        self.applicationStateChanged = MagicMock()

    def monotonic(self):
        return self.ms / 1000

    time = monotonic

    def singleShot(self, delay, callback):
        heapq.heappush(self.pending, (self.ms + delay, next(self.serial), callback))

    def __call__(self, *args, **kwargs):
        return Timer(self)

    def exit(self, result=0):
        self.result = result

    def exec(self):
        for _ in range(15000):
            deadline, _, callback = heapq.heappop(self.pending)
            self.ms = deadline
            callback()
            if self.result is not None:
                return self.result
        pytest.fail("Diagnostic did not terminate")


class Timer:
    def __init__(self, clock):
        self.clock = clock
        self.timeout = SimpleNamespace(connect=self.connect)
        self.single = False
        self.token = 0

    def connect(self, fn):
        self.callback = fn

    def setTimerType(self, kind):
        pass

    def setInterval(self, ms):
        self.interval = ms

    def setSingleShot(self, value):
        self.single = value

    def stop(self):
        self.token += 1

    def start(self, interval=None):
        self.stop()
        token = self.token
        delay = interval or self.interval

        def tick():
            if token == self.token:
                self.callback()
                if not self.single and token == self.token:
                    self.clock.singleShot(delay, tick)

        self.clock.singleShot(delay, tick)


@pytest.fixture
def simulation(monkeypatch):
    clock = Scheduler()
    for module in (frame_test, switch_test, check_display):
        monkeypatch.setattr(module, 'time', clock)
        monkeypatch.setattr(module, 'QTimer', clock)
    monkeypatch.setattr(sys, 'excepthook', sys.excepthook)
    clock.freeze = clock.blank = False
    clock.period = 16

    def image(window):
        picture = QImage(96, 64, QImage.Format.Format_RGB32)
        picture.fill(0)
        if not clock.blank:
            for x in range(24, 72):
                for y in range(16, 48):
                    picture.setPixel(x, y, x + (0 if clock.freeze else clock.ms))
        return picture

    monkeypatch.setattr(scene_check, 'scene_image', image)
    monkeypatch.setattr(switch_test, 'scene_image', image)
    monkeypatch.setattr(check_display, 'scene_image', image)

    class Bridge:
        def __init__(self):
            self.gesture = MagicMock()

    class Window:
        bridge_type = Bridge

        def __init__(self, folder):
            clock.window = self
            self.actions = MagicMock()
            self.bridge = self.bridge_type()
            self.activity = None
            self.running = self.webgl = True
            self.covered = self.immersive = False
            self.state = dict(t=0, distance=0, generation=1, mode='manual',
                              sensor={'camera_source': 'opencv'}, runtime={'overruns': 0})
            self.is_map.return_value = self.isMinimized.return_value = False
            self.isActiveWindow.return_value = self.windowHandle().isExposed.return_value = True
            self.cards = {'manual': MagicMock(), 'astar': MagicMock()}
            self.cards['astar'].click.side_effect = lambda: self.state.update(mode='astar')
            self.reset.side_effect = lambda: self.state.update(obstacles=[{}]*20)
            self.record_toggle.side_effect = lambda: setattr(self.db, 'active', True)
            self.frame_rate.connect.side_effect = self.subscribe
            clock.singleShot(clock.period, self.draw)

        def __getattr__(self, key):
            return getattr(self.actions, key)

        def subscribe(self, listener):
            self.rate = listener

        def draw(self):
            self.state = dict(self.state, t=clock.time(), distance=clock.time()*2)
            if not self.covered and hasattr(self.bridge, 'renderTiming'):
                self.bridge.renderTiming(json.dumps([clock.ms]))
            if 'rate' in vars(self):
                self.rate(1000 / clock.period)
            clock.singleShot(clock.period, self.draw)

        def set_covered(self, covered):
            self.covered = covered

    monkeypatch.setattr(main, 'Window', Window)
    monkeypatch.setattr(main, 'Bridge', Bridge)
    monkeypatch.setattr(check_display, 'Window', Window)
    return clock


def reports(capsys):
    return [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith('{')]


def test_all_frame_scenarios_and_slow_rendering(simulation, capsys):
    assert frame_test.run(simulation, 2) == 0
    data = reports(capsys)
    assert [item['stage'] for item in data] == ['manual', 'astar', 'dense']
    assert all(item['fps'] == 62.5 and item['max_ms'] == 16 for item in data)
    simulation.window.record_toggle.assert_called_once()


@pytest.mark.parametrize('fault', ['freeze', 'slow', None])
def test_continuous_drive_rejects_stale_or_slow_frames(simulation, capsys, fault):
    simulation.freeze = fault == 'freeze'
    simulation.period = 40 if fault == 'slow' else 16
    assert frame_test.run(simulation, 61, continuous=True) == int(bool(fault))
    summary = reports(capsys)[-1]
    assert summary['checks'] == 6 and summary['distance_m'] > 120
    assert (summary['repeat_ms'] >= 500) == simulation.freeze
    simulation.window.maximize_scene.assert_called_once()
    simulation.window.exit_scene.assert_called_once()


@pytest.mark.parametrize('blank,expected', [(False, []), (True, ['blank', 'repeated'])])
def test_switch_excludes_hidden_time_but_checks_resume(simulation, capsys, blank, expected):
    simulation.blank = blank
    simulation.singleShot(9000, lambda: simulation.window.set_covered(True))
    simulation.singleShot(11000, lambda: simulation.window.set_covered(False))
    assert switch_test.run(simulation, 16) == int(blank)
    result = reports(capsys)[-1]
    assert result['errors'] == expected
    assert result['visible_s'] == 14 and result['sim_s'] == pytest.approx(16, abs=.02)
    assert len(result['return_ms']) == 1 and result['return_ms'][0] <= 16


@pytest.mark.parametrize('lost', [0, 1])
def test_display_check_rejects_context_loss(simulation, tmp_path, lost, capsys):
    stats = dict(resized=1, frames=500, exposed=0, lost=lost, sensorOnScreen=0, maxGap=25)
    def evaluate(code, callback=None):
        if callback:
            callback(json.dumps(stats))
        else:
            assert 'window.slowScene=true' in code
    def attach():
        simulation.window.webpage.runJavaScript.side_effect = evaluate
    simulation.singleShot(1, attach)
    assert check_display.exercise(simulation, tmp_path, True) == lost
    result = reports(capsys)[-1]
    assert result['screenshots'] > 50 and not result['blank']


def test_telemetry_cannot_mask_blank_or_missing_scene(simulation):
    w = main.Window(None)
    simulation.blank = True
    with pytest.raises(RuntimeError, match='blank'):
        scene_check.check_scene(w, 'drive')
    w.windowHandle().isExposed.return_value = False
    with pytest.raises(RuntimeError, match='exposed'):
        scene_check.check_scene(w, 'drive')
    w.webgl = False
    with pytest.raises(RuntimeError, match='not active'):
        scene_check.check_scene(w, 'drive')


@pytest.mark.parametrize('disconnect', [False, True])
def test_endurance_requires_both_missions_and_keeps_input_active(monkeypatch, capsys, disconnect):
    from PySide6.QtCore import QRect, Qt
    from renderer_lab import endurance

    clock = Scheduler()
    app = MagicMock()
    app.exec.side_effect = clock.exec
    app.quit.side_effect = clock.exit
    application = MagicMock(return_value=app)
    monkeypatch.setattr(endurance, 'QApplication', application)
    monkeypatch.setattr(endurance, 'QTimer', clock)
    monkeypatch.setattr(endurance, 'time', clock)
    monkeypatch.setattr(endurance, 'configure_display', lambda: None)

    class Viewer:
        def __init__(self, folder):
            clock.viewer = self
            self.actions = MagicMock()
            self.connected = True
            self.closing = self.covered = False
            self.reason = ''
            self.exposure = 0
            self.warmup = {}
            self.frame_samples = []
            self.state = dict(sensor={}, distance=1, speed=1, reached=0, t=0)
            self.points = [[1, 1]]
            self.active_mode = 'manual'
            self.panel_cadence.ui_level = 0
            self.surface.rect.return_value = QRect(0, 0, 640, 360)
            self.isActiveWindow.return_value = True
            self.embedded.return_value = True
            clock.singleShot(1000, self.sample)

        def __getattr__(self, key):
            return getattr(self.actions, key)

        def start_mission(self):
            self.active_mode = self.draft.call_args.args[0]

        def set_covered(self, covered):
            self.covered = covered
            self.exposure += 1

        def message(self, msg):
            if msg.startswith('stats '):
                self.frame_samples.append(json.loads(msg[6:]))

        def sample(self):
            if disconnect:
                self.connected = False
                return
            self.state['t'] += 1
            data = dict(mode='Manuel' if self.active_mode == 'manual' else 'A* rota',
                        camera=self.select_camera.call_args.args[0], elapsed_us=1_000_000,
                        gaps_us=[20_000]*50, fps=50, step_deg=1)
            self.message('stats ' + json.dumps(data))
            clock.singleShot(1000, self.sample)

    monkeypatch.setattr(endurance, 'MobileWindow', Viewer)
    with pytest.raises(ValueError):
        endurance.run(11)
    if disconnect:
        with pytest.raises(RuntimeError, match='kesildi'):
            endurance.run(12)
        clock.viewer.close.assert_called_once()
        return
    clock.singleShot(1500, lambda: clock.viewer.set_covered(True))
    clock.singleShot(1512, lambda: clock.viewer.message('exposure 1'))
    clock.singleShot(2200, lambda: clock.viewer.set_covered(False))
    endurance.run(12)
    rows = reports(capsys)
    [resume] = [r for r in rows if r['event'] == 'exposure_drawn']
    assert resume['ms'] == pytest.approx(12)
    done = rows[-1]
    assert done['event'] == 'done' and done['total']['frames'] == 600
    assert set(done['by_mode']) == {'Manuel', 'A* rota'}
    assert done['gestures'] == application.sendEvent.call_count > 0
    cameras = [r['name'] for r in rows if r['event'] == 'camera']
    assert cameras[:10] == cameras[10:] and 'orbit' in cameras
    keys = [call.args[0].key() for call in clock.viewer.handle_key.call_args_list]
    assert keys == [Qt.Key.Key_B, Qt.Key.Key_B, Qt.Key.Key_F]*2
    clock.viewer.close.assert_called_once()
