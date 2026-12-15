"""Run the desktop with real Qt controls and an in-memory renderer transport."""
import json
import math
import struct
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QPoint, QPointF, QProcess, Qt, Signal
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QApplication, QWidget

import main
from renderer_lab import mac_view, studio


class View(QWidget):
    renderProcessTerminated = Signal()

    def page(self):
        return self

    def setBackgroundColor(self, *_):
        pass

    def setWebChannel(self, *_):
        pass

    def load(self, *_):
        pass


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setenv('QT_QPA_PLATFORM', 'offscreen')
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, tmp_path, monkeypatch):
    monkeypatch.setattr(main, 'QWebEngineView', View)
    # Prevent both automatic launch and any real socket traffic.
    monkeypatch.setattr(studio, 'QTimer', MagicMock())
    monkeypatch.setattr(studio, 'socket', MagicMock())
    monkeypatch.setattr(studio, 'MacLayer', MagicMock())
    monkeypatch.setattr(studio, 'ContextLink', MagicMock())
    monkeypatch.setattr(studio, 'QProcess', lambda parent: MagicMock())
    w = studio.MobileWindow(tmp_path)
    monkeypatch.setattr(studio, 'QProcess', QProcess)
    w.proc.state.return_value = QProcess.ProcessState.NotRunning
    w.timer.stop()
    w.socket.getsockname.return_value = ('127.0.0.1', 4567)
    try:
        yield w
    finally:
        w.close()
        app.processEvents()


def connect(w):
    w.toggle_viewer()
    assert 'mobile' in w.proc.start.call_args.args[1]
    w.message('ready 65536')
    assert w.endpoint is None
    w.message('ready 1234')
    assert w.endpoint == ('127.0.0.1', 1234)
    w.got_context(17)
    assert not w.connected
    w.message('warmup {"stable":8}')
    w.message('drawn')
    assert w.warmup['stable'] == 8 and w.connected and w.embedded()
    w.surface.layer.attach.assert_called_once_with(w.surface, 17)


def test_camera_and_drive_survive_display_transitions(window):
    w = window
    connect(w)
    w.message('play')
    assert w.running
    w.message('keys W+')
    assert w.remote
    w.message('release')
    assert not w.remote
    before = w.belt.isChecked()
    w.message('belt')
    assert w.belt.isChecked() != before
    for mode in ['belt', 'orbit', 'free', 'fixed', 'fpv', 'top', 'follow']:
        w.cycle_camera()
        assert w.surface.mode == mode
    w.camera_setting('distance', 8)
    w.camera_setting('pitch', 27)
    assert w.surface.distance == 8 and w.surface.elevation == pytest.approx(math.radians(27))
    w.surface.adjust(.25, .2, .1)
    w.follow()
    assert w.surface.yaw == 0 and w.running
    exposure = w.exposure
    w.set_covered(True)
    w.set_covered(True)
    w.set_covered(False)
    assert w.exposure == exposure + 2
    w.publish()
    frame = json.loads(w.socket.sendto.call_args.args[0])
    assert frame[6]['exposure'] == w.exposure
    assert frame[6]['camera'][3] == 'follow'
    w.proc.canReadLine.side_effect = [True, True, False]
    w.proc.readLine.side_effect = [b'AQUA beat', b'AQUA stats {"fps":59.6}']
    w.read_output()
    assert w.fps.text() == 'Godot 60 FPS'
    w.message('keys W')
    w.last_seen -= 1
    w.poll()
    assert not w.remote
    w.last_seen -= 10
    w.poll()
    w.proc.kill.assert_called_once()
    w.select_camera('belt')
    w.finished()
    assert not w.connected and w.camera.findData('belt') == -1
    assert w.endpoint is None and w.scene_widget() is w.web


