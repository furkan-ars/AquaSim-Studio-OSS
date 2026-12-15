import math
from theme import palette
from PySide6.QtCore import Qt, QPointF, QRectF, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF, QFont
from PySide6.QtWidgets import QWidget

class Chart(QWidget):
    picked = Signal(float,float)
    def __init__(self,mini=False):
        super().__init__()
        self.s=None
        self.mini=mini
        self.north_label='K ↑    5 m / kare'
        self.colors=palette(False)
        self.setMinimumHeight(132 if mini else 210)
        self.points=[]
        self.edit=False
        self.trail=[]
        self.lidar=False

    def mousePressEvent(self,e):
        if self.edit:
            p=e.position()-QPointF(self.width()/2,self.height()/2)
            x,y=p.x()/self.scale,-p.y()/self.scale
            if abs(x)<=28.7 and abs(y)<=18.7:
                self.picked.emit(round(x,1),round(y,1))

    def paintEvent(self,e):
        if not self.s:
            return
        s=self.s
        colors=self.colors
        p=QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(),QColor(colors['mapMargin']))
        p.translate(self.width()/2,self.height()/2)
        k=self.scale=min((self.width()-12)/60,(self.height()-12)/40)
        def pos(x,y):
            return QPointF(x*k,-y*k)
        def pen(c,w=1):
            p.setPen(QPen(QColor(c),w))
        def dot(x,y,r,c):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(c))
            p.drawEllipse(pos(x,y),r,r)
        def path(points,c,w):
            pen(c,w)
            p.drawPolyline(QPolygonF([pos(*q) for q in points]))
        p.fillRect(QRectF(pos(-30,20),pos(30,-20)),QColor(colors['water']))
        pen(colors['grid'])
        for x in range(-30,31,5):
            p.drawLine(pos(x,-20),pos(x,20))
        for y in range(-20,21,5):
            p.drawLine(pos(-30,y),pos(30,y))
        if not self.mini:
            p.setFont(QFont('Menlo',10))
            pen(colors['mapText'])
            p.drawText(pos(-29,18),self.north_label)
            a,b,c,d=s['cfg']['area']
            pen(colors['area'])
            p.drawRect(QRectF(pos(a,d),pos(c,b)))
        for o in s['obstacles']:
            dot(o['x'],o['y'],o['r']*k,colors['moving'] if o.get('vx') or o.get('vy') else colors['obstacle'])
        for o in s['trash']:
            dot(o['x'],o['y'],1.6 if self.mini else 3,colors['bottle'] if o['kind']=='bottle' else colors['can'])
        x,y=s['x'],s['y']
        r=s['yaw']
        if self.lidar:
            pen(colors['lidar'])
            for i,v in enumerate(s['sensor']['ranges'][::3]):
                blind=s['sensor'].get('lidar_blind',0)
                if 180-blind//2 <= i*3 < 180-blind//2+blind:
                    continue
                a=r+math.radians(i*3)
                p.drawLine(pos(x,y),pos(x+v*math.cos(a),y+v*math.sin(a)))
            dot(s['sensor']['x'],s['sensor']['y'],5,colors['fix'])
            for o in s['sensor']['detections']:
                pen(colors['mapLabel'])
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(pos(o['x'],o['y']),7,7)
        if self.trail:
            path(self.trail,colors['line'],1.6)
        route=self.points if self.edit else s.get('route',[])
        if route:
            path([[x,y]]+route,colors['route'],1.7)
            for i,q in enumerate(route):
                dot(*q,2 if self.mini else 4,colors['route'])
                if self.edit and len(route)<35:
                    pen(colors['mapLabel'])
                    p.drawText(pos(*q)+QPointF(5,-5),str(i+1))
        p.translate(pos(x,y))
        p.rotate(-math.degrees(r))
        u=max(6,k)
        pen('#071c29',1.3)
        p.setBrush(QColor('#f3ffff'))
        p.drawPolygon(QPolygonF([QPointF(a*u,b*u) for a,b in [(1.3,0),(-1,.8),(-.6,0),(-1,-.8)]]))
        p.end()
