"""Isolated 1280 x 720 Qt Quick 3D and Three.js clients for one simulation stream."""
import base64
import json
import os
import socket
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE.parent/'build/renderer-lab/data'
mode, dst = sys.argv[1:3]
out = Path(dst)
if mode=='three':
    os.environ['QSG_RHI_BACKEND']=os.environ['QT_WIDGETS_RHI_BACKEND']='opengl'
else:
    os.environ['QSG_RHI_BACKEND']='metal'
    # Keep the benchmark callbacks and Qt Quick's synchronization on one thread.
    os.environ['QSG_RENDER_LOOP']='basic'
from PySide6.QtCore import Qt, QTimer, QUrl, Slot, Signal, QObject, Property, QByteArray
from PySide6.QtGui import QVector3D
from PySide6.QtWidgets import QApplication

app=QApplication([])
sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
sock.bind(('127.0.0.1',0))
sock.setblocking(False)
marks=[]
latest=None
sync=None
hidden=[]
captured=False
start=time.monotonic()

def info_state():
    handle=window.windowHandle() if mode=='three' else window
    exposed=handle.isExposed()
    if not hidden or hidden[-1][1]!=exposed:
        hidden.append([time.time()*1000,exposed])

class Control(QObject):
    frame=Signal(str)
    @Slot()
    def ready(self):
        (out/'ready').write_text(str(sock.getsockname()[1]))
    @Slot(str)
    def image(self,payload):
        path=out/('end.png' if (out/'scene.png').exists() else 'scene.png')
        path.write_bytes(base64.b64decode(payload.split(',')[1]))
    @Slot(str)
    def finish(self,raw):
        payload=json.loads(raw)
        payload['info']['exposure']=hidden
        (out/'result.json').write_text(json.dumps(payload))
        app.quit()

ctrl=Control()
if mode=='three':
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWebChannel import QWebChannel
    window=QWebEngineView()
    window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    channel=QWebChannel(window)
    channel.registerObject('control',ctrl)
    window.page().setWebChannel(channel)
    window.load(QUrl.fromLocalFile(str(HERE/'Three.html')))
else:
    import numpy as np
    from PySide6.QtQuick import QQuickView
    from PySide6.QtQuick3D import QQuick3DGeometry
    from PySide6.QtQml import qmlRegisterType
    assets=json.loads((DATA/'meshes.json').read_text())
    class Mesh(QQuick3DGeometry):
        name=''
        def build(self,key):
            if not key or self.name==key:return
            self.name=key
            size,count=assets[key]
            data=(DATA/(key+'.bin')).read_bytes()
            vals=np.frombuffer(data[:40*size],dtype='f4')
            pts=vals[:3*size].reshape(-1,3)
            verts=np.column_stack([pts,vals[3*size:6*size].reshape(-1,3),vals[6*size:].reshape(-1,4)])
            self.clear()
            self.setStride(40)
            self.setPrimitiveType(self.PrimitiveType.Triangles)
            self.setVertexData(QByteArray(verts.tobytes()))
            self.setIndexData(QByteArray(data[40*size:]))
            self.setBounds(QVector3D(*pts.min(axis=0)),QVector3D(*pts.max(axis=0)))
            sem=self.Attribute.Semantic
            typ=self.Attribute.ComponentType
            for attr,offset in [(sem.PositionSemantic,0),(sem.NormalSemantic,12),(sem.ColorSemantic,24)]:
                self.addAttribute(attr,offset,typ.F32Type)
            self.addAttribute(sem.IndexSemantic,0,typ.U32Type)
            self.update()
        key=Property(str,lambda self:self.name,build)
    qmlRegisterType(Mesh,'AquaLab',1,0,'LakeMesh')
    window=QQuickView()
    window.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
    window.rootContext().setContextProperty('assetRoot',DATA.as_uri()+'/')
    window.setSource(QUrl.fromLocalFile(str(HERE/'Lake.qml')))
    root=window.rootObject()
    if root is None:sys.exit(3)
    def before():
        global sync
        sync=latest
    def drawn():
        if sync and sync[0]>=0:marks.append([time.time()*1000,*sync[:2]])
    window.beforeSynchronizing.connect(before,Qt.ConnectionType.DirectConnection)
    window.frameSwapped.connect(drawn,Qt.ConnectionType.DirectConnection)
    QTimer.singleShot(500,ctrl.ready)

def drain():
    global latest,captured
    packet=None
    while True:
        try:packet=sock.recv(65535)
        except BlockingIOError:break
    if not packet:return
    raw=packet.decode()
    f=json.loads(raw)
    if mode=='three':
        ctrl.frame.emit(raw)
    elif f[0]==-3:
        latest=None
        window.grabWindow().save(str(out/'end.png'))
        ctrl.finish(json.dumps(dict(info=info,frames=marks)))
    else:
        latest=f
        root.applyState(raw)
        if f[0]==-2 and not captured:
            captured=True
            im=window.grabWindow()
            im.save(str(out/'scene.png'))
            info.update(size=[im.width(),im.height()],driver=str(window.rendererInterface().graphicsApi()))

ratio=app.primaryScreen().devicePixelRatio()
window.resize(round(1280/ratio),round(720/ratio))
(window.setWindowTitle if mode=='three' else window.setTitle)('AquaSim · '+mode+' · Grafik testi')
window.show()
info=dict(method=mode)
timer=QTimer(timerType=Qt.TimerType.PreciseTimer)
timer.timeout.connect(drain)
timer.start(3)
exposure=QTimer()
exposure.timeout.connect(info_state)
exposure.start(100)
QTimer.singleShot(180000,lambda:app.exit(5))
sys.exit(app.exec())