def test_transport_failure_and_retry(window):
    w = window
    w.link.start.side_effect = OSError("no channel")
    w.toggle_viewer()
    assert not w.connected and 'no channel' in w.reason
    w.proc.start.assert_not_called()
    w.link.start.side_effect = None
    w.toggle_viewer()
    w.surface.layer.attach.side_effect = RuntimeError("unavailable")
    w.message('ready 2048')
    w.message('drawn')
    w.got_context(9)
    assert not w.connected and w.reason == 'unavailable'
    w.proc.kill.assert_called_once()
    w.proc.readAllStandardError.return_value = b'ERROR ' + b'x'*600
    w.read_errors()
    assert len(w.reason) == 450
    w.proc.errorString.return_value = 'missing binary'
    w.failed(QProcess.ProcessError.FailedToStart)
    assert 'missing binary' in w.reason and w.endpoint is None


def test_trackpad_pan_and_camera_bounds(app):
    s = mac_view.Surface(None)
    s.options = dict(autoCenter=True, sensitivity=100)
    s.resize(600, 300)
    wheel = QWheelEvent(QPointF(), QPointF(), QPoint(10, -20), QPoint(),
                        Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                        Qt.ScrollPhase.ScrollUpdate, False)
    s.wheelEvent(wheel)
    assert s.yaw < 0 and s.distance > 5 and s.center_timer.isActive()
    pointer = MagicMock()
    pointer.button.return_value = pointer.buttons.return_value = Qt.MouseButton.LeftButton
    pointer.position.side_effect = [QPointF(0, 0), QPointF(30, 20), QPointF(30, 20)]
    pointer.modifiers.return_value = Qt.KeyboardModifier.ShiftModifier
    s.mousePressEvent(pointer)
    s.mouseMoveEvent(pointer)
    assert s.pan_x > 0 and s.pan_z < 0
    s.auto_center()
    assert s.pan_x > 0
    s.mouseReleaseEvent(pointer)
    s.auto_center()
    assert s.pan_x == s.pan_z == s.yaw == 0
    for kind in ('Rotate', 'Zoom', 'Pan', 'SmartZoom'):
        gesture = SimpleNamespace(type=lambda: mac_view.QEvent.Type.NativeGesture,
                                  gestureType=lambda: getattr(Qt.NativeGestureType, kind+'NativeGesture'),
                                  value=lambda: 10, delta=lambda: QPointF(2, 3))
        assert s.event(gesture)
    assert s.distance == 5 and s.yaw == 0
    s.adjust(dy=10, zoom=-100)
    assert s.distance == 1.5 and s.elevation == pytest.approx(math.radians(89))
    s.close()


