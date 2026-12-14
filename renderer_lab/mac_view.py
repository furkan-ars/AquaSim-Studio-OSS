"""Present Godot 4.8's embedded Mac surface in the Qt scene area.

The remote layer and the debugger handshake are macOS/Godot implementation
details. Do not start a standalone window if the local host isn't available.
"""
import ctypes as c
import math
import struct

from PySide6.QtCore import QEvent, Qt, Signal, QTimer
from PySide6.QtNetwork import QHostAddress, QTcpServer
from PySide6.QtWidgets import QWidget


def integer_message(packet):
    """Read only the two scalar notices we expect. Never decode arbitrary objects."""
    if len(packet)<16:
        return None
    array, count, tag, length=struct.unpack_from('<4I',packet)
    if (array,count,tag)!=(28,3,4) or length>32:
        return None
    key=packet[16:16+length]
    if key not in (b'set_pid', b'game_view:set_context_id'):
        return None
    offset=16+((length+3)&~3)
    if len(packet)-offset not in (24,28):
        return None
    thread_type,thread,args,n,kind=struct.unpack_from('<5I',packet,offset)
    if (thread_type,args,n)!=(2,28,1) or kind not in (2,65538):
        return None
    return key, int.from_bytes(packet[offset+20:],'little') & 0xffffffff


class ContextLink(QTcpServer):
    context = Signal(object)

    def __init__(self,process):
        super().__init__(process)
        self.process=process
        self.peer=None
        self.newConnection.connect(self.accept_peer)

    def start(self):
        self.stop()
        if not self.listen(QHostAddress.SpecialAddress.LocalHost,0):
            raise RuntimeError(self.errorString())
        return 'tcp://127.0.0.1:'+str(self.serverPort())

    def accept_peer(self):
        while self.hasPendingConnections():
            conn=self.nextPendingConnection()
            if self.peer is not None:
                conn.abort()
                conn.deleteLater()
                continue
            self.peer=conn
            self.identified=False
            self.buffer=bytearray()
            conn.readyRead.connect(self.read)
            self.read()

    def read(self):
        # Keep draining the editor channel so rendering never waits for logs.
        if self.peer is None:
            return
        self.buffer.extend(bytes(self.peer.readAll()))
        while len(self.buffer)>=4:
            length=struct.unpack_from('<I',self.buffer)[0]
            if length>8*1024*1024:
                self.stop()
                return
            if len(self.buffer)<length+4:
                return
            msg=integer_message(self.buffer[4:4+length])
            del self.buffer[:4+length]
            if not msg:
                continue
            name,number=msg
            if name==b'set_pid':
                self.identified=number==self.process.processId()
                if self.identified:
                    self.close()
            elif self.identified and number:
                self.context.emit(number)

    def stop(self):
        self.close()
        if self.peer is not None:
            conn,self.peer=self.peer,None
            conn.abort()
            conn.deleteLater()


class Point(c.Structure):
    _fields_=[('x',c.c_double),('y',c.c_double)]


class Transform(c.Structure):
    _fields_=[(k,c.c_double) for k in 'abcdxy']


ptr=c.c_void_p


class MacLayer:
    def __init__(self):
        self.objc=c.CDLL('/usr/lib/libobjc.A.dylib')
        self.objc.objc_getClass.restype=ptr
        self.objc.sel_registerName.restype=ptr
        self.host_class=self.objc.objc_getClass(b'CALayerHost')
        self.transaction=self.objc.objc_getClass(b'CATransaction')
        self.host=None
        if not self.host_class or not self.transaction:
            raise RuntimeError('macOS görüntü katmanı bulunamadı.')
        for selector in ('setContextId:', 'setAffineTransform:', 'setPosition:'):
            sel=self.objc.sel_registerName(selector.encode())
            if not self.send(self.host_class,'instancesRespondToSelector:',c.c_bool,ptr(sel)):
                raise RuntimeError('Godot görüntü katmanı desteklenmiyor.')

    def send(self,obj,name,result=ptr,*args):
        fn=c.CFUNCTYPE(result,ptr,ptr,*(type(a) for a in args))(('objc_msgSend',self.objc))
        return fn(obj,self.objc.sel_registerName(name.encode()),*args)

    def window_number(self,widget):
        window=self.send(int(widget.winId()),'window')
        return self.send(window,'windowNumber',c.c_long)

    def attach(self,widget,context_id):
        self.detach()
        view=int(widget.winId())
        self.send(view,'setWantsLayer:',None,c.c_bool(True))
        parent=self.send(view,'layer')
        if not parent:
            raise RuntimeError('Qt sahne katmanı hazır değil.')
        self.flipped=self.send(parent,'isGeometryFlipped',c.c_bool)
        self.host=self.send(self.host_class,'new')
        self.send(self.host,'setContextId:',None,c.c_uint32(context_id))
        self.send(self.host,'setContentsScale:',None,c.c_double(widget.devicePixelRatioF()))
        self.send(parent,'setMasksToBounds:',None,c.c_bool(True))
        self.send(parent,'addSublayer:',None,ptr(self.host))
        self.resize(widget.width(), widget.height())

    def resize(self,w,h):
        if not self.host:
            return
        # Godot 4.8 initially exports a 1280x720 surface at 2 pixels per point.
        scale=min(w/640,h/360)
        x=(w-640*scale)/2
        y=(h-360*scale)/2
        self.send(self.transaction,'begin',None)
        self.send(self.transaction,'setDisableActions:',None,c.c_bool(True))
        self.send(self.host,'setPosition:',None,Point(x,y if self.flipped else h-y))
        self.send(self.host,'setAffineTransform:',None,Transform(scale,0,0,-scale if self.flipped else scale,0,0))
        self.send(self.transaction,'commit',None)

    def detach(self):
        if self.host:
            self.send(self.host,'removeFromSuperlayer',None)
            self.send(self.host,'release',None)
            self.host=None


