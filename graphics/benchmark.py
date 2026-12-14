"""Isolated Three.js / Qt Quick 3D renderer comparison. See README.md."""
import argparse
import base64
import json
import math
import os
from pathlib import Path
import resource
import statistics
import sys
import time

from PySide6.QtCore import QObject, QTimer, QUrl, Qt, Signal, Slot, QSize, QBuffer, QIODevice
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from engine import Engine
from sensors import Sensors

COUNTS = dict(S1=(0,0), S2=(10,3), S3=(35,7), S4=(100,20),
              S5=(100,20), S6=(100,20), S7=(35,7), S8=(100,20))


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backend', choices=['web','metal'], default='web')
    parser.add_argument('--scenario', choices=COUNTS, default='S3')
    parser.add_argument('--seconds', type=float)
    parser.add_argument('--profile', choices=['eco','balanced','quality'], default='quality')
    parser.add_argument('--fps', type=int, choices=[24,30,45,60], default=60)
    parser.add_argument('--check', action='store_true', help='Load the QML tree without showing a window')
    parser.add_argument('--shot', type=Path, help='Optional PNG destination')
    args = parser.parse_args()
    if args.seconds is None:
        args.seconds = 600 if args.scenario=='S8' else 10
    if not 1 <= args.seconds <= 3600:
        parser.error('Use 1–3600 seconds')
    if args.check and args.backend!='metal':
        parser.error('--check requires --backend metal')
    if args.backend=='metal' and (args.profile!='quality' or args.fps!=60):
        parser.error('Metal prototype uses the display cadence and native quality')
    return args