def test_fragmented_context_requires_matching_process(app):
    def packet(name, number):
        blob = (struct.pack('<4I', 28, 3, 4, len(name)) + name.ljust((len(name)+3)//4*4, b"\x00") +
                struct.pack('<6I', 2, 1, 28, 1, 2, number))
        return struct.pack('<I', len(blob)) + blob

    proc = QProcess()
    link = mac_view.ContextLink(proc)
    proc.processId = lambda: 17
    values = []
    link.context.connect(values.append)
    peer = MagicMock()
    link.hasPendingConnections = MagicMock(side_effect=[True, False])
    link.nextPendingConnection = lambda: peer
    context = packet(b'game_view:set_context_id', 52)
    peer.readAll.side_effect = [packet(b'set_pid', 18) + context,
                                packet(b'set_pid', 17) + context[:9], context[9:],
                                struct.pack('<I', 9*1024*1024)]
    link.accept_peer()
    link.read()
    assert values == []
    link.read()
    assert values == [52]
    link.read()
    assert link.peer is None
    peer.abort.assert_called_once()


@pytest.mark.parametrize('flipped, expected_y', [(True, 40), (False, 400)])
def test_layer_scales_and_centers_without_stretching(flipped, expected_y):
    layer = object.__new__(mac_view.MacLayer)
    layer.host, layer.transaction, layer.flipped = 1, 2, flipped
    layer.send = MagicMock()
    layer.resize(640, 440)
    position = layer.send.call_args_list[2].args[-1]
    transform = layer.send.call_args_list[3].args[-1]
    assert (position.x, position.y) == (0, expected_y)
    assert (transform.a, transform.d) == (1, -1 if flipped else 1)
    layer.detach()
    assert layer.host is None


def test_record_seek_export_and_live(window, monkeypatch, tmp_path):
    import csv
    w = window
    w.record_toggle()
    for t in (1., 2.):
        w.db.append(dict(w.state, t=t, distance=t*3))
    w.record_toggle()
    w.switch(9)
    w.load_session()
    assert w.position.maximum() == 2
    assert not w.record.isEnabled() and not w.buttons[0].isEnabled()
    w.seek(2)
    assert w.state['distance'] == 6
    w.toggle()
    assert w.running and w.position.value() == 0
    w.poll()
    assert w.state['t'] == 1
    w.seek(2)
    w.next_replay = 0
    w.poll()
    assert not w.running
    csv_path, pdf_path = tmp_path/'session.csv', tmp_path/'mission.pdf'
    choose = MagicMock(side_effect=[(str(csv_path), ''), (str(pdf_path), ''), ('', '')])
    monkeypatch.setattr(main.QFileDialog, 'getSaveFileName', choose)
    w.csv()
    w.pdf()
    w.pdf()  # cancelled
    with csv_path.open(encoding='utf-8-sig') as f:
        assert [float(row['distance']) for row in csv.DictReader(f)] == [0, 3, 6]
    assert pdf_path.read_bytes().startswith(b'%PDF')
    w.live()
    assert not w.replay and all(button.isEnabled() for button in w.buttons)


def test_route_import_edit_start_and_reset(window, tmp_path, monkeypatch):
    w = window
    w.switch(2)
    route = tmp_path/'plan.geojson'
    chooser = MagicMock(return_value=(str(route), ''))
    warning = MagicMock()
    monkeypatch.setattr(main.QFileDialog, 'getOpenFileName', chooser)
    monkeypatch.setattr(main.QMessageBox, 'warning', warning)
    w.replace([])
    w.planner.setCurrentIndex(w.planner.findData('astar'))
    w.navigate()
    assert not w.running
    route.write_text('{"type":"Point","coordinates":[]}')
    w.open_route()
    warning.assert_called_once()
    assert not w.points
    lat, lon = w.cfg['origin']
    route.write_text(json.dumps(dict(type='LineString', coordinates=[[lon, lat]])))
    w.open_route()
    w.pick(4, 5)
    assert w.points == [[0, 0], [4, 5]]
    w.navigate()
    assert w.active_mode == 'astar' and w.running
    w.reset()
    w.switch(2)
    w.planner.setCurrentIndex(w.planner.findData('lawn'))
    w.pick(8, 9)
    w.pick(7, 5)
    assert w.corner == (8, 9)
    w.pick(-2, -4)
    assert not w.corner and w.cfg['area'] == [-2, -4, 8, 9]
    w.waste()
    assert w.active_mode == 'waste'
    w.step_test()
    assert w.points == [[27, 0]] and w.controls['wind'].value() == 0
    w.controls['kp'].setValue(0)
    w.restore_gains()
    assert w.controls['kp'].value() == main.CONFIG['kp']


def test_calibration_profile_requires_matching_geometry(window, tmp_path, monkeypatch):
    import lab
    w = window
    samples, profile = tmp_path/'samples.csv', tmp_path/'model.json'
    lab.synthetic(samples, w.cfg)
    monkeypatch.setattr(main.QFileDialog, 'getOpenFileName', lambda *_: (str(samples), ''))
    monkeypatch.setattr(main.QFileDialog, 'getSaveFileName', lambda *_: (str(profile), ''))
    warning = MagicMock()
    monkeypatch.setattr(main.QMessageBox, 'warning', warning)
    w.lab.import_data()
    assert w.lab.process.waitForFinished(30000)
    assert w.lab.export.isEnabled()
    w.lab.save()
    fit = json.loads(profile.read_text())
    assert fit['validation'] == 500
    generation = w.generation
    w.cfg['mass'] += 1
    w.lab.apply_profile()
    warning.assert_called_once()
    assert w.generation == generation
    w.cfg['mass'] = fit['mass']
    w.lab.apply_profile()
    assert w.generation == generation + 1 and w.cfg['hydro'] == fit['hydro']
