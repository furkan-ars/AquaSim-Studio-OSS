import base64
import collections
import json
import math
import os
import sys
import time
from pathlib import Path

if __name__ == '__main__' and sys.argv[1:2] == ['--lab']:
    from lab import main
    main(sys.argv[2:])
    sys.exit(0)

if sys.platform == 'win32':
    from windows_graphics import configure, probe
    if sys.argv[1:2] == ['--probe-webgl']:
        sys.exit(probe())
    configure()

os.environ['PYQTGRAPH_QT_LIB']='PySide6'
# Pick the same compositor for Qt Quick and Widgets before WebEngine starts.
# On the Intel Mac, Metal occasionally blocks the UI for ~1 s at occlusion.
# Leave explicit renderer choices and other platforms untouched.
if (sys.platform=='darwin' and os.uname().machine=='x86_64'
        and not {'QSG_RHI_BACKEND','QT_WIDGETS_RHI_BACKEND'}.intersection(os.environ)):
    os.environ['QSG_RHI_BACKEND']='opengl'
    os.environ['QT_WIDGETS_RHI_BACKEND']='opengl'
from coordinates import load_route
from lab_ui import Laboratory
from ui_language import Interface
from PySide6.QtCore import Qt, QUrl, QTimer, QObject, Signal, Slot, QStandardPaths, QEvent, QSettings, QSignalBlocker
from PySide6.QtGui import QIcon, QPixmap, QColor, QSurfaceFormat
from PySide6.QtWidgets import (QApplication,QWidget,QMainWindow,QFrame,QHBoxLayout,QVBoxLayout,
    QLabel,QPushButton,QCheckBox,QComboBox,QDoubleSpinBox,QSpinBox,QScrollArea,QSlider,
    QSplitter,QGridLayout,QPlainTextEdit,QFileDialog,QMessageBox,QStackedWidget,QSizePolicy)
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineWidgets import QWebEngineView
import pyqtgraph as pg
from simulation import CONFIG,ROUTE,MODES,FAULTS,score,pid_stats
from worker import Worker
from panels import Chart
from drive_ui import CAMERAS, LIMITS, PROFILES, SceneInput, read_display, Deck, HELP, PanelCadence
from theme import palette, stylesheet
from recording import AsyncRecorder
from reports import write_pdf
if sys.platform=='darwin':
    from aquasim_native import SimulationActivity

ROOT=Path(__file__).resolve().parent
VERSION='1.5.3'


def configure_display():
    # Chromium already paces WebGL frames. Waiting for another swap in Qt's
    # backing store blocks input and panel painting on the Mac GUI thread.
    if sys.platform == 'darwin':
        fmt=QSurfaceFormat.defaultFormat()
        fmt.setSwapInterval(0)
        QSurfaceFormat.setDefaultFormat(fmt)


PAGES=['Görev merkezi','Simülasyon','Rota planlama','Sensörler','Motor kontrolü','PID ayarları','Çöp toplama','Enerji analizi','Arıza testleri','Görev tekrarı','Raporlar','Donanım']
ICONS=['◈','◇','⌁','◎','⇄','∿','♲','ϟ','△','↺','▤','⊞']

def layout(w,vertical=True,pad=0,gap=8):
    l=(QVBoxLayout if vertical else QHBoxLayout)(w)
    l.setContentsMargins(pad,pad,pad,pad)
    l.setSpacing(gap)
    return l

def card(parent,vertical=True,pad=12,stretch=0):
    w=QFrame()
    w.setObjectName('card')
    parent.addWidget(w,stretch)
    return layout(w,vertical,pad)

def label(l,text='',style='',wrap=False):
    w=QLabel(text)
    w.setObjectName(style)
    w.setWordWrap(wrap)
    l.addWidget(w)
    return w

def button(l,text,fn,style=''):
    b=QPushButton(text)
    b.setObjectName(style)
    b.clicked.connect(lambda checked=False:fn())
    l.addWidget(b)
    return b

def combo(l,items,key=None):
    w=QComboBox()
    for k,v in items.items():
        w.addItem(v,k)
    if key in items:
        w.setCurrentIndex(w.findData(key))
    l.addWidget(w)
    return w

def row(l):
    r=QHBoxLayout()
    l.addLayout(r)
    return r

def scroll(parent):
    w=QScrollArea()
    w.setWidgetResizable(True)
    w.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    box=QWidget()
    w.setWidget(box)
    parent.addWidget(w)
    return layout(box,True,2)

class Bridge(QObject):
    frame=Signal(str)
    gesture=Signal(str,float,float)
    def __init__(self,w):
        super().__init__(w)
        self.w=w

    @Slot(bool)
    def ready(self,ok):
        self.w.webgl=ok
        if ok:
            QTimer.singleShot(0,self.w.bind_surface)
        self.w.web_failed=not ok
        QTimer.singleShot(0,self.w.choose_view)

    @Slot(str,float,int)
    def cameraSample(self,url,stamp,generation):
        if self.w.running and not self.w.replay and generation==self.w.generation:
            data=base64.b64decode(url.split(',')[-1])
            self.w.worker.send('jpeg',(stamp,data))
            if self.w.page==3:
                pix=QPixmap()
                pix.loadFromData(data)
                self.w.preview.setPixmap(pix.scaledToWidth(225))

    @Slot()
    def returnFollow(self):
        self.w.follow()

    @Slot(float)
    def fps(self,n):
        if self.w.covered:
            return
        if self.w.running and not self.w.is_map():
            self.w.panel_cadence.sample(n,self.w.fps_limit)
            self.w.frame_rate.emit(n)
        self.w.fps.setText(f'{n:.0f} '+self.w.t('kare/sn') if self.w.webgl and self.w.running and not self.w.is_map() else '2D' if self.w.is_map() else '3D')

