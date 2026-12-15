"""Opt-in desktop launcher. The original Studio and its data stay independent."""
import json
import math
import os
import socket
import sys
import time
from pathlib import Path

from main import QApplication, Window, configure_display, VERSION
from PySide6.QtCore import Qt, QProcess, QTimer
from PySide6.QtWidgets import QPushButton
from drive_ui import drive_mix
from simulation import MODES
from .run import packet
from .mac_view import ContextLink, MacLayer, Surface

HERE = Path(__file__).resolve().parent
if getattr(sys,'frozen',False):
    contents=Path(sys.executable).resolve().parents[1]
    HERE=contents/'Resources/renderer_lab'
    GODOT=contents/'Helpers/Godot.app/Contents/MacOS/Godot'
else:
    GODOT=Path('/Applications/Godot.app/Contents/MacOS/Godot')
DRIVE = {name: getattr(Qt.Key, 'Key_' + name) for name in 'WASD'}


def encode(state, seq, session, running, fps, follow, camera=None, exposure=0):
    cfg = state['cfg']
    amplitude = (.009, .047, .095)[cfg['wave']]
    frame = packet(state, seq, 0, amplitude)
    frame.append(dict(
        session=session, generation=state['generation'], running=running,
        camera=camera, exposure=exposure, fps=fps, follow=follow, speed=state['speed'], battery=state['battery'],
        count=state['count'], total=cfg['trash_count'], belt=state['belt'],
        travel=state.get('belt_travel',0.), cargo=state.get('belt_cargo',[]),
        mode=MODES.get(state['mode'], state['mode']), status=state['status'],
        route=(state['route'] or (state['waypoints'] if state['mode']=='manual' else []))[:256],
        target=state['target'], visibility=cfg['visibility'], environment=cfg['environment'],
        amplitude=amplitude))
    return json.dumps(frame, separators=(',', ':'), allow_nan=False).encode()