class Run(QObject):
    frame = Signal(str)
    gesture = Signal(str,float,float)

    def __init__(self, args):
        super().__init__()
        self.args = args
        self.web = args.backend == 'web'
        self.capture = args.scenario in ('S5','S8')
        count, obstacles = COUNTS[args.scenario]
        self.engine = Engine(dict(seed=42, trash_count=count, obstacle_count=obstacles,
                                  environment='pool' if args.scenario=='S1' else 'lake',
                                  visibility='day', geometric=False))
        self.sensors = Sensors(self.engine.cfg)
        self.stamps = []
        self.grabber = None
        self.images = self.scans = 0
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.updates = 0
        self.timer.timeout.connect(self.update)
        self.started = self.measure = None
        self.backend = 'WebEngine'
        if self.web:
            from PySide6.QtWebChannel import QWebChannel
            from PySide6.QtWebEngineWidgets import QWebEngineView
            self.window = QWebEngineView()
            self.channel = QWebChannel(self)
            self.channel.registerObject('bridge', self)
            self.page = self.window.page()
            self.page.setWebChannel(self.channel)
            # Keep the application scheduler and geometry. Expose its receive
            # callback locally so both prototypes consume one update per 50 ms.
            index = ROOT/'web/index.html'
            js = (ROOT/'web/scene.js').read_text(encoding='utf-8')
            js = js.replace('bridge.frame.connect(receive);','window.aquaBenchmark=receive;')
            page = index.read_text(encoding='utf-8').replace('<script src="scene.js"></script>',
                                                          '<script>'+js+'</script>')
            self.window.setHtml(page,QUrl.fromLocalFile(str(index)))
        else:
            from PySide6.QtQuick import QQuickView
            self.window = QQuickView()
            self.window.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
            self.window.setSource(QUrl.fromLocalFile(str(ROOT/'graphics/Scene.qml')))
            if self.window.status()!=QQuickView.Status.Ready:
                raise RuntimeError('QML scene failed to load')
            self.scene = self.window.rootObject()
            self.window.frameSwapped.connect(self.swap, Qt.ConnectionType.QueuedConnection)
            self.send(0)
        self.window.resize(1280,720)
        label = self.window.setWindowTitle if self.web else self.window.setTitle
        label(f'AquaSim  /  {args.backend}  /  {args.scenario}')

    @Slot()
    def swap(self):
        if self.measure is not None:
            self.stamps.append(time.monotonic()*1000)

    @Slot(bool)
    def ready(self, ok):
        if not ok:
            print('Renderer unavailable', file=sys.stderr)
            QApplication.exit(2)
            return
        if self.started is not None:
            return
        self.started = time.monotonic()
        self.timer.start(50)
        self.window.requestActivate() if not self.web else self.window.activateWindow()
        self.update()
        QTimer.singleShot(2000,self.start_measurement)

    @Slot(float)
    def fps(self, rate):
        print(f"Rendered {rate:.1f} fps, {self.updates} updates",file=sys.stderr)

    @Slot(str)
    def renderTiming(self, raw):
        if self.measure is not None:
            self.stamps.extend(json.loads(raw))

    @Slot(str)
    def cameraFrame(self, url):
        self.consume(base64.b64decode(url.split(',')[-1]))

    def consume(self, jpg):
        self.sensors.sample(self.engine.state, [], jpg)
        if self.measure is not None:
            self.images += 1

    def grab_camera(self):
        if self.grabber is not None:
            return
        item = self.scene.findChild(QObject,'sensor')
        self.grabber = item.grabToImage(QSize(320,180))
        if self.grabber:
            self.grabber.ready.connect(self.got_image)

    @Slot()
    def got_image(self):
        buf=QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        if self.grabber.image().save(buf,'JPEG',91):
            self.consume(bytes(buf.data()))
        self.grabber=None

    def send(self, t):
        s = self.engine.state
        s.update(t=t, x=6*math.sin(t/6), y=6-6*math.cos(t/6), yaw=t/6,
                 speed=1., belt=True, cfg=self.engine.cfg, generation=0, session=0,
                 playing=True, capture=self.capture, profile=self.args.profile,
                 fpsLimit=self.args.fps, camera='follow')
        if self.web:
            self.page.runJavaScript("window.aquaBenchmark("+json.dumps(json.dumps(s))+")")
            if self.args.scenario=='S7':
                self.gesture.emit('rotate',2.25,0.)
        else:
            if t==0:
                self.scene.setProperty('debris',s['trash'])
                self.scene.setProperty('obstacles',s['obstacles'])
                self.scene.setProperty('pool',self.args.scenario=='S1')
                self.scene.setProperty('orbit',self.args.scenario=='S7')
                self.scene.setProperty('capture',self.capture)
            self.scene.setProperty('clockTime',float(t))

    @Slot()
    def update(self):
        self.updates += 1
        t = time.monotonic()-self.started
        self.send(t)
        if self.capture:
            self.sensors.sample(self.engine.state, [])
            self.scans += 1
            if not self.web and self.scans%4==1:
                self.grab_camera()

    def start_measurement(self):
        if not self.web:
            self.backend = self.window.rendererInterface().graphicsApi().name
            if self.backend!='Metal':
                print('Expected Metal, got '+self.backend, file=sys.stderr)
                QApplication.exit(2)
                return
        self.cpu = time.process_time()
        self.images = self.scans = 0
        self.measure = time.monotonic()
        QTimer.singleShot(round(1000*self.args.seconds), self.finish)

    def finish(self):
        duration = time.monotonic()-self.measure
        self.timer.stop()
        self.measure = None
        stamps = self.stamps.copy()
        intervals = sorted(b-a for a,b in zip(stamps,stamps[1:]))
        if len(intervals)<2 or (self.capture and not self.images):
            print('Too few frames or missing camera capture', file=sys.stderr)
            QApplication.exit(3)
            return
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        result = dict(backend=self.backend, scenario=self.args.scenario,
                      resolution=[self.window.width(),self.window.height()],
                      scale=self.window.devicePixelRatio(), profile=self.args.profile,
                      seconds=round(duration,2), samples=len(intervals),
                      fps=round(1000/statistics.mean(intervals),2),
                      median_ms=round(statistics.median(intervals),2),
                      p95_ms=round(intervals[int(.95*len(intervals))],2),
                      p99_ms=round(intervals[int(.99*len(intervals))],2),
                      low1_fps=round(1000/statistics.mean(intervals[-max(1,math.ceil(len(intervals)*.01)):]),2),
                      over_100ms=sum(dt>100 for dt in intervals),
                      over_33ms=sum(dt>1000/30+.01 for dt in intervals),
                      main_cpu_pct=round(100*(time.process_time()-self.cpu)/duration,1),
                      main_peak_mib=round(rss/(1024**2 if sys.platform=='darwin' else 1024),1),
                      camera_frames=self.images)
        print(json.dumps(result),flush=True)
        if self.args.shot:
            image = self.window.grab() if self.web else self.window.grabWindow()
            if not image.save(str(self.args.shot)):
                raise OSError('Could not save PNG')
        QApplication.quit()


def main():
    args = arguments()
    if args.backend=='metal':
        from PySide6.QtQuick import QQuickWindow, QSGRendererInterface
        from PySide6.QtQuick3D import QQuick3D
        from PySide6.QtGui import QSurfaceFormat
        QQuickWindow.setGraphicsApi(QSGRendererInterface.GraphicsApi.Metal)
        QSurfaceFormat.setDefaultFormat(QQuick3D.idealSurfaceFormat())
    else:
        from PySide6.QtWebEngineWidgets import QWebEngineView
    app = QApplication([])
    run = Run(args)
    if args.check:
        app.processEvents()
        print('QML loaded. GPU untested.')
        return 0
    if args.scenario=='S6':
        run.window.showFullScreen()
    else:
        run.window.show()
    if not run.web:
        QTimer.singleShot(0, lambda: run.ready(True))
    QTimer.singleShot(int((args.seconds+25)*1000), lambda: app.exit(4))
    return app.exec()


if __name__=='__main__':
    sys.exit(main())
