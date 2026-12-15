"""Drive deck widgets and input translation for AquaSim Studio."""

import math
from PySide6.QtCore import Qt, QEvent, QObject
from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import (QAbstractSpinBox, QCheckBox, QComboBox, QDoubleSpinBox,
    QFormLayout,QFrame,QHBoxLayout,QLabel,QLineEdit,QPlainTextEdit,QPushButton,QSpinBox,QApplication)
from panels import Chart



CAMERAS = dict(follow='Takip', top='Üstten', free='Serbest', fpv='Robot', map='2D harita',
               orbit='Yörünge', fixed='Sabit')
PROFILES = dict(eco='Ekonomik', balanced='Dengeli', quality='Yüksek')
LIMITS = {60:'60 FPS', 30:'30 FPS', 45:'45 FPS', 24:'24 FPS'}


class PanelCadence:
    """Back off dashboard repaints on either rendering or Qt input delays."""
    intervals = (.115, .235, .385)

    def __init__(self):
        self.level = self.slow = self.fast = 0
        self.ui_level = 0
        self.next_recovery = 0.
        self.last_poll = None

    def observe_poll(self, now):
        # Godot can draw at 60 Hz while Qt is too busy to deliver gestures.
        # React immediately, recover only after consecutive healthy seconds.
        gap = 0. if self.last_poll is None else now-self.last_poll
        self.last_poll = now
        if gap >= .050:
            self.ui_level = max(self.ui_level, 2 if gap >= .095 else 1)
            self.next_recovery = now+4.
        elif self.ui_level and now>=self.next_recovery:
            self.ui_level -= 1
            self.next_recovery = now+4.

    @property
    def interval(self):
        return self.intervals[max(self.level,self.ui_level)]

    def sample(self, fps, limit):
        ratio = fps / limit
        self.slow = self.slow + 1 if ratio < .88 else 0
        # Recover gradually. The middle rate is sustainable well before the
        # full dashboard is, especially when macOS limits processor speed.
        threshold = .81 if self.level == 2 else .96
        self.fast = self.fast + 1 if ratio >= threshold else 0
        if self.slow >= 2 and ratio < .68:
            self.level = 2
            self.fast = 0
        elif self.slow >= 2 and self.level == 0:
            self.level = 1
            self.fast = 0
        elif self.fast >= 4 and self.level:
            self.level -= 1
            self.fast = self.slow = 0


class SceneInput(QObject):
    """QtWebEngine creates its own child surface after page load on macOS."""
    def __init__(self, window):
        super().__init__(window)
        self.window = window

    def eventFilter(self, obj, event):
        category = event.type()
        if category in (QEvent.Type.KeyPress,QEvent.Type.KeyRelease):
            return self.window.isActiveWindow() and self.window.handle_key(event)
        if category != QEvent.Type.NativeGesture:
            return False
        window = self.window
        if window.is_map() or not window.web.isVisible():
            return False
        if not window.web.rect().contains(window.web.mapFromGlobal(event.globalPosition().toPoint())):
            return False
        gesture = event.gestureType()
        kind = Qt.NativeGestureType
        if gesture == kind.ZoomNativeGesture:
            # NSEvent magnification is an incremental scale delta.
            window.bridge.gesture.emit('zoom', math.log1p(max(-.95, event.value())), 0.)
        elif gesture == kind.RotateNativeGesture:
            window.bridge.gesture.emit('rotate', event.value(), 0.)
        elif gesture == kind.PanNativeGesture:
            mode = 'pan' if window.camera.currentData()=='top' or event.modifiers() & Qt.KeyboardModifier.ShiftModifier else 'orbit'
            window.bridge.gesture.emit(mode, event.delta().x(), event.delta().y())
        elif gesture == kind.SmartZoomNativeGesture:
            window.follow()
        elif gesture not in (kind.BeginNativeGesture, kind.EndNativeGesture):
            return False
        event.accept()
        return True


def read_display(settings):
    """Return supported saved values even if settings came from another version."""
    raw = settings.value('fps','60',type=str)
    limit = next((v for v in LIMITS if str(v) == raw), 60)
    profile = settings.value('profile','balanced')
    if profile not in PROFILES:
        profile='balanced'
    return limit, profile


def drive_mix(keys,boost=False):
    """Mix held keys with a common scale so a diagonal preserves its turn ratio."""
    forward = int(bool(keys & {Qt.Key.Key_W, Qt.Key.Key_Up})) - int(bool(keys & {Qt.Key.Key_S, Qt.Key.Key_Down}))
    turn = int(bool(keys & {Qt.Key.Key_A, Qt.Key.Key_Left})) - int(bool(keys & {Qt.Key.Key_D, Qt.Key.Key_Right}))
    f,t=(100,70) if boost else (70,48)
    left, right = f * forward - t * turn, f * forward + t * turn
    scale = max(100, abs(left), abs(right)) / 100
    return round(left/scale), round(right/scale)


