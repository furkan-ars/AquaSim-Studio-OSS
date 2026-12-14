"""Timed UI integration checks. Use an isolated session and never touch operator data."""
import sys
import tempfile
import traceback
from pathlib import Path
from PySide6.QtCore import QTimer, QSettings, Qt
from PySide6.QtTest import QTest
from statistics import median

def run(app):
    from main import Window,write_pdf
    from scene_check import check_scene
    def fail(*args):
        traceback.print_exception(*args)
        app.exit(1)
    sys.excepthook=fail
    with tempfile.TemporaryDirectory() as folder:
        w=Window(folder)
        w.setWindowTitle("AquaSim Studio · Otomatik arayüz testi · Pencereyi açık tutun")
        app.applicationStateChanged.connect(lambda state:
            print("Window state", state.name, w.state["t"], "halted", w.halted, flush=True))
        w.resize(1280,780)
        w.show()
        samples={'standard':[],'dense':[],'power':[]}
        def measure(fps):
            if w.page==0 and w.state['t']>=2:
                key='power' if w.fps_limit==30 else 'dense' if w.state['cfg']['trash_count']==100 else 'standard'
                samples[key].append(round(fps,1))
        w.frame_rate.connect(measure)
        def shot(i):
            print(i,w.webgl,w.state['t'],w.fps.text(),w.state['sensor']['camera_source'],len(w.state['sensor']['detections']),flush=True)
            if i in (0,'manual','orbit','light','dense',1):
                check_scene(w, str(i)).save(str(Path(folder) / f"aqua-scene-{i}.png"))
            w.grab().save(str(Path(folder) / f"aqua-{i}.png"))
        def begin():
            shot(0)
            assert not w.light and w.fps_limit==60
            w.theme_btn.click()
            assert w.light and w.mini.colors==w.map.colors
            assert w.mini.colors['surface']=='#ffffff'
            w.start_button.click()
            assert QTest.qWaitForWindowActive(w, 2000), 'Drive window has no keyboard focus'
            QTest.keyPress(w,Qt.Key.Key_W)
            assert Qt.Key.Key_W in w.keys, "W press did not reach the drive controls"
            w.bridge.gesture.emit('orbit',160.,-30.)
            w.bridge.gesture.emit('zoom',-.6,0.)
        def orbit():
            assert w.active_mode=='manual' and w.state['left']>0 and w.state['distance']>.05, (
                w.active_mode, w.state['left'], w.state['distance'], w.isActiveWindow(),
                w.halted, w.running, w.state['status'])
            shot('manual')
            QTest.keyRelease(w,Qt.Key.Key_W)
            assert not w.keys
            w.cards['astar'].click()
            w.start_button.click()
            w.maximize_scene()
            w.bridge.gesture.emit('orbit',300.,10.)
        def follow():
            assert w.active_mode=='astar' and w.immersive and w.state['mode']=='astar'
            shot('orbit')
            QTest.keyClick(w,Qt.Key.Key_F)
            assert w.camera.currentData()=='follow' and w.running
            w.exit_scene()
        def stress():
            shot('light')
            w.set_running(False)
            w.controls['trash_count'].setValue(100)
            w.controls['obstacle_count'].setValue(20)
            w.reset()
            QTimer.singleShot(500,drive)
        def drive():
            w.record_toggle()
            w.cards['astar'].click()
            w.start_button.click()
        def power_saver():
            shot('dense')
            w.limit.setCurrentIndex(1)
            saved=QSettings(str(Path(folder)/'display.ini'),QSettings.Format.IniFormat)
            assert saved.value('theme')=='light' and saved.value('fps')=='30'
        def tabs():
            shot(1)
            assert len(w.state['obstacles'])==20 and w.state['cfg']['trash_count']==100
            assert w.webgl and w.state['sensor']['camera_source']=='opencv'
            assert w.fps_limit==30
            w.limit.setCurrentIndex(0)
            for i in range(12):
                w.switch(i)
            w.switch(3)
            w.toggle_map()
        def replay():
            assert w.state['sensor']['camera_source']=='opencv' and w.is_map()
            w.follow()
            shot(2)
            w.record_toggle()
            w.switch(9)
            w.load_session()
            w.seek(w.position.maximum())
            assert w.state['t']>0
            write_pdf(w.state,str(Path(folder)/'test.pdf'))
            w.live()
            w.switch(2)
            w.planner.setCurrentIndex(2)
            w.pick(2,2)
            w.pick(10,13)
            w.navigate()
            w.switch(2)
        def finish():
            shot(3)
            w.theme_btn.click()
            assert not w.light
            for stage,rates in samples.items():
                if rates:
                    print(stage,'median',median(rates),'samples',rates,flush=True)
            w.close()
            app.quit()
        # Screenshot encoding and theme changes can take longer than the
        # next deadline on a throttled Mac. Give each action its full interval.
        steps=iter([(6000,begin),(1950,orbit),(2350,follow),(6700,stress),
                    (13500,power_saver),(5800,tabs),(3200,replay),(2500,finish)])
        def schedule():
            delay,action=next(steps)
            def advance():
                action()
                if action is not finish:
                    schedule()
            QTimer.singleShot(delay,advance)
        schedule()
        return app.exec()

if __name__=='__main__':
    from main import QApplication,configure_display
    configure_display()
    app=QApplication([])
    app.setStyle('Fusion')
    app.setApplicationName('AquaSim Studio Test')
    sys.exit(run(app))
