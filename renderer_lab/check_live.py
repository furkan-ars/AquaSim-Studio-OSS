"""End-to-end smoke run with real Qt, OpenCV, Godot and a temporary database."""
import json
import sys
import tempfile
import time
from .studio import QApplication, MobileWindow, configure_display, HERE
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtCore import QStandardPaths
from pathlib import Path


class Check(MobileWindow):

    def message(self, msg):
        if msg!='beat':
            print(msg, flush=True)
        super().message(msg)


def run(seconds=6):
    configure_display()
    app=QApplication([])
    app.setApplicationName('AquaSim Studio')
    app.setStyle('Fusion')
    if getattr(sys,'frozen',False):
        output=Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.CacheLocation))/'tests'
    else:
        output=HERE.parent/'build/renderer-lab'
    output.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        w=Check(tmp)
        w.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        w.show()
        def wait(until, limit=5):
            start=time.monotonic()
            while time.monotonic()-start<limit:
                app.processEvents()
                if until():
                    return
                time.sleep(.002)
            raise AssertionError((w.reason,w.connected,w.running,w.frame_samples[-1:],w.state['t'],w.state['status']))
        try:
            wait(lambda: w.connected, 40)
            def key(k,down=True):
                event=QKeyEvent(QEvent.Type.KeyPress if down else QEvent.Type.KeyRelease,
                                k,Qt.KeyboardModifier.NoModifier)
                w.surface.setFocus()
                assert w.handle_key(event)
            assert w.stack.currentWidget() is w.surface and w.embedded()
            w.record_toggle()
            key(Qt.Key.Key_P)
            key(Qt.Key.Key_E)
            key(Qt.Key.Key_W)
            w.surface.adjust(.43,.05,.15)
            wait(lambda: w.frame_samples and w.frame_samples[-1]['travel']>.2)
            assert w.frame_samples[-1]['angle']<-.4 and w.frame_samples[-1]['distance']>5
            key(Qt.Key.Key_F)
            wait(lambda: abs(w.frame_samples[-1]['angle'])<.001)
            if Qt.Key.Key_W in w.keys:  # Deactivation also releases held keys.
                key(Qt.Key.Key_W,False)
            wait(lambda: not w.keys and w.state['cmd']['left']==0)
            wait(lambda: w.state['sensor']['camera_ok'])
            if w.state['distance']<=.25:
                # A focus change correctly stops held keys. Finish the motion
                # check with a direct simulated command without taking focus.
                w.drive(46,67)
                wait(lambda: w.state['distance']>.25)
                w.drive(0,0)
            assert w.webgl and w.embedded() and w.state['distance']>.25
            w.select_camera('belt')
            recorded = w.db.active
            renderer = w.proc.processId()
            w.language_combo.setCurrentIndex(w.language_combo.findData('en'))
            assert w.camera.currentText() == 'Conveyor' and w.running
            assert w.db.active == recorded and w.proc.processId() == renderer
            assert w.cards['astar'].text() == 'A* route'
            wait(lambda: w.frame_samples[-1]['angle']>2.8)
            data=w.frame_samples[-1]
            assert abs(data['slat']-.928*(.5-(data['travel']/1.2)%1))<.0001
            w.faults['jam'].setChecked(True)
            wait(lambda: not w.state['belt'])
            distance=w.state['belt_travel']
            wait(lambda: abs(w.frame_samples[-1]['travel']-distance)<.0001)
            start=w.state['t']
            wait(lambda: w.state['t']>start+1.2)
            assert abs(w.frame_samples[-1]['travel']-distance)<.0001
            w.faults['jam'].setChecked(False)
            wait(lambda: w.frame_samples[-1]['travel']>distance+.1)
            w.maximize_scene()
            w.follow()
            w.exit_scene()
            w.switch(2)
            assert w.stack.currentWidget() is w.map
            w.switch(1)
            assert w.stack.currentWidget() is w.surface
            w.switch(0)
            w.draft('astar')
            w.start_mission()
            wait(lambda: w.state['mode']=='astar')
            t=w.state['t']
            wait(lambda: w.state['t']>t+seconds, max(120,seconds*1.5))
            assert any(r['mode']=='A* rota' for r in w.frame_samples)
            assert w.state['sensor']['camera_ok'] and w.state['sensor']['camera_source']=='opencv'
            w.set_running(False)
            w.stop_record()
            w.load_session()
            assert w.replay
            replay_id = w.replay
            w.language_combo.setCurrentIndex(w.language_combo.findData('tr'))
            assert w.replay == replay_id and w.camera.currentText() == 'Takip'
            assert w.proc.processId() == renderer
            print('LANGUAGE CHECK OK', flush=True)
            wait(lambda: w.frame_samples[-1]['t']<.2)
            w.seek(w.position.maximum())
            wait(lambda: bool(w.frame_samples and w.frame_samples[-1]['t']>=w.state['t']-.15))
            w.reset()
            wait(lambda: w.state['generation']==1 and w.state['t']==0)
            wait(lambda: w.frame_samples[-1]['t']==0)
            w.toggle_viewer()
            wait(lambda: not w.connected and not w.is_map())
            assert w.web.isVisible()
            samples=list(w.frame_samples)
            w.toggle_viewer()
            wait(lambda: w.connected, 40)
            w.set_running(True)
            wait(lambda: w.frame_samples and w.frame_samples[-1]['t']>.5)
            (output/'live.json').write_text(json.dumps(samples,indent=2))
            print('LIVE CHECK OK',output/'live.json',flush=True)
        finally:
            w.close()
            app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            app.processEvents()


if __name__=='__main__':
    run(float(sys.argv[1]) if len(sys.argv)>1 else 6)