CAMERA_DEFAULTS=dict(distance=5.,pitch=25,fov=60,sensitivity=100,smoothing=120,
                     autoCenter=False,reverseX=False,reverseY=False,relative='world')

DRIVE = {Qt.Key.Key_W,Qt.Key.Key_A,Qt.Key.Key_S,Qt.Key.Key_D,Qt.Key.Key_Up,
         Qt.Key.Key_Down,Qt.Key.Key_Left,Qt.Key.Key_Right}
SHORTCUTS = {
    Qt.Key.Key_E:'belt', Qt.Key.Key_Q:'eco', Qt.Key.Key_F:'follow',
    Qt.Key.Key_C:'cycle_camera',Qt.Key.Key_M:'toggle_map',Qt.Key.Key_H:'toggle_hud',
    Qt.Key.Key_P:'toggle',Qt.Key.Key_Tab:'maximize_scene',Qt.Key.Key_F11:'fullscreen',
    Qt.Key.Key_Escape:'exit_scene',Qt.Key.Key_Space:'halt',
}
HELP = ('W A S D  ·  Yön tuşları  ·  Shift hızlan\n'
        'Boşluk dur  ·  E konveyör  ·  Q Eco\n'
        'C kamera  ·  F takip  ·  B arkaya bak\n'
        'M harita  ·  H göstergeler  ·  P duraklat\n'
        'Tab sahne  ·  F11 tam ekran  ·  Esc çık')