class Window(Deck,QMainWindow):
    bridge_type=Bridge
    frame_rate=Signal(float)
    def __init__(self,data=None):
        super().__init__()
        self.setWindowTitle(f'AquaSim Studio {VERSION}')
        self.setWindowIcon(QIcon(str(ROOT/'assets/Aqua.png')))
        self.resize(1380,850)
        self.setMinimumSize(900,600)
        folder=Path(data or QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation))
        folder.mkdir(exist_ok=True,parents=True)
        self.settings=QSettings(str(folder/'display.ini'),QSettings.Format.IniFormat)
        self.t=Interface(self.settings.value('language','tr'))
        self.light=self.settings.value('theme','dark')=='light'
        self.fps_limit,self.profile=read_display(self.settings)
        self.panel_cadence=PanelCadence()
        self.db=AsyncRecorder(str(folder/'missions.sqlite'))
        self.cfg=CONFIG.copy()
        self.cfg.setdefault("chart_known",True)
        self.points=ROUTE.copy()
        self.generation=0
        self.halted=False
        self.record_error=None
        self.worker=Worker(self.cfg,self.points)
        self.last_motion=None
        self.state=json.loads(self.worker.latest)
        self.last=None
        self.running=self.webgl=self.web_failed=False
        self.covered=False
        self.display_window=None
        self.activity=SimulationActivity() if sys.platform=='darwin' else None
        self.replay=None
        self.page=0
        self.keys=set()
        self.active_mode='manual'
        self.immersive=False
        self.cards={}
        self.drive_keys={}
        self.pending=False
        self.history=collections.deque(maxlen=600)
        self.trail=collections.deque(maxlen=1500)
        self.controls={}
        self.values={}
        self.buttons=[]
        self.build()
        self.t.collect(self)
        self.refresh_language()
        self.language_combo.currentIndexChanged.connect(self.change_language)
        self.apply_palette()
        self.switch(0)
        self.show_frame(self.state)
        self.worker.start()
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.start(8)
        QApplication.instance().applicationStateChanged.connect(self.focus_changed)
        self.scene_input=SceneInput(self)
        self.installEventFilter(self.scene_input)
        for widget in self.findChildren(QWidget):
            if widget.focusPolicy()!=Qt.FocusPolicy.NoFocus:
                widget.installEventFilter(self.scene_input)
        self.stack.installEventFilter(self)
        self.installEventFilter(self)
        self.web.load(QUrl.fromLocalFile(str(ROOT/'web/index.html')))

    def bind_surface(self):
        # Avoid a Python application-wide filter on Chromium's native event stream.
        for widget in (self.web, *self.web.findChildren(QWidget)):
            widget.installEventFilter(self.scene_input)

    def build(self):
        root=QWidget()
        self.setCentralWidget(root)
        self.shell=shell=layout(root,False,10,10)
        nav=card(shell,True,10)
        self.nav=nav.parentWidget()
        self.nav.setFixedWidth(171)
        brand=row(nav)
        logo=label(brand)
        logo.setPixmap(QPixmap(str(ROOT/'assets/Aqua.png')).scaledToWidth(32,Qt.TransformationMode.SmoothTransformation))
        label(brand,'AquaSim','hero')
        nav.addSpacing(9)
        n=scroll(nav)
        n.setSpacing(3)
        for i,name in enumerate(PAGES):
            if i in (0,3,9):
                label(n,['  OPERASYON','  LABORATUVAR','  VERİ'][[0,3,9].index(i)],'caption')
            b=button(n,ICONS[i]+'   '+name,lambda i=i:self.switch(i),'nav')
            b.setCheckable(True)
            self.buttons.append(b)
        n.addStretch()
        label(nav,'●   SIL   /   Yerel','accent')
        label(nav,'Dil / Language','caption')
        self.language_combo=combo(nav,{'tr':'Türkçe','en':'English'},self.t.language)
        self.language_combo.setObjectName('language')
        self.language_combo.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.language_combo.setToolTip('Arayüz dili')
        self.theme_btn=button(nav,'',self.toggle_theme)
        self.theme_btn.setToolTip('Açık veya koyu temaya geç')
        label(nav,f'AquaSim Studio   {VERSION}','muted')
        body=QVBoxLayout()
        shell.addLayout(body,1)
        body.setSpacing(11)
        self.bar=QWidget()
        body.addWidget(self.bar)
        bar=layout(self.bar,False)
        self.toggle_nav=button(bar,'☰',lambda:self.nav.setVisible(self.nav.isHidden()),'tool')
        self.toggle_nav.setToolTip('Menüyü aç veya kapat')
        self.title=label(bar,'','hero')
        bar.addStretch()
        self.clock=label(bar,'00:00.0','accent')
        self.toggle_chart=button(bar,'Grafik',self.graph_visibility,'tool')
        self.toggle_chart.setCheckable(True)
        self.toggle_chart.setChecked(True)
        self.toggle_right=button(bar,'Panel',self.panel_visibility,'tool')
        self.toggle_right.setCheckable(True)
        self.toggle_right.setChecked(True)
        self.record=button(bar,'●  Kaydet',self.record_toggle)
        self.reset_button=button(bar,'↺  Sıfırla',self.reset)
        self.play=button(bar,'▶  Başlat',self.toggle,'main')
        self.stats=QWidget()
        body.addWidget(self.stats)
        stats=layout(self.stats,False)
        self.tiles=[]
        for name in ['HIZ','YÖN • DOĞU 0°','BATARYA','GÜÇ','TOPLANAN','MESAFE']:
            l=card(stats,True,10,1)
            l.setSpacing(4)
            label(l,name,'caption')
            self.tiles.append(label(l,'—','value'))
        self.mid=QSplitter(Qt.Orientation.Horizontal)
        body.addWidget(self.mid,1)
        self.left=QSplitter(Qt.Orientation.Vertical)
        self.mid.addWidget(self.left)
        for split in (self.mid,self.left):
            split.setChildrenCollapsible(False)
            split.setHandleWidth(8)
        self.view=QFrame()
        self.view.setObjectName('card')
        self.left.addWidget(self.view)
        self.view_layout=view=layout(self.view,True,8)
        self.head=QWidget()
        view.addWidget(self.head)
        head=layout(self.head,False,0,5)

        self.scene_title=label(head,'','accent')
        self.scene_title.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
        head.setStretch(0,1)
        self.fps=label(head,'','muted')
        self.limit=combo(head,LIMITS,self.fps_limit)
        self.limit.setToolTip('3D görüntü için üst sınır. Anlık çizim hızı solda gösterilir.')
        self.limit.currentIndexChanged.connect(self.change_limit)
        self.camera=combo(head,CAMERAS)
        self.camera.currentIndexChanged.connect(self.choose_view)
        self.camera_reset=button(head,'◎',self.follow,'tool')
        self.camera_reset.setToolTip('Takip kamerasına dön  ·  F')
        self.expand=button(head,'⛶',self.fullscreen,'tool')
        self.expand.setToolTip('Tam ekran  ·  F11     /     Sahneyi genişlet  ·  Tab')
        # Let Qt composite WebEngine with the rest of the window. Forcing a
        # native child here leaves a blank NSView even when WebGL draws at 60 Hz.
        self.stack=QStackedWidget()
        view.addWidget(self.stack,1)
        self.map=Chart()
        self.map.picked.connect(self.pick)
        self.web=QWebEngineView()
        self.web.setMinimumSize(280,200)
        self.webpage=self.web.page()
        self.webpage.setBackgroundColor(QColor('#0d3443'))
        self.channel=QWebChannel(self)
        self.bridge=self.bridge_type(self)
        self.channel.registerObject('bridge',self.bridge)
        self.web.page().setWebChannel(self.channel)
        self.web.renderProcessTerminated.connect(lambda *_:self.bridge.ready(False))
        self.stack.addWidget(self.map)
        self.stack.addWidget(self.web)
        self.hint=label(view,'','muted')
        self.hint.setTextFormat(Qt.TextFormat.PlainText)
        self.hint.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
        self.graph=QFrame()
        self.graph.setObjectName('card')
        self.left.addWidget(self.graph)
        graph=layout(self.graph,True,9)
        self.left.setStretchFactor(0,1)
        self.left.setStretchFactor(1,0)
        self.left.setSizes([500,155])
        g=row(graph)
        self.legend=label(g,'','caption')
        g.addStretch()
        self.series=combo(g,dict(speed='Hız  ·  m/s',power='Güç  ·  W',motor='Motorlar  ·  %',battery='Batarya  ·  %',yaw='Dönüş  ·  °/s'))
        self.plot=pg.PlotWidget(background='#111f30')
        self.plot.setMinimumHeight(70)
        self.plot.hideButtons()
        self.plot.setMenuEnabled(False)
        self.plot.showGrid(x=True,y=True,alpha=.16)
        self.plot.setMouseEnabled(x=False,y=False)
        self.curves=[self.plot.plot(pen=pg.mkPen(c,width=1.8)) for c in ['#41dec6','#ffbc6b']]
        graph.addWidget(self.plot)
        self.right=QFrame()
        self.right.setObjectName('card')
        self.right.setMinimumWidth(270)
        self.mid.addWidget(self.right)
        right=layout(self.right,True,10)
        self.mid.setStretchFactor(0,1)
        self.mid.setStretchFactor(1,0)
        self.mid.setSizes([740,296])
        self.tabs=QStackedWidget()
        right.addWidget(self.tabs)
        self.tab_titles=[]
        self.build_tabs()
        self.build_hud()
        self.log=label(body,'','muted')
        self.log.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
        self.log.setFixedHeight(20)

    def refresh_language(self):
        # Updating labels in place avoids restarting the worker or the renderer.
        self.t.refresh()
        self.language_combo.setAccessibleName(self.t('Arayüz dili'))
        for i,name in enumerate(PAGES):
            self.buttons[i].setText(ICONS[i]+'   '+self.t(name))
            heading=name.upper().replace('I','İ') if self.t.language=='tr' else self.t(name).upper()
            self.tab_titles[i].setText(heading)
        self.title.setText(self.t(PAGES[self.page]))
        self.slider_labels()
        self.mission_caption()
        for chart in (self.map,self.mini,self.radar):
            chart.north_label=self.t('K ↑    5 m / kare')
            chart.update()
        if self.sessions.count()==1 and self.sessions.itemData(0) is None:
            self.sessions.setItemText(0,self.t('Tamamlanmış kayıt yok'))
        if self.planner.currentData()=='lawn':
            self.replace(self.points)
        if self.preview.pixmap() is None or self.preview.pixmap().isNull():
            self.preview.setText(self.t('Kamera  ·  Harita görünümü' if self.is_map() else 'Kamera bekleniyor'))
        if self.fps.text().endswith((' kare/sn',' FPS')) and not self.fps.text().startswith('Godot'):
            self.fps.setText(self.fps.text().split()[0]+' '+self.t('kare/sn'))
        self.lab.refresh_language()

    def change_language(self):
        self.t.language=self.language_combo.currentData()
        self.settings.setValue('language',self.t.language)
        self.settings.sync()
        self.refresh_language()
        self.show_frame(self.state)

    def apply_palette(self):
        colors=palette(self.light)
        self.t.caption(self.theme_btn,'☾   Koyu temaya geç' if self.light else '☀   Açık temaya geç')
        self.setStyleSheet(stylesheet(colors))
        self.plot.setBackground(colors['surface'])
        for axis in ('left','bottom'):
            item=self.plot.getAxis(axis)
            item.setTextPen(colors['muted'])
            item.setPen(colors['caption'])
        for curve,key in zip(self.curves,('series','reference')):
            curve.setPen(pg.mkPen(colors[key],width=1.8))
        for chart in (self.map,self.mini,self.radar):
            chart.colors=colors
            chart.update()
        self.webpage.setBackgroundColor(QColor(colors['water']))

    def toggle_theme(self):
        self.light=not self.light
        self.apply_palette()
        self.settings.setValue('theme','light' if self.light else 'dark')
        self.settings.sync()

    def change_limit(self,*_):
        self.fps_limit=self.limit.currentData()
        self.panel_cadence=PanelCadence()
        self.settings.setValue('fps',str(self.fps_limit))
        self.settings.sync()
        self.show_frame(self.state)

    def tab(self,i):
        outer=QWidget()
        self.tabs.addWidget(outer)
        l=scroll(layout(outer))
        self.tab_titles.append(label(l,'','caption'))
        return l

    def config(self,l,key,title,values,live=True):
        r=row(l)
        label(r,title,'muted')
        r.addStretch()
        if isinstance(values,dict):
            w=combo(r,values,self.cfg[key])
            w.currentIndexChanged.connect(lambda _:self.change(key,w.currentData(),live))
        else:
            low,high,step=values
            w=QSpinBox() if isinstance(self.cfg[key],int) else QDoubleSpinBox()
            if isinstance(w,QDoubleSpinBox):
                w.setDecimals(3 if step<.01 else 2)
            w.setRange(low,high)
            w.setSingleStep(step)
            w.setValue(self.cfg[key])
            w.setKeyboardTracking(False)
            r.addWidget(w)
            w.valueChanged.connect(lambda v:self.change(key,v,live))
        self.controls[key]=w

    def change(self,key,v,live):
        self.cfg[key]=v
        if live:
            self.worker.send('cfg',{key:v})
        else:
            self.t.caption(self.reset_button,'↺  Uygula')

    def info(self,l,i):
        self.values[i]=label(l,'','',True)
        self.values[i].setTextFormat(Qt.TextFormat.PlainText)

    def build_tabs(self):
        l=self.tab(0)
        self.mode=combo(l,MODES)
        # Only the explicit launch action applies the selected mission.
        self.mode.hide()
        self.draft_label=label(l,'','accent')
        deck=QGridLayout()
        deck.setSpacing(6)
        l.addLayout(deck)
        for i,(name,title) in enumerate(MODES.items()):
            b=QPushButton(title)
            b.setObjectName('mission')
            b.setCheckable(True)
            b.clicked.connect(lambda _,name=name:self.draft(name))
            deck.addWidget(b,i//2,i%2)
            self.cards[name]=b
        self.start_button=button(l,'Görevi başlat',self.start_mission,'main')
        self.mode.currentIndexChanged.connect(self.sync_card)
        self.sync_card()
        self.pending=False
        self.belt=QCheckBox('Konveyör aktif')
        self.belt.toggled.connect(self.update_cmd)
        l.addWidget(self.belt)
        label(l,'MANUEL SÜRÜŞ','caption')
        self.drive_buttons(l)
        button(l,'Rota düzenle  →',lambda:self.switch(2))
        self.stop=button(l,'■   Motorları durdur',self.halt,'danger')
        self.info(l,0)
        self.mini=Chart(True)
        l.addWidget(self.mini)
        label(l,HELP,'muted',True)
        l.addStretch()
        l=self.tab(1)
        label(l,'GÖRÜNTÜ','caption')
        self.quality=combo(l,PROFILES,self.profile)
        self.quality.setToolTip('3D çizim kalitesi')
        self.quality.currentIndexChanged.connect(self.change_quality)
        button(l,'Takip kamerasına dön',self.follow)
        label(l,'Sürükle ile döndür, Shift ile kaydır. Yakınlaştırmak için tekerleği veya iki parmağını kullan.','muted',True)
        label(l,'ÇEVRE','caption')
        for k,t,v in [
          ('environment','Ortam',dict(lake='Göl',river='Nehir',pool='Havuz')),
          ('visibility','Görüş',dict(day='Gündüz',night='Gece',fog='Sis')),
          ('wave','Dalga',{0:'Sakin',1:'Orta',2:'Yüksek'}),
          ('current','Akıntı m/s',(0,.5,.05)),('current_dir','Yön °',(0,359,5)),
          ('wind','Rüzgâr m/s',(0,20,.5)),('wind_dir','Yön °',(0,359,5))]:
            self.config(l,k,t,v)
        label(l,'YENİ SENARYO','caption')
        for k,t,v in [('model','Fizik',dict(dynamic='3-DOF',kinematic='Kinematik')),
                      ('seed','Tohum',(0,99999,1)),('trash_count','Çöp',(10,100,5)),('obstacle_count','Engel',(0,20,1)),
                      ('mass','Kütle kg',(5,150,1)),('track','Motor aralığı m',(.3,1.5,.1))]:
            self.config(l,k,t,v,False)
        button(l,'Uygula ve sıfırla',self.reset)
        label(l,'Açılar doğudan saat yönünün tersine ölçülür.','muted',True)
        label(l,'KAMERA','caption')
        self.build_camera_settings(l)
        l.addStretch()
        l=self.tab(2)
        self.planner=combo(l,dict(waypoint='GPS noktaları',astar='A* rota',lawn='Paralel tarama',waste='Çöp takibi',home='Üsse dönüş'))
        self.planner.currentIndexChanged.connect(self.planning)
        self.known=QCheckBox('Sabit engel haritasını kullan')
        self.known.setChecked(self.cfg['chart_known'])
        self.controls['chart_known']=self.known
        self.known.toggled.connect(lambda v:self.change('chart_known',v,True))
        l.addWidget(self.known)
        self.corner=None
        self.guidance=label(l,'','muted',True)
        self.route_list=QPlainTextEdit()
        self.route_list.setReadOnly(True)
        self.route_list.setFixedHeight(127)
        l.addWidget(self.route_list)
        r=row(l)
        button(r,'Geri al',lambda:self.replace(self.points[:-1]))
        button(r,'Temizle',lambda:self.replace([]))
        button(l,'GPX veya GeoJSON aç',self.open_route)
        label(l,'WGS84 harita merkezi','caption')
        for i,name,limit in [(0,'Enlem',89.899),(1,'Boylam',180.)]:
            r=row(l)
            label(r,name,'muted')
            r.addStretch()
            w=QDoubleSpinBox()
            w.setDecimals(7)
            w.setRange(-limit,limit)
            w.setValue(self.cfg['origin'][i])
            w.setKeyboardTracking(False)
            w.valueChanged.connect(lambda v,i=i:self.origin_changed(i,v))
            r.addWidget(w)
        button(l,'Örnek rotayı yükle',lambda:self.replace(ROUTE.copy()))
        button(l,'Görevi başlat',self.navigate,'main')
        self.info(l,2)
        l.addStretch()
        l=self.tab(3)
        self.preview=label(l,'','muted')
        self.info(l,3)
        for k,t,v in [('gps_noise','GPS σ m',(0,5,.05)),('imu_noise','IMU σ rad',(0,.5,.001)),
                      ('lidar_range','LiDAR m',(1,40,1)),('lidar_noise','LiDAR σ m',(0,1,.01)),('lidar_blind','Arka kör açı °',(0,270,5))]:
            self.config(l,k,t,v)
        label(l,'SENSÖR HATALARI','caption')
        for k,t in [('gps','GPS'),('imu','IMU'),('lidar','LiDAR'),('camera','Kamera')]:
            self.config(l,k+'_delay',t+' gecikme (s)',(0,2,.01))
            self.config(l,k+'_loss',t+' kayıp (0–1)',(0,1,.01))
        for k,t in [('gps_bias_x','GPS doğu (m)'),('gps_bias_y','GPS kuzey (m)'),('imu_bias','IMU sapma (rad)')]:
            self.config(l,k,t,(-3,3,.01))
        self.config(l,'gps_drift','GPS sürüklenme (m/√s)',(0,1,.01))
        self.config(l,'geometric','Algılama',{False:'OpenCV',True:'Geometrik'})
        button(l,'LiDAR haritası',lambda:self.select_camera('map'))
        l.addStretch()
        l=self.tab(4)
        self.sliders=[]
        self.motor_titles=[]
        for name in ['Sol motor','Sağ motor']:
            title=label(l,name)
            self.motor_titles.append(title)
            w=QSlider(Qt.Orientation.Horizontal)
            w.setRange(-100,100)
            w.valueChanged.connect(self.slider_drive)
            self.sliders.append(w)
            l.addWidget(w)
        self.slider_labels()
        label(l,'Sürgüler manuel kontrolü devralır. W A S D ile basılı tutarak sür.','muted',True)
        button(l,'Motorları durdur',self.halt,'danger')
        self.info(l,4)
        l.addStretch()
        l=self.tab(5)
        self.config(l,'target_speed','Hedef m/s',(.1,1.5,.1))
        for prefix,name in [ ('','HIZ'),('h','YÖN') ]:
            label(l,name,'caption')
            for k in ('kp','ki','kd'):
                self.config(l,prefix+k,k.capitalize(),(0,10,.05))
        button(l,'Basamak deneyi',self.step_test,'main')
        label(l,'Deney yeni, akıntısız ve engelsiz bir görev başlatır.','muted',True)
        button(l,'Kazançları sıfırla',self.restore_gains)
        self.info(l,5)
        l.addStretch()
        l=self.tab(6)
        self.belt2=QCheckBox('Konveyör aktif')
        self.belt2.toggled.connect(self.belt.setChecked)
        self.belt.toggled.connect(self.belt2.setChecked)
        l.addWidget(self.belt2)
        self.config(l,'belt_speed','Bant m/s',(0,2,.1))
        self.config(l,'capacity','Hazne kg',(.1,40,.5))
        self.info(l,6)
        button(l,'Çöp takibini başlat',self.waste)
        l.addStretch()
        l=self.tab(7)
        self.eco=QCheckBox('Eco modu')
        l.addWidget(self.eco)
        self.eco.toggled.connect(lambda v:self.change('eco',v,True))
        self.info(l,7)
        label(l,'YENİ BATARYA','caption')
        self.config(l,'voltage','Gerilim V',(5,48,.1),False)
        self.config(l,'ah','Kapasite Ah',(.1,100,.5),False)
        button(l,'Uygula ve sıfırla',self.reset)
        l.addStretch()
        l=self.tab(8)
        self.faults={}
        for key,name in FAULTS.items():
            box=QCheckBox(name)
            box.toggled.connect(self.update_cmd)
            l.addWidget(box)
            self.faults[key]=box
        button(l,'Arızaları temizle',self.clear_faults)
        self.events=QPlainTextEdit()
        self.events.setReadOnly(True)
        l.addWidget(self.events)
        l=self.tab(9)
        self.sessions=combo(l,{})
        self.sessions.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        button(l,'Kaydı yükle',self.load_session)
        self.position=QSlider(Qt.Orientation.Horizontal)
        self.position.sliderMoved.connect(self.seek)
        l.addWidget(self.position)
        self.rate=combo(l,{.5:'0.5×',1:'1×',2:'2×',4:'4×'},1)
        self.info(l,9)
        button(l,'Canlı göreve dön',self.live)
        button(l,'Seçili kaydı CSV yap',self.csv)
        l.addStretch()
        l=self.tab(10)
        self.info(l,10)
        button(l,'PDF raporu oluştur',self.pdf,'main')
        label(l,'Rapor ekrandaki anı kullanır. Önceki görevler için kaydı yükleyip istediğiniz ana ilerleyin.','muted',True)
        button(l,'Kayıtları aç',lambda:self.switch(9))
        self.compare_button=button(l,'4 algoritmayı karşılaştır',self.compare)
        self.comparison=label(l,'Aynı tohum, 120 s ve geometrik kamera. Örnek rota kullanılır.','muted',True)
        label(l,'DENEY LABORATUVARI','caption')
        self.lab=Laboratory(self)
        l.addWidget(self.lab)
        l.addStretch()
        l=self.tab(11)
        label(l,'Sanal denetleyici','accent')
        label(l,'STM32 bağlantısı bu sürümde simüle edilir. Paketler sıra, CRC32 ve 200 ms zaman aşımı denetiminden geçer.','muted',True)
        self.loop=QCheckBox('Sanal bağlantıyı etkinleştir')
        l.addWidget(self.loop)
        self.loop.toggled.connect(self.update_cmd)
        self.info(l,11)
        button(l,'Bağlantı arızası dene',lambda:self.switch(8))
        l.addStretch()

    def drive_buttons(self,l):
        r=row(l)
        for name,key in [('↶ A',Qt.Key.Key_A),('↑ W',Qt.Key.Key_W),('↓ S',Qt.Key.Key_S),('D ↷',Qt.Key.Key_D)]:
            b=QPushButton(name)
            b.setObjectName('drive')
            b.pressed.connect(lambda k=key:self.mouse_drive(k,True))
            b.released.connect(lambda k=key:self.mouse_drive(k,False))
            self.drive_keys[key]=b
            r.addWidget(b)
        label(l,'Basılı tutarak manuel kontrolü devral. Boşluk ile durdur.','muted',True)

    def drive(self,a,b):
        if self.replay:
            return
        self.halted=False
        if self.mode.currentData()!='manual':
            self.mode.setCurrentIndex(0)
        self.active_mode='manual'
        self.pending=False
        self.set_thrust(a,b)
        self.update_cmd()

    def halt(self):
        self.release_held()
        self.halted=True
        self.active_mode='manual'
        self.mode.setCurrentIndex(0)
        self.pending=False
        self.set_thrust(0,0)
        with QSignalBlocker(self.belt):
            self.belt.setChecked(False)
        self.belt2.setChecked(False)
        self.update_cmd()

    def focus_changed(self,state):
        if state!=Qt.ApplicationState.ApplicationActive:
            if self.keys:
                self.halt()
            elif self.rear or self.boost:
                self.release_held()
                self.show_frame(self.state)

    def showEvent(self,event):
        super().showEvent(event)
        handle=self.windowHandle()
        if handle is not None and handle is not self.display_window:
            self.display_window=handle
            handle.installEventFilter(self)

    def set_covered(self,covered):
        # A different application can own the keyboard while the scene is visible.
        if self.covered==covered:
            return
        self.covered=covered
        if covered:
            if self.webgl:
                self.send_scene(self.state,None)
        else:
            # Defer widget layout until Qt has finished processing the expose.
            QTimer.singleShot(0,self.resume_display)

    def resume_display(self):
        if self.covered or not self.isVisible():
            return
        self.show_frame(self.state)
        if not self.is_map():
            self.web.update()

    def eventFilter(self,obj,e):
        kind=e.type()
        if kind==QEvent.Type.Expose and obj is self.display_window:
            self.set_covered(not obj.isExposed() or self.isMinimized())
        elif kind==QEvent.Type.WindowDeactivate and obj is self:
            self.focus_changed(Qt.ApplicationState.ApplicationInactive)
        elif kind==QEvent.Type.Resize and obj is self.stack and self.immersive:
            self.place_hud()
        return False

    def update_cmd(self,*_):
        self.worker.send('cmd',dict(halt=self.halted,mode=self.active_mode,belt=self.belt.isChecked(),
            left=self.sliders[0].value()/100,right=self.sliders[1].value()/100,
            loopback=self.loop.isChecked(),faults=[k for k,b in self.faults.items() if b.isChecked()]))

    def clear_faults(self):
        for w in self.faults.values():
            w.setChecked(False)

    def switch(self,i):
        if not self.immersive:
            self.toggle_right.setChecked(True)
            self.panel_visibility()
        self.page=i
        for j,b in enumerate(self.buttons):
            b.setChecked(j==i)
        self.tabs.setCurrentIndex(i)
        self.title.setText(self.t(PAGES[i]))
        self.series.setCurrentIndex({4:2,7:1}.get(i,0))
        self.map.edit=i==2
        self.map.lidar=i==3
        if i==2:
            self.planning()
        if i==9:
            self.refresh()
        self.choose_view()
        self.show_frame(self.state)

    def is_map(self):
        return not self.webgl or self.camera.currentData()=='map' or self.page==2

    def scene_widget(self):
        return self.web

    def choose_view(self,*_):
        if self.camera.currentData()!='map':
            self.last_camera=self.camera.currentData()
        self.stack.setCurrentWidget(self.map if self.is_map() else self.scene_widget())
        if self.webgl and self.stack.currentWidget() is not self.web:
            self.webpage.setVisible(True)
        self.camera.setEnabled(self.page!=2)
        self.limit.setEnabled(not self.is_map())
        self.camera_reset.setEnabled(not self.is_map())
        if not self.is_map():
            QTimer.singleShot(500,self.redraw)
        if self.immersive:
            self.place_hud()
        self.fps.setText('2D' if self.is_map() else '3D')
        if self.is_map():
            self.preview.setText(self.t('Kamera  ·  Harita görünümü'))
        self.show_frame(self.state)

    def redraw(self):
        if not self.is_map() and not self.running:
            self.show_frame(self.state)

    def origin_changed(self, i, value):
        origin=list(self.cfg['origin'])
        origin[i]=value
        self.change('origin',origin,True)

    def open_route(self):
        path,_=QFileDialog.getOpenFileName(self,self.t('Rota aç'),'',self.t('Rotalar (*.gpx *.geojson *.json)'))
        if not path:
            return
        try:
            points=load_route(path,self.cfg['origin'])
        except Exception as exc:
            QMessageBox.warning(self,self.t('Rota yüklenemedi'),self.t(str(exc)))
            return
        self.planner.setCurrentIndex(self.planner.findData('astar'))
        self.replace(points)
        self.t.caption(self.guidance,'{n} hedef yüklendi. Başlatmadan önce haritayı kontrol et.',n=len(points))

    def planning(self,*_):
        self.corner=None
        m=self.planner.currentData()
        self.t.caption(self.guidance,{'lawn':'Dikdörtgen alan için karşılıklı iki köşeye tıkla.',
            'waste':'Robot görünen çöpleri arar ve toplar.','home':'Robot başlangıç noktasına döner.'}.get(m,'Haritaya tıklayarak hedef ekle. Ölçüler metre cinsindedir.'))
        self.replace(self.points)

    def replace(self,points):
        self.points=points
        m=self.planner.currentData()
        self.map.points=points if m in ('waypoint','astar') else []
        self.route_list.setPlainText((self.t('Alan (m)')+'\n'+str(self.cfg['area'])) if m=='lawn' else
            '\n'.join(f'{i:02}   {x:6.1f}   {y:6.1f}' for i,(x,y) in enumerate(self.map.points,1)))
        self.map.update()

    def pick(self,x,y):
        m=self.planner.currentData()
        if m in ('waypoint','astar'):
            self.replace(self.points+[[x,y]])
        elif m=='lawn':
            if not self.corner:
                self.corner=(x,y)
                self.t.caption(self.guidance,'İlk köşe ({x}, {y}). Karşı köşeyi seç.',x=x,y=y)
            else:
                a,b=self.corner
                if abs(a-x)<3 or abs(b-y)<3:
                    self.t.caption(self.guidance,'Her kenar en az 3 m olmalı.')
                    return
                self.change('area',[min(a,x),min(b,y),max(a,x),max(b,y)],True)
                self.planning()

    def navigate(self):
        mode=self.planner.currentData()
        if mode in ('waypoint','astar') and not self.points:
            self.t.caption(self.guidance,'Önce bir hedef seç.')
            return
        self.draft(mode)
        self.switch(0)
        self.start_mission()

    def waste(self):
        self.planner.setCurrentIndex(self.planner.findData('waste'))
        self.navigate()

    def step_test(self):
        for key in ('wind','wave','current','obstacle_count','gps_noise','imu_noise'):
            self.controls[key].setValue(0) if key!='wave' else self.controls[key].setCurrentIndex(0)
        self.replace([[27,0]])
        self.reset()
        self.mode.setCurrentIndex(1)
        self.start_mission()

    def restore_gains(self):
        for key in ('kp','ki','kd','hkp','hki','hkd'):
            self.controls[key].setValue(CONFIG[key])

    def set_running(self,on):
        if not on:
            self.panel_cadence=PanelCadence()
            if self.keys:
                self.halt()
        self.running=on
        if self.activity is not None:
            self.activity.active=on
        self.show_frame(self.state)
        self.t.caption(self.play,'Ⅱ  Duraklat' if on else '▶  Başlat')
        if not self.replay:
            self.worker.send('play',on)
        else:
            self.next_replay=time.monotonic()

    def toggle(self):
        if self.pending and not self.replay and not self.running:
            self.start_mission()
            return
        if self.replay and self.position.value()==self.position.maximum() and not self.running:
            self.seek(0)
        self.set_running(not self.running)

    def reset(self):
        if self.replay:
            self.live()
        self.set_running(False)
        self.stop_record()
        self.clear_faults()
        self.halt()
        self.halted=False
        self.trail.clear()
        self.history.clear()
        self.generation+=1
        self.t.caption(self.reset_button,'↺  Sıfırla')
        self.worker.send('reset',(self.cfg.copy(),self.points,self.generation))
        self.update_cmd()

    def stop_record(self):
        try:
            self.db.stop()
        except Exception as exc:
            self.db.error=str(exc)
        self.t.caption(self.record,'●  Kaydet')
        self.refresh()

    def record_toggle(self):
        if self.db.active:
            self.stop_record()
        elif not self.replay:
            try:
                self.db.start(self.state['cfg'])
            except Exception as exc:
                QMessageBox.warning(self,self.t('Kayıt başlatılamadı'),self.t(str(exc)))
                return
            self.db.append(self.state)
            self.t.caption(self.record,'■  Kaydı bitir')
            self.last_record=self.state['t']

    def refresh(self):
        self.sessions.clear()
        for item in self.db.sessions():
            if item['count'] and item['id']!=self.db.active:
                self.sessions.addItem(f"#{item['id']}   {item['started'][5:16].replace('T',' ')}    {item['duration']:.1f} s",item)
        if not self.sessions.count():
            self.sessions.addItem(self.t('Tamamlanmış kayıt yok'),None)

    def load_session(self):
        item=self.sessions.currentData()
        if not item:
            return
        self.set_running(False)
        self.stop_record()
        self.replay=item['id']
        self.position.setRange(0,item['count']-1)
        self.history.clear()
        self.trail.clear()
        self.record.setEnabled(False)
        for i,b in enumerate(self.buttons):
            b.setEnabled(i in (9,10))
        self.seek(0)

    def seek(self,seq):
        if not self.replay:
            return
        if seq!=self.position.value()+1:
            self.history.clear()
            self.trail.clear()
        self.position.setValue(seq)
        self.consume(self.db.at(self.replay,seq))

    def live(self):
        self.set_running(False)
        self.replay=None
        for b in self.buttons:
            b.setEnabled(True)
        self.record.setEnabled(True)
        self.history.clear()
        self.trail.clear()
        self.last=None
        self.poll()

    def save(self,ext,write):
        path,_=QFileDialog.getSaveFileName(self,self.t('Dışa aktar'),str(Path.home()/f'AquaSim-{int(time.time())}.{ext}'),f'{ext.upper()} (*.{ext})')
        if not path:
            return
        try:
            write(path)
            self.log.setText(self.t('Kaydedildi  ·  ')+path)
        except Exception as e:
            QMessageBox.warning(self,self.t('Dışa aktarma'),self.t(str(e)))

    def csv(self):
        item=self.sessions.currentData()
        if item:
            self.save('csv',lambda p:self.db.export(item['id'],p))

    def pdf(self):
        s=self.state
        self.save('pdf',lambda p:write_pdf(s,p,self.t.language))

    def compare(self):
        self.lab.start(quick=True)

    def poll(self):
        if self.db.error and self.record_error != self.db.error:
            self.record_error=self.db.error
            self.record.setEnabled(False)
            self.stop_record()
            QMessageBox.warning(self,self.t('Kayıt durduruldu'),self.t(self.record_error))
        if self.worker.error:
            self.timer.stop()
            if self.activity is not None:
                self.activity.active=False
            QMessageBox.critical(self,self.t('Simülasyon hatası'),self.t(self.worker.error))
            return
        if self.replay:
            if self.running and time.monotonic()>=self.next_replay:
                i=self.position.value()
                if i>=self.position.maximum():
                    self.set_running(False)
                else:
                    t=self.state['t']
                    self.seek(i+1)
                    self.next_replay+=max(.001,self.state['t']-t)/self.rate.currentData()
            return
        raw=self.worker.latest
        if raw is self.last:
            motion=self.worker.motion
            if (motion is not None and motion is not self.last_motion and
                    motion[0] is raw and self.live_manual_scene(self.state)):
                self.send_scene(self.state,motion)
            return
        self.last=raw
        s=json.loads(raw)
        if s['generation']!=self.generation:
            return
        if self.db.active and s['t']>self.last_record:
            self.db.append(s)
            self.last_record=s['t']
        self.consume(s)

    def consume(self,s):
        if not self.history or s['t']!=self.history[-1][0]:
            self.history.append((s['t'],s['speed'],s['cfg']['target_speed'],s['power'],
                                 100*s['left'],100*s['right'],s['battery'],math.degrees(s['omega'])))
            if not self.trail or math.dist(self.trail[-1],(s['x'],s['y']))>.12:
                self.trail.append((s['x'],s['y']))
        self.show_frame(s,periodic=True)

    def live_manual_scene(self,s):
        return (self.running and not self.covered and not self.replay and not self.is_map() and
                s['generation']==self.generation and s['mode']=='manual')

    def send_scene(self,s,motion):
        js={k:s[k] for k in ('t','x','y','yaw','speed','omega','left','right','belt','route','trash','obstacles','cfg','generation','target','mode','waypoints','belt_load')}
        manual=self.live_manual_scene(s)
        if manual and motion is not None and motion[0] is self.last:
            js.update(motion[1])
            self.last_motion=motion
        js.update(camera=self.camera.currentData(),capture=not self.replay and self.running and not s['cfg'].get('geometric',False),
                  rear=self.rear,cameraSettings=self.camera_options,fastMotion=manual,
                  profile=self.profile,background=self.covered or self.is_map() or self.scene_widget() is not self.web,fpsLimit=self.fps_limit,playing=self.running,session=self.replay or 0,rate=self.rate.currentData())
        self.bridge.frame.emit(json.dumps(js,separators=(',',':')))

    def show_frame(self,s,periodic=False):
        self.state=s
        if self.webgl:
            self.send_scene(s,self.worker.motion)
        if self.covered and periodic:
            return
        # Only the WebGL bridge and recorder need every sample during a 3D run.
        now=time.monotonic()
        status=(s['mode'],s['status'],s.get('safety_reason'))
        if (periodic and self.running and not self.is_map() and
                status==self.last_panel_status and
                now-getattr(self,'last_panel',0)<self.panel_cadence.interval):
            return
        self.last_panel_status=status
        self.last_panel=now
        cfg=s['cfg']
        data=s['sensor']
        self.clock.setText(f"{int(s['t']//60):02}:{s['t']%60:04.1f}")
        self.scene_title.setText((self.t('TEKRAR  ·  ') if self.replay else '')+self.t(s['status']))
        if self.immersive and periodic:
            # Only the HUD and any visible maps can change in expanded mode.
            # exit_scene() refreshes the dashboard from the latest full report.
            self.update_maps(s)
            self.update_hud(s)
            return
        self.scene_title.setToolTip(self.scene_title.text())
        for w,v in zip(self.tiles,[f"{s['speed']:.2f} m/s",f"{math.degrees(s['yaw'])%360:.1f}°",
                        f"{s['battery']:.1f} %",f"{s['power']:.1f} W",f"{s['count']} / {cfg['trash_count']}",f"{s['distance']:.1f} m"]):
            w.setText(v)
        hint=('2D   ·   Turuncu şişe    /    Pembe kutu    /    Kırmızı hareketli engel' if self.is_map() else
              'Sürükle: döndür   ·   Shift: kaydır   ·   F: takip   ·   B: arkaya bak   ·   Tab: genişlet')
        hint=self.t(hint)
        if self.web_failed:
            hint=self.t('WebGL kapalı   ·   ')+hint
        elif not self.webgl:
            hint=self.t('3D yükleniyor   ·   ')+hint
        self.hint.setText(self.hint.fontMetrics().elidedText(hint,Qt.TextElideMode.ElideRight,self.hint.width()))
        self.update_maps(s)
        self.hint.setToolTip(hint+'\n'+self.t(HELP))
        self.log.setText('  •   '+(self.t.event(s['events'][-1]) if s['events'] else self.t('Sistem hazır   ·   Sanal test ortamı   ·   Deneysel kalibrasyon bekleniyor')))
        self.log.setToolTip('\n'.join(map(self.t.event,s['events'][-10:])))
        if not self.immersive:
            self.details(s,cfg,data)
        self.update_hud(s)
        # Plot history is sampled at full telemetry rate. Limit expensive widget repaints.
        plot_interval=2*self.panel_cadence.interval if self.panel_cadence.ui_level else .19
        if (not self.graph.isHidden() and self.history and
                (not periodic or not self.running or now-getattr(self,'last_plot',0)>=plot_interval)):
            self.last_plot=now
            a,b,txt=[(1,2,'HIZ   /   HEDEF'),(3,None,'ANLIK GÜÇ'),(4,5,'SOL   /   SAĞ'),(6,None,'DOLULUK'),(7,None,'AÇISAL HIZ')][self.series.currentIndex()]
            self.legend.setText(self.t(txt)+'    ·    t (s)')
            x=[r[0] for r in self.history]
            for curve,i in zip(self.curves,(a,b)):
                if i:
                    curve.setData(x,[r[i] for r in self.history])
                else:
                    curve.clear()

    def update_maps(self,s):
        for w in (self.map,self.mini,self.radar):
            if w.isVisible():
                w.s=s
                w.trail=self.trail
                w.update()

    def details(self,s,c,d):
        i=self.page
        if i not in self.values:
            if i==8:
                text='\n'.join(map(self.t.event,reversed(s['events'])))
                if self.events.toPlainText()!=text:
                    self.events.setPlainText(text)
            return
        t=self.t
        progress=f"{t('Hedef')}     {s['reached']} / {s['total']}\n{t('Tarama')}    {t.percent(format(s['coverage'],'.1f'))}\n{t('Çarpışma')}    {s['collisions']}"
        motors=f"{t('Sol')}  {s['left']*100:+.0f}%    {t('Sağ')}  {s['right']*100:+.0f}%"
        if i==0:
            txt=t('Etkin  ·  ')+t(MODES[s['mode']])+'\n'+motors+'\n'+progress
        elif i==2:
            txt=progress
        elif i==3:
            txt=(f"GPS    {d['lat']:.6f}°  {d['lon']:.6f}°\n{t('Hata')}   {d['gps_error']:.2f} m\n"
                 f"{t('Gerçek')}    {s['x']:.2f}, {s['y']:.2f} m\n{t('Ölçüm')}    {d['x']:.2f}, {d['y']:.2f} m\n"
                 f"IMU    {math.degrees(d['yaw'])%360:.1f}°   {math.degrees(d['omega']):.1f}°/s\n{t('İvme')}   {d['accel']:.2f} m/s²\n"
                 f"LiDAR min.    {min(d['ranges']):.2f} m\n{t('Kamera')}   {d['camera_source']}\n"
                 f"{t('Tespit')}   {len(d['detections'])}   •   {t('Eşleşme')}   {d.get('matched_count',0)}/{d.get('visible_count',0)}")
        elif i==4:
            txt=motors+f"\n{t(MODES[s['mode']])}\n{t('Dönüş')}    {math.degrees(s['omega']):.1f}°/s\n{t('Tahrik')}   {s['power_parts']['motors']:.1f} W"
        elif i==5:
            stats=pid_stats([(r[0],r[1]) for r in self.history],c['target_speed'])
            txt='\n'.join(t(k)+'   '+('—' if v is None else f'{v:.3f}') for k,v in stats.items())
        elif i==6:
            txt=(f"{t('Hazne')}   {s['kg']:.2f} / {c['capacity']:.1f} kg\n{t('Doluluk')}   {t.percent(format(100*s['kg']/c['capacity'],'.1f'))}\n"
                 f"{t('Toplanan')}    {s['count']}\n{t('Bantta')}    {s['belt_load']}\n{t('Kaçırılan')}    {s['missed']}\n"
                 f"{t('Verim')}   {t.percent(format(100*s['count']/max(1,s['count']+s['missed']),'.1f'))}\n{t('Bant')}    {s['wh_parts']['belt']:.3f} Wh")
        elif i==7:
            wh=c['voltage']*c['ah']*.8
            txt='\n'.join(f"{t(v)}    {s['power_parts'][k]:.1f} W  /  {s['wh_parts'][k]:.2f} Wh" for k,v in [('motors','Motor'),('belt','Bant'),('electronics','Elektronik')])
            txt+=f"\n\n{t('Kullanılabilir')}    {wh:.1f} Wh\n{t('Tüketim')}    {s['wh']:.3f} Wh\n{t('Akım')}    {s['power']/c['voltage']:.2f} A"
            if s['power']>0:
                txt+=f"\n{t('Bu yükte kalan')}    {60*(wh-s['wh'])/s['power']:.1f} {t('dk')}"
        elif i==9:
            txt=t('Kayıt')+f' #{self.replay}   ·   {self.position.value()+1}/{self.position.maximum()+1}' if self.replay else t('Kaydı bitirdikten sonra listeden bir görev seç.')
        elif i==10:
            txt='\n\n'.join(t(k)+'\n'+(t('Ölçüm yok') if v is None else f"{v:.1f} / {threshold} {t(unit)}    "+('✓' if v>=threshold else '↓')) for k,v,threshold,unit in score(s))
        else:
            txt=t('Paket reddedildi') if not s['link_ok'] else (t('Sanal bağlantı sağlam') if s['cmd']['loopback'] else t('Yerel SIL'))
        if i==11 and 'runtime' in s:
            txt+=f"\n{t('Komut gecikmesi')}   {s['runtime']['command_ms']:.1f} ms\n{t('Geciken döngü')}   {s['runtime']['overruns']}"
        self.values[i].setText(txt)

    def closeEvent(self,event):
        if self.display_window is not None:
            self.display_window.removeEventFilter(self)
            self.display_window=None
        if self.activity is not None:
            self.activity.active=False
        self.settings.sync()
        self.timer.stop()
        self.lab.cancel()
        self.lab.process.waitForFinished(1500)
        self.worker.send('quit')
        self.worker.join(2)
        try:
            self.db.close()
        except Exception as exc:
            QMessageBox.warning(self,self.t('Kayıt kapatılamadı'),self.t(str(exc)))
        QApplication.instance().applicationStateChanged.disconnect(self.focus_changed)
        super().closeEvent(event)

if __name__=='__main__':
    # The renderer and test drivers import Window from this same entry point.
    sys.modules['main']=sys.modules[__name__]
    if sys.argv[1:2]==['--godot-endurance']:
        from renderer_lab.endurance import run
        run(float(sys.argv[2]) if len(sys.argv)>2 else 600)
        sys.exit(0)
    if sys.argv[1:2]==['--godot-test']:
        from renderer_lab.check_live import run
        run(float(sys.argv[2]) if len(sys.argv)>2 else 6)
        sys.exit(0)
    configure_display()
    app=QApplication(sys.argv)
    app.setApplicationName('AquaSim Studio')
    app.setApplicationVersion(VERSION)
    app.setStyle('Fusion')
    if '--switch-test' in sys.argv:
        from switch_test import run
        i=sys.argv.index('--switch-test')+1
        seconds=int(sys.argv[i]) if i<len(sys.argv) else 60
        if seconds<3:
            sys.exit('Test süresi en az 3 saniye olmalı.')
        sys.exit(run(app,seconds))
    if '--frame-test' in sys.argv or '--drive-test' in sys.argv:
        from frame_test import run
        continuous='--drive-test' in sys.argv
        i=sys.argv.index('--drive-test' if continuous else '--frame-test')+1
        seconds=int(sys.argv[i]) if i<len(sys.argv) else (600 if continuous else 30)
        if seconds<3:
            sys.exit('Test süresi en az 3 saniye olmalı.')
        sys.exit(run(app,seconds,continuous))
    if '--windows-test' in sys.argv:
        from windows_test import run
        sys.exit(run(app,Window))
    if '--smoke-test' in sys.argv:
        from smoke import run
        sys.exit(run(app))
    if sys.platform=='darwin' and getattr(sys,'frozen',False):
        from renderer_lab.studio import MobileWindow
        w=MobileWindow()
    else:
        w=Window()
    w.show()
    sys.exit(app.exec())
