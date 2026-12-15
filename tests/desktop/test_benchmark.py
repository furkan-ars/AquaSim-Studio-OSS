"""Exercise benchmark inputs and reports without requiring a GPU or Chromium."""
import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from PySide6 import QtQuick, QtWebEngineWidgets
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage

from graphics import benchmark as bench


@pytest.mark.parametrize('flags', [
    ['--check'], ['--seconds', '0'], ['--seconds', '3601'],
    ['--backend', 'metal', '--profile', 'eco'], ['--backend', 'metal', '--fps', '30'],
])
def test_invalid_benchmark_flags(monkeypatch, flags):
    monkeypatch.setattr(bench.sys, 'argv', ['benchmark', *flags])
    with pytest.raises(SystemExit) as exc:
        bench.arguments()
    assert exc.value.code == 2


@pytest.fixture
def display(monkeypatch, tmp_path):
    now = SimpleNamespace(value=1.)
    clock = SimpleNamespace(monotonic=lambda: now.value, process_time=lambda: now.value / 2)
    monkeypatch.setattr(bench, 'time', clock)
    monkeypatch.setattr(bench, 'QApplication', MagicMock())
    timers = MagicMock()
    monkeypatch.setattr(bench, 'QTimer', timers)
    view = MagicMock()
    view.width.return_value, view.height.return_value = 1280, 720
    view.devicePixelRatio.return_value = 1
    view.status.return_value = QtQuick.QQuickView.Status.Ready
    view.rendererInterface().graphicsApi().name = 'Metal'
    image = QImage(320, 180, QImage.Format.Format_RGB32)
    image.fill(Qt.GlobalColor.blue)
    view.grabWindow.return_value = view.grab.return_value = image
    quick = MagicMock(return_value=view)
    quick.Status = QtQuick.QQuickView.Status
    monkeypatch.setattr(QtQuick, 'QQuickView', quick)
    monkeypatch.setattr(QtWebEngineWidgets, 'QWebEngineView', lambda: view)
    path = tmp_path / 'scene.png'

    def new(backend, scenario):
        monkeypatch.setattr(bench.sys, 'argv', [
            'benchmark', '--backend', backend, '--scenario', scenario, '--shot', str(path)])
        return bench.Run(bench.arguments())
    return SimpleNamespace(view=view, new=new, clock=now, path=path)


def test_web_camera_rotation_and_frame_statistics(display, capsys):
    run = display.new('web', 'S7')
    gestures = []
    run.gesture.connect(lambda *args: gestures.append(args))
    run.renderTiming('[1,2]')
    run.ready(True)
    run.ready(True)
    assert run.updates == 1 and not run.stamps
    assert gestures == [('rotate', 2.25, 0.)]
    page = display.view.page()
    js = page.runJavaScript.call_args.args[0]
    state = json.loads(json.loads(js.removeprefix('window.aquaBenchmark(')[:-1]))
    assert state['fpsLimit'] == 60 and state['camera'] == 'follow'
    assert len(state['trash']) == 35 and len(state['obstacles']) == 7
    run.start_measurement()
    run.renderTiming('[0,16,32,48,192]')
    display.clock.value += 1
    run.finish()
    result = json.loads(capsys.readouterr().out)
    assert result['over_100ms'] == 1 and result['p99_ms'] == 144
    assert result['median_ms'] == 16 and result['main_cpu_pct'] == 50
    assert result['samples'] == 4 and result['camera_frames'] == 0
    assert not QImage(str(display.path)).isNull()
    bench.QApplication.quit.assert_called_once()


def test_metal_capture_and_sensor_cadence(display, capsys):
    run = display.new('metal', 'S8')
    assert run.args.seconds == 600
    scene = display.view.rootObject()
    assert ('capture', True) in [call.args for call in scene.setProperty.call_args_list]
    sensor = scene.findChild.return_value
    sensor.grabToImage.return_value.image.return_value = display.view.grabWindow()
    run.ready(True)
    run.start_measurement()
    run.got_image()
    assert run.images == 1 and run.grabber is None
    for i in range(5):
        display.clock.value += .02
        run.swap()
        run.update()
    assert sensor.grabToImage.call_count == 2
    run.finish()
    result = json.loads(capsys.readouterr().out)
    assert result['backend'] == 'Metal' and result['fps'] == 50
    assert result['camera_frames'] == 1 and result['samples'] == 4


def test_wrong_backend_and_incomplete_capture_do_not_pass(display):
    run = display.new('metal', 'S1')
    display.view.rendererInterface().graphicsApi().name = 'Software'
    run.start_measurement()
    bench.QApplication.exit.assert_called_with(2)
    assert run.measure is None
    web = display.new('web', 'S5')
    web.ready(False)
    assert web.started is None
    web.start_measurement()
    web.renderTiming('[0, 16, 32]')
    web.finish()
    bench.QApplication.exit.assert_called_with(3)
    assert not display.path.exists()