class Deck:
    def build_camera_settings(self, l):
        self.rear=False
        self.boost=False
        self.last_camera='follow'
        self.camera_options={}
        self.camera_widgets={}
        form=QFormLayout()
        form.setContentsMargins(0,0,0,0)
        l.addLayout(form)
        for key,name,lo,hi,step,suffix in (
            ('distance','Mesafe',1.5,60,.5,' m'),('pitch','Eğim',3,89,1,'°'),
            ('fov','Görüş açısı',45,90,1,'°'),('sensitivity','Hassasiyet',10,200,5,' %'),
            ('smoothing','Yumuşatma',0,500,10,' ms')):
            w=QDoubleSpinBox() if key=='distance' else QSpinBox()
            if key=='distance':
                w.setDecimals(1)
            w.setRange(lo,hi)
            w.setSingleStep(step)
            w.setSuffix(suffix)
            w.setKeyboardTracking(False)
            try:
                value=type(CAMERA_DEFAULTS[key])(self.settings.value('camera/'+key,CAMERA_DEFAULTS[key]))
            except (ValueError, TypeError):
                value=CAMERA_DEFAULTS[key]
            w.setValue(value)
            self.camera_options[key]=w.value()
            w.valueChanged.connect(lambda v,k=key:self.camera_setting(k,v))
            self.camera_widgets[key]=w
            form.addRow(name,w)
        relative=QComboBox()
        relative.addItem('Dünya','world')
        relative.addItem('Robot','vessel')
        relative.setCurrentIndex(int(self.settings.value('camera/relative')=='vessel'))
        self.camera_options['relative']=relative.currentData()
        relative.currentIndexChanged.connect(lambda _:self.camera_setting('relative',relative.currentData()))
        self.camera_widgets['relative']=relative
        form.addRow('Yörünge',relative)
        for key,name in [('autoCenter','3 sn sonra ortala'),('reverseX','Yatayı ters çevir'),
                         ('reverseY','Dikeyi ters çevir')]:
            box=QCheckBox(name)
            box.setChecked(self.settings.value('camera/'+key,False,type=bool))
            self.camera_options[key]=box.isChecked()
            box.toggled.connect(lambda v,k=key:self.camera_setting(k,v))
            self.camera_widgets[key]=box
            l.addWidget(box)
        defaults=QPushButton('Kamera ayarlarını sıfırla')
        defaults.clicked.connect(self.restore_camera)
        l.addWidget(defaults)

    def restore_camera(self):
        for k,w in self.camera_widgets.items():
            val=CAMERA_DEFAULTS[k]
            if isinstance(w,QCheckBox):
                w.setChecked(val)
            elif isinstance(w,QComboBox):
                w.setCurrentIndex(w.findData(val))
            else:
                w.setValue(val)
        self.follow()

    def camera_setting(self,key,value):
        self.camera_options[key]=value
        self.settings.setValue('camera/'+key,value)
        self.show_frame(self.state)

    def change_quality(self,*_):
        self.profile=self.quality.currentData()
        self.settings.setValue('profile',self.profile)
        self.settings.sync()
        self.show_frame(self.state)

    def reset_camera(self):
        self.bridge.gesture.emit('reset',0.,0.)

    def select_camera(self,name):
        if self.page==2:
            self.switch(0)
        self.camera.setCurrentIndex(self.camera.findData(name))

    def follow(self):
        self.select_camera('follow')
        self.reset_camera()

    def cycle_camera(self):
        choices=['follow','orbit','free','fixed','fpv','top']
        current=self.camera.currentData()
        self.select_camera(choices[(choices.index(current)+1)%len(choices)] if current in choices else 'follow')

    def toggle_map(self):
        self.select_camera(self.last_camera if self.is_map() else 'map')

    def build_hud(self):
        self.hud_on=True
        self.full_scene=False
        self.hud=QFrame(self.stack)
        self.hud.setObjectName('hud')
        bar=QHBoxLayout(self.hud)
        bar.setContentsMargins(12,8,8,8)
        self.hud_text=QLabel()
        self.hud_text.setObjectName('hudValue')
        bar.addWidget(self.hud_text)
        for text,fn in [('Takip',self.follow),('Kamera',self.cycle_camera),('Çık',self.exit_scene)]:
            b=QPushButton(text)
            b.clicked.connect(fn)
            bar.addWidget(b)
        self.radar=Chart(True)
        self.radar.setParent(self.stack)
        self.radar.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hud_status=QLabel(self.stack)
        self.hud_status.setObjectName('hudStatus')
        self.overlays=(self.hud,self.radar,self.hud_status)
        self.place_hud()

    def place_hud(self):
        shown=self.immersive and self.hud_on
        for w in self.overlays:
            w.setVisible(shown)
            if shown:
                w.raise_()
        if shown:
            width,height=self.stack.width(),self.stack.height()
            self.hud.move(16,16)
            self.radar.setGeometry(width-238,height-164,222,148)
            self.size_hud()

    def size_hud(self):
        # Text changes do not require re-stacking all three overlays.
        for widget in (self.hud,self.hud_status):
            hint=widget.sizeHint()
            if hint != widget.size():
                widget.resize(hint)
        self.hud_status.move(16,self.stack.height()-16-self.hud_status.height())

    def update_hud(self,s):
        if not self.immersive or not self.hud_on:
            return
        t=self.t
        battery=t.percent(f"{s['battery']:.0f}")
        left=t.percent(f"{s['left']*100:+.0f}")
        right=t.percent(f"{s['right']*100:+.0f}")
        area=t.percent(f"{s['coverage']:.0f}")
        self.hud_text.setText(f"{self.clock.text()}    {s['speed']:.2f} m/s    {math.degrees(s['yaw'])%360:03.0f}°"
                              f"    {t('Pil')} {battery}    {s['power']:.0f} W    {t('Çöp')} {s['count']}/{s['cfg']['trash_count']}")
        self.hud_status.setText(f"{self.scene_title.text()}   ·   {self.camera.currentText()}   ·   {self.fps.text()}\n"
                                f"{t('Sol')} {left}   {t('Sağ')} {right}   "
                                f"{t('Bant')} {t('açık' if s['belt'] else 'kapalı')}   ·   {t('P duraklat' if self.running else 'P başlat')}   ·   {t('H gizle')}\n"
                                f"{s['distance']:.1f} m   ·   {t('Alan')} {area}   ·   {t('Hedef')} {s['reached']}/{s['total']}"
                                +('   ·   Eco' if s['cfg'].get('eco') else ''))
        self.size_hud()

    def graph_visibility(self):
        self.graph.setVisible(self.toggle_chart.isChecked() and not self.immersive)
        if self.graph.isVisible():
            self.show_frame(self.state)

    def panel_visibility(self):
        self.right.setVisible(self.toggle_right.isChecked() and not self.immersive)

    def toggle_hud(self):
        if not self.immersive:
            self.maximize_scene()
        else:
            self.hud_on=not self.hud_on
            self.place_hud()
            self.show_frame(self.state)

    def maximize_scene(self):
        if self.immersive:
            self.exit_scene()
            return
        self.resume_layout=(not self.nav.isHidden(), self.mid.sizes(),self.left.sizes())
        self.immersive=True
        self.hud_on=True
        for w in (self.nav,self.bar,self.stats,self.head,self.right,self.graph,self.log,self.hint):
            w.hide()
        for l in (self.shell,self.view_layout):
            l.setContentsMargins(0,0,0,0)
        self.place_hud()
        self.show_frame(self.state)
        self.stack.setFocus()

    def fullscreen(self):
        if self.full_scene:
            self.exit_scene()
            return
        if not self.immersive:
            self.maximize_scene()
        self.previous_state=self.windowState()
        self.full_scene=True
        self.showFullScreen()

    def exit_scene(self):
        if not self.immersive:
            return
        if self.full_scene:
            self.full_scene=False
            self.setWindowState(self.previous_state)
        self.immersive=False
        self.place_hud()
        nav,mid,left=self.resume_layout
        self.nav.setVisible(nav)
        for w in (self.bar,self.stats,self.head,self.log,self.hint):
            w.show()
        self.graph.setVisible(self.toggle_chart.isChecked())
        self.panel_visibility()
        self.shell.setContentsMargins(10,10,10,10)
        self.view_layout.setContentsMargins(8,8,8,8)
        self.mid.setSizes(mid)
        self.left.setSizes(left)
        self.show_frame(self.state)

    def handle_key(self,event):
        k=event.key()
        pressed=event.type()==QEvent.Type.KeyPress
        # Release still belongs to the drive deck when focus or modifiers change mid-press.
        if not pressed:
            if k in self.keys:
                if not event.isAutoRepeat():
                    self.keys.discard(k)
                    self.mix_held()
                return True
            if k==Qt.Key.Key_B and self.rear:
                if not event.isAutoRepeat():
                    self.rear=False
                    self.show_frame(self.state)
                return True
            if k==Qt.Key.Key_Shift and self.boost:
                self.boost=False
                if self.keys:
                    self.mix_held()
                return False
            return False
        if QApplication.activeModalWidget() or QApplication.activePopupWidget():
            return False
        if event.modifiers() & ~(Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.KeypadModifier):
            return False
        focus=QApplication.focusWidget()
        if isinstance(focus,(QLineEdit,QAbstractSpinBox)) or (isinstance(focus,QPlainTextEdit) and not focus.isReadOnly()):
            if k not in (Qt.Key.Key_Escape,Qt.Key.Key_Space,Qt.Key.Key_F11):
                return False
        if k==Qt.Key.Key_Shift:
            self.boost=True
            if self.keys:
                self.mix_held()
            return False
        if k not in DRIVE and k not in SHORTCUTS and k!=Qt.Key.Key_B:
            return False
        if self.replay and (k in DRIVE or k in (Qt.Key.Key_Space,Qt.Key.Key_E,Qt.Key.Key_Q)):
            return False
        if event.isAutoRepeat():
            return True
        if k in DRIVE:
            self.keys.add(k)
            self.boost=self.boost or bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
            self.mix_held()
        elif k==Qt.Key.Key_B:
            self.rear=True
            self.show_frame(self.state)
        elif k in (Qt.Key.Key_Q,Qt.Key.Key_E):
            getattr(self,SHORTCUTS[k]).toggle()
        else:
            getattr(self,SHORTCUTS[k])()
        event.accept()
        return True

    def mix_held(self):
        a,b=drive_mix(self.keys,self.boost)
        self.drive(a,b)
        for k,button in self.drive_keys.items():
            button.setDown(k in self.keys)

    def release_held(self):
        self.keys.clear()
        self.boost=False
        self.rear=False
        for button in self.drive_keys.values():
            button.setDown(False)

    def mouse_drive(self,key,pressed):
        if self.replay:
            return
        if pressed:
            self.keys.add(key)
        else:
            self.keys.discard(key)
        self.mix_held()

    def set_thrust(self,left,right):
        for slider,v in zip(self.sliders,(left,right)):
            with QSignalBlocker(slider):
                slider.setValue(v)
        self.slider_labels()

    def slider_labels(self):
        for slider,label,name in zip(self.sliders,self.motor_titles,('Sol motor','Sağ motor')):
            label.setText(f'{self.t(name)}    {slider.value():+d} %')

    def slider_drive(self,*_):
        self.slider_labels()
        self.drive(*(s.value() for s in self.sliders))

    def sync_card(self,*_):
        selected=self.mode.currentData()
        self.pending=True
        for name,b in self.cards.items():
            b.setChecked(selected==name)
        if selected!='manual':
            self.planner.setCurrentIndex(self.planner.findData(selected))
        self.mission_caption()

    def mission_caption(self):
        selected=self.mode.currentData()
        self.draft_label.setText(self.t('Seçim  ·  {mode}').format(mode=self.mode.currentText()))
        self.t.caption(self.start_button,'Manuel kontrolü al' if selected=='manual' else 'Görevi başlat')

    def draft(self,name):
        if self.mode.currentData()==name:
            self.sync_card()
        else:
            self.mode.setCurrentIndex(self.mode.findData(name))

    def start_mission(self):
        if self.replay:
            return
        name=self.mode.currentData()
        if name in ('waypoint','astar') and not self.points:
            self.switch(2)
            self.t.caption(self.guidance,'Önce bir hedef seç.')
            return
        self.release_held()
        self.set_thrust(0,0)
        self.halted=False
        self.pending=False
        self.active_mode=name
        if name!='manual':
            self.worker.send('route',self.points.copy())
        if name in ('lawn','waste'):
            with QSignalBlocker(self.belt):
                self.belt.setChecked(True)
            self.belt2.setChecked(True)
        self.update_cmd()
        self.set_running(True)