class Surface(QWidget):
    changed=Signal()

    def __init__(self,parent):
        super().__init__(parent)
        self.layer=None
        self.setMinimumSize(280,200)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setStyleSheet('background:#081522')
        self.drag=None
        self.options={}
        self.mode='follow'
        self.center_timer=QTimer(self)
        self.center_timer.setSingleShot(True)
        self.center_timer.timeout.connect(self.auto_center)
        self.reset()

    def auto_center(self):
        if self.mode=='follow' and self.options.get('autoCenter') and self.drag is None:
            self.reset()

    def controls(self,rear):
        cfg=self.options
        return (self.yaw,self.elevation,self.distance,self.mode,rear,cfg['fov'],
                cfg['smoothing'],cfg['relative'],self.pan_x,self.pan_z)

    def reset(self):
        self.yaw=0.
        self.center_timer.stop()
        self.pan_x=self.pan_z=0.
        self.elevation=math.radians(self.options.get('pitch',25))
        self.distance=self.options.get('distance',5.)
        if self.mode=='fixed':
            self.elevation,self.distance=.70,36.
        elif self.mode=='fpv':
            self.elevation,self.distance=math.radians(14),5.
        self.changed.emit()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if self.layer:
            self.layer.resize(self.width(),self.height())

    def adjust(self,dx=0,dy=0,zoom=0):
        gain=self.options.get('sensitivity',100)/100
        self.yaw-=dx*gain*(-1 if self.options.get('reverseX') else 1)
        dy*=gain*(-1 if self.options.get('reverseY') else 1)
        low,high=(-1.49,1.49) if self.mode=='fpv' else (math.radians(3),math.radians(89))
        self.elevation=max(low,min(high,self.elevation+dy))
        self.distance=max(1.5,min(60,self.distance*math.exp(max(-2,min(2,zoom*gain)))))
        if self.options.get('autoCenter') and self.mode=='follow':
            self.center_timer.start(3000)
        self.changed.emit()

    def mousePressEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton:
            self.drag=event.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            self.setFocus()
            event.accept()

    def mouseMoveEvent(self,event):
        if self.drag is not None and event.buttons() & Qt.MouseButton.LeftButton:
            delta=event.position()-self.drag
            self.drag=event.position()
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier and self.mode!='fpv':
                scale=self.distance/max(1,self.height())
                self.pan_x=max(-30,min(30,self.pan_x+delta.y()*scale))
                self.pan_z=max(-20,min(20,self.pan_z-delta.x()*scale))
                self.changed.emit()
            else:
                self.adjust(delta.x()*.007,delta.y()*.006)

    def mouseReleaseEvent(self,event):
        self.drag=None
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def wheelEvent(self,event):
        pixels=event.pixelDelta()
        if pixels.isNull():
            pixels=event.angleDelta()/4
        self.adjust(dx=pixels.x()*.008,zoom=-pixels.y()*.004)
        event.accept()

    def event(self,event):
        if event.type()==QEvent.Type.NativeGesture:
            gesture=event.gestureType()
            kinds=Qt.NativeGestureType
            if gesture==kinds.ZoomNativeGesture:
                self.adjust(zoom=-event.value())
            elif gesture==kinds.RotateNativeGesture:
                self.adjust(dx=math.radians(event.value()))
            elif gesture==kinds.PanNativeGesture:
                self.adjust(dx=.008*event.delta().x(),zoom=-.004*event.delta().y())
            elif gesture==kinds.SmartZoomNativeGesture:
                self.reset()
            return True
        return super().event(event)