class MobileWindow(Window):
    scene = 'res://Live.tscn'

    def __init__(self, data=None):
        self.connected = False
        self.remote = False
        self.follow_id = 0
        self.exposure = 0
        self.seq = 0
        self.frame_samples = []
        self.endpoint = None
        self.sent = None
        self.closing = False
        self.reason = ''
        super().__init__(data)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle(f'AquaSim Studio {VERSION}  ·  Godot Mobile')
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.socket.bind(('127.0.0.1', 0))
        self.socket.setblocking(False)
        self.proc = QProcess(self)
        self.proc.readyReadStandardOutput.connect(self.read_output)
        self.proc.readyReadStandardError.connect(self.read_errors)
        self.proc.finished.connect(self.finished)
        self.proc.errorOccurred.connect(self.failed)
        self.link = ContextLink(self.proc)
        self.link.context.connect(self.got_context)
        self.surface = Surface(self.stack)
        self.surface.options=self.camera_options
        self.surface.reset()
        self.stack.addWidget(self.surface)
        self.surface.installEventFilter(self.scene_input)
        self.surface.changed.connect(self.camera_changed)
        self.viewer = QPushButton()
        self.t.caption(self.viewer,'Godot aç')
        self.viewer.setObjectName('tool')
        self.viewer.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.viewer.clicked.connect(self.toggle_viewer)
        self.head.layout().insertWidget(2, self.viewer)
        QTimer.singleShot(0, self.toggle_viewer)

    def toggle_viewer(self):
        if self.closing:
            return
        if self.proc.state()!=QProcess.ProcessState.NotRunning:
            self.reason = ''
            self.stop_remote()
            self.proc.terminate()
            return
        self.started = time.monotonic()
        self.reason = ''
        self.frame_samples.clear()
        self.warmup={}
        self.t.caption(self.viewer,'Açılıyor…')
        self.t.tip(self.viewer,'Godot Mobile başlatılıyor')
        self.context_id = None
        self.drawn = False
        try:
            self.surface.layer=MacLayer()
            uri=self.link.start()
            number=self.surface.layer.window_number(self)
        except (RuntimeError,OSError) as exc:
            self.reason=str(exc)
            self.finished()
            return
        self.proc.start(str(GODOT), ['--embedded','--disable-vsync','--wid',str(number),'--editor-pid',str(os.getpid()),
            '--remote-debug',uri,'--resolution','1280x720','--path',str(HERE/'godot'),'--rendering-method',
            'mobile', '--audio-driver', 'Dummy', self.scene, '--', str(self.socket.getsockname()[1])])

    def got_context(self, ident):
        self.context_id=ident
        self.try_attach()

    def try_attach(self):
        if not self.drawn or not self.context_id or self.connected or self.closing:
            return
        try:
            self.surface.layer.attach(self.surface,self.context_id)
        except RuntimeError as exc:
            self.reason=str(exc)
            self.proc.kill()
            return
        self.connected=True
        self.camera.insertItem(1,self.t('Konveyör'),'belt')
        self.camera.setItemData(1,'Konveyör',Qt.ItemDataRole.UserRole+1)
        self.t.caption(self.viewer,'Three.js')
        self.t.tip(self.viewer,'Godot görünümünden Three.js’e dön')
        self.choose_view()

    def camera_changed(self):
        self.sent=None

    def read_errors(self):
        msg = bytes(self.proc.readAllStandardError()).decode(errors='replace')
        print(msg, file=sys.stderr, end='')
        if 'ERROR' in msg:
            self.reason = msg[-450:]

    def failed(self, error):
        if error==QProcess.ProcessError.FailedToStart:
            self.reason = self.t('Godot açılamadı. ') + self.proc.errorString()
            self.finished()

    def finished(self, *_):
        self.stop_remote()
        self.link.stop()
        if self.surface.layer:
            self.surface.layer.detach()
        self.connected = False
        self.endpoint = None
        self.sent = None
        if not self.closing:
            belt=self.camera.findData('belt')
            if belt>=0:
                if self.camera.currentIndex()==belt:
                    self.camera.setCurrentIndex(0)
                self.camera.removeItem(belt)
                if self.last_camera=='belt':
                    self.last_camera='follow'
            self.t.caption(self.viewer,'Godot aç' if not self.reason else 'Godot tekrar dene')
            self.t.tip(self.viewer,self.reason or 'Godot Mobile penceresini aç')
            self.choose_view()

    def read_output(self):
        while self.proc.canReadLine():
            line = bytes(self.proc.readLine()).decode(errors='replace').strip()
            if line.startswith('AQUA '):
                self.message(line[5:])
            elif line:
                print(line, flush=True)

    def message(self, msg):
        # Only the child process pipe can submit keys. UDP carries scene data out.
        if self.closing:
            return
        op, _, value = msg.partition(' ')
        now = time.monotonic()
        if op=='ready' and value.isdecimal() and 0<int(value)<65536 and not self.endpoint:
            self.endpoint = ('127.0.0.1', int(value))
            self.last_seen = now
            self.last_send = 0.
            self.publish()
            return
        if not self.endpoint:
            return
        if op=='warmup':
            self.warmup=json.loads(value)
        elif op=='drawn':
            self.drawn = True
            self.try_attach()
        elif op=='beat':
            self.last_seen = now
        elif op=='stats':
            info = json.loads(value)
            self.frame_samples.append(info)
            del self.frame_samples[:-600]
            if self.embedded():
                self.fps.setText(f"Godot {info['fps']:.0f} FPS")
            self.panel_cadence.sample(info['fps'], self.fps_limit)
        elif op=='release':
            self.stop_remote()
        elif self.connected and not self.replay and not QApplication.activeModalWidget():
            if op=='halt':
                self.halt()
            elif op=='play':
                self.toggle()
            elif op=='belt':
                self.belt.toggle()
            elif op=='keys' and self.running:
                if not value or set(value)-set('WASD+'):
                    return
                keys = {DRIVE[k] for k in value if k in DRIVE}
                if keys and not self.keys:
                    self.remote = True
                    self.drive(*drive_mix(keys, '+' in value))

    def stop_remote(self):
        if self.remote:
            self.remote = False
            self.drive(0, 0)

    def release_held(self):
        self.remote = False
        super().release_held()

    def set_running(self, on):
        if not on:
            self.stop_remote()
        super().set_running(on)

    def focus_changed(self, state):
        if state==Qt.ApplicationState.ApplicationActive:
            self.stop_remote()
        super().focus_changed(state)

    def set_covered(self,covered):
        if self.covered!=covered:
            self.exposure+=1
            self.sent=None
        super().set_covered(covered)

    def embedded(self):
        return self.connected and self.page!=2 and self.camera.currentData() in ('follow','top','orbit','belt','free','fixed','fpv')

    def is_map(self):
        return not self.embedded() and super().is_map()

    def scene_widget(self):
        return self.surface if self.embedded() else self.web

    def choose_view(self, *_):
        super().choose_view()
        if self.embedded():
            if self.surface.mode!=self.camera.currentData():
                self.surface.mode=self.camera.currentData()
                self.surface.reset()
            self.fps.setText('Godot Mobile')
            self.place_hud()

    def cycle_camera(self):
        if not self.connected:
            return super().cycle_camera()
        modes=['follow','belt','orbit','free','fixed','fpv','top']
        current=self.camera.currentData()
        self.select_camera(modes[(modes.index(current)+1)%len(modes)] if current in modes else 'follow')

    def camera_setting(self,key,value):
        super().camera_setting(key,value)
        if key=='distance':
            self.surface.distance=value
        elif key=='pitch':
            self.surface.elevation=math.radians(value)
        self.camera_changed()

    def follow(self):
        if self.connected:
            self.follow_id+=1
            self.surface.reset()
        super().follow()

    def publish(self):
        now = time.monotonic()
        motion = self.worker.motion
        s = self.state
        if self.replay or not self.running or not motion or motion[0] is not self.last or s['generation']!=self.generation:
            motion = None
        camera = self.surface.controls(self.rear)
        signature = (id(s), id(motion), self.running, self.replay, self.fps_limit, self.follow_id,camera)
        if signature==self.sent and now-self.last_send<.16:
            return
        if motion:
            s = s | motion[1]
        self.seq += 1
        frame = encode(s, self.seq, self.replay or 0, self.running, self.fps_limit, self.follow_id, camera, self.exposure)
        try:
            self.socket.sendto(frame, self.endpoint)
        except OSError:
            return  # A delayed viewer never stalls the simulation.
        self.sent = signature
        self.last_send = now

    def live_manual_scene(self,s):
        # The hidden WebEngine view supplies only the 5 Hz camera. Godot
        # obtains the 50 Hz manual poses independently through publish().
        return not self.embedded() and super().live_manual_scene(s)

    def poll(self):
        if self.embedded() and self.running and not self.covered:
            self.panel_cadence.observe_poll(time.monotonic())
        else:
            self.panel_cadence.last_poll=None
        super().poll()
        if self.closing:
            return
        now = time.monotonic()
        if self.endpoint:
            if now-self.last_seen>.45:
                self.stop_remote()
            if (not self.connected and now-self.started>35) or now-self.last_seen>(6 if self.connected else 30):
                self.reason = 'Godot yanıt vermedi. Three.js görünümüne dönüldü.'
                self.proc.kill()
                return
            self.publish()
        elif self.proc.state()==QProcess.ProcessState.Running and now-self.started>35:
            self.reason = 'Godot zamanında başlamadı.'
            self.proc.kill()

    def closeEvent(self, event):
        self.closing = True
        self.stop_remote()
        if self.proc.state()!=QProcess.ProcessState.NotRunning:
            self.proc.terminate()
            if not self.proc.waitForFinished(1000):
                self.proc.kill()
                self.proc.waitForFinished(1000)
        self.socket.close()
        # Release WebEngine resources while Qt still owns a valid window surface.
        self.timer.stop()
        self.webpage.setVisible(False)
        self.webpage.setWebChannel(None)
        from shiboken6 import delete
        delete(self.web)
        super().closeEvent(event)


if __name__=='__main__':
    configure_display()
    app = QApplication(sys.argv)
    app.setApplicationName('AquaSim Studio Godot')
    app.setStyle('Fusion')
    window = MobileWindow()
    window.show()
    sys.exit(app.exec())
