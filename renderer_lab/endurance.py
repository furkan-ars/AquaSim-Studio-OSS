"""Wall-clock Godot endurance run. Real input handlers, isolated mission data."""
import json
import math
import sys
import tempfile
import time
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt, QTimer
from PySide6.QtGui import QKeyEvent, QWheelEvent
from .studio import QApplication, MobileWindow, configure_display, VERSION


def summarize(rows):
    gaps = sorted(g for row in rows for g in row['gaps_us'])
    elapsed = sum(gaps)
    return dict(seconds=elapsed/1e6, frames=len(gaps), fps=len(gaps)*1e6/elapsed,
                worst_ms=gaps[-1]/1000, above100=sum(g>100000 for g in gaps),
                above33=sum(g>33333 for g in gaps),
                p99_ms=gaps[math.ceil(.99*len(gaps))-1]/1000,
                min_fps=min(row['fps'] for row in rows),
                max_step_deg=max(row['step_deg'] for row in rows),
                cameras=sorted({row['camera'] for row in rows}))


def run(seconds=600):
    if not math.isfinite(seconds) or seconds<12:
        raise ValueError('Test süresi en az 12 saniye olmalı.')
    configure_display()
    app=QApplication([])
    app.setApplicationName('AquaSim Studio')
    app.setStyle('Fusion')
    zero=time.monotonic()
    started=None
    rows=[]
    measured=0
    gestures=0
    longest=0.
    last_tick=None
    phase=None
    changes={}
    error=None

    def log(event,**values):
        print(json.dumps(dict(event=event,wall=round(time.monotonic()-zero,4),**values),
                         ensure_ascii=False,separators=(',',':')),flush=True)

    class Probe(MobileWindow):
        def set_covered(self,covered):
            if self.covered!=covered:
                changes[self.exposure+1]=(time.monotonic(),covered)
                log('covered',value=covered,seq=self.exposure+1)
            super().set_covered(covered)

        def message(self,msg):
            nonlocal measured
            super().message(msg)
            if msg.startswith('exposure '):
                seq=int(float(msg.split()[1]))
                if seq in changes:
                    when,hidden=changes.pop(seq)
                    log('exposure_drawn',seq=seq,hidden=hidden,ms=1000*(time.monotonic()-when))
            if msg.startswith('stats ') and started is not None:
                row=self.frame_samples[-1]
                rows.append(row)
                measured+=row['elapsed_us']
                log('sample',covered=self.covered,active=self.isActiveWindow(),
                    ui_level=self.panel_cadence.ui_level,
                    sensor=self.state['sensor'].get('camera_source'),
                    distance_m=self.state['distance'],speed=self.state['speed'],**row)

    def key(k,down=True):
        w.handle_key(QKeyEvent(QEvent.Type.KeyPress if down else QEvent.Type.KeyRelease,
                               k,Qt.KeyboardModifier.NoModifier))

    def tick():
        nonlocal started,gestures,longest,last_tick,phase
        now=time.monotonic()
        if started is None:
            if not w.connected:
                if now-zero>40:
                    raise RuntimeError(w.reason or 'Godot bağlantı zaman aşımı')
                return
            started=now
            log('start',version=VERSION,seconds=seconds,warmup=w.warmup,
                active=w.isActiveWindow(),covered=w.covered)
            w.set_running(True)
            w.belt.setChecked(True)
            w.drive(46,67)
        if not w.connected or w.reason or not w.embedded():
            raise RuntimeError(w.reason or 'Godot bağlantısı kesildi')
        elapsed=now-started
        if elapsed>seconds+20:
            raise TimeoutError('Çizim süresi tamamlanamadı')
        if last_tick:
            gap=(now-last_tick)*1000
            longest=max(longest,gap)
            if gap>100:
                log('ui_gap',ms=gap)
        last_tick=now
        if elapsed>=seconds and measured>=seconds*1e6:
            modes={m:summarize([r for r in rows if r['mode']==m]) for m in {r['mode'] for r in rows}}
            if not {'Manuel','A* rota'}<=modes.keys() or not gestures:
                raise RuntimeError('Test senaryoları eksik')
            log('done',total=summarize(rows),by_mode=modes,ui_max_ms=longest,gestures=gestures,
                sim_s=w.state['t'],distance_m=w.state['distance'],waypoints=w.state['reached'])
            app.quit()
            return
        autonomous=elapsed>=seconds/2
        if autonomous and w.active_mode!='astar':
            w.points=w.points*4
            w.draft('astar')
            w.start_mission()
            log('astar')
        # Repeatedly exercise the same angles in manual and autonomous mode.
        span=min(40.,seconds/2)
        pos=(elapsed-(seconds/2 if autonomous else 0))%span
        stages=['follow','belt','orbit','free','fixed','top','fpv','rear','return','follow']
        n=int(pos*len(stages)/span)
        if phase!=(autonomous,n):
            phase=autonomous,n
            name=stages[n]
            if name=='rear':
                key(Qt.Key.Key_B)
            elif name=='return':
                key(Qt.Key.Key_B,False)
                key(Qt.Key.Key_F)
            else:
                w.select_camera(name)
            log('camera',name=name)
        if n in (0,2,3,5,9):
            delta=QPoint(3 if n<4 else -3,round(3*math.cos(pos*3)))
            center=QPointF(w.surface.rect().center())
            event=QWheelEvent(center,center,delta,QPoint(),Qt.MouseButton.NoButton,
                              Qt.KeyboardModifier.NoModifier,Qt.ScrollPhase.ScrollUpdate,False)
            QApplication.sendEvent(w.surface,event)
            gestures+=1

    def checked_tick():
        nonlocal error
        try:
            tick()
        except Exception as exc:
            error=exc
            app.quit()

    app.applicationStateChanged.connect(lambda state:log('application',state=state.name))
    with tempfile.TemporaryDirectory() as folder:
        w=Probe(folder)
        w.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        w.show()
        timer=QTimer()
        timer.setTimerType(Qt.TimerType.PreciseTimer)
        timer.timeout.connect(checked_tick)
        timer.start(16)
        try:
            app.exec()
        finally:
            timer.stop()
            if not w.closing:
                w.close()
            app.sendPostedEvents(None,QEvent.Type.DeferredDelete)
            app.processEvents()
    if error:
        raise error
    if measured<seconds*1e6:
        raise RuntimeError('Test tamamlanmadan kapatıldı')


if __name__=='__main__':
    run(float(sys.argv[1]) if len(sys.argv)>1 else 600)
