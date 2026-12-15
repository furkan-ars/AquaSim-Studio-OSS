"""Exercise Qt controls without creating a browser process or touching user settings."""
import json
import pytest
from PySide6.QtCore import Qt, Signal
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QWidget
from drive_ui import drive_mix

K=Qt.Key


class WebStandIn(QWidget):
    renderProcessTerminated=Signal()

    def page(self):
        return self

    def setBackgroundColor(self,*_):
        pass

    def setWebChannel(self,*_):
        pass

    def load(self,*_):
        pass


@pytest.fixture
def deck(tmp_path,monkeypatch):
    monkeypatch.setenv('QT_QPA_PLATFORM','offscreen')
    import main
    monkeypatch.setattr(main,'QWebEngineView',WebStandIn)
    app=main.QApplication.instance() or main.QApplication([])
    app.setStyle('Fusion')
    w=main.Window(tmp_path)
    w.resize(1240,780)
    w.show()
    w.activateWindow()
    app.processEvents()
    try:
        yield w
    finally:
        w.close()
        app.processEvents()


def test_mixer():
    assert drive_mix(set()) == (0,0)
    assert drive_mix({K.Key_W,K.Key_S}) == (0,0)
    assert drive_mix({K.Key_A}) == (-48,48)
    assert drive_mix({K.Key_D}) == (48,-48)
    assert drive_mix({K.Key_Up},True) == (100,100)
    assert drive_mix({K.Key_S},True) == (-100,-100)
    a,b=drive_mix({K.Key_W,K.Key_A})
    assert 0<a<b==100


def test_mission_draft_and_manual_takeover(deck):
    w=deck
    w.cards['astar'].click()
    assert not w.running and w.active_mode=='manual'
    w.start_button.click()
    assert w.running and w.active_mode=='astar'
    w.cards['waste'].click()
    assert w.active_mode=='astar'
    QTest.keyClick(w,K.Key_E)
    assert w.belt.isChecked() and w.active_mode=='astar'
    QTest.keyClick(w,K.Key_Q)
    assert w.eco.isChecked()
    QTest.keyPress(w,K.Key_W)
    assert w.active_mode=='manual' and [s.value() for s in w.sliders]==[70,70]
    QTest.keyPress(w,K.Key_D)
    assert w.sliders[0].value()>w.sliders[1].value()
    QTest.keyRelease(w,K.Key_D)
    QTest.keyRelease(w,K.Key_W)
    assert [s.value() for s in w.sliders]==[0,0]
    QTest.keyPress(w,K.Key_S)
    w.focus_changed(Qt.ApplicationState.ApplicationInactive)
    assert not w.keys and w.halted and not w.belt.isChecked()
    assert [s.value() for s in w.sliders]==[0,0]


def test_camera_display_changes_leave_mission_untouched(deck):
    w=deck
    w.webgl=True
    frames=[]
    w.bridge.frame.connect(lambda payload:frames.append(json.loads(payload)))
    w.mode.setCurrentIndex(3)
    w.toggle()
    assert w.active_mode=='astar'
    QTest.keyClick(w,K.Key_C)
    assert w.camera.currentData()=='orbit'
    QTest.keyPress(w,K.Key_B)
    assert frames[-1]['rear']
    QTest.keyRelease(w,K.Key_B)
    assert not frames[-1]['rear']
    QTest.keyClick(w,K.Key_M)
    assert w.is_map() and frames[-1]['background']
    QTest.keyClick(w,K.Key_M)
    assert w.camera.currentData()=='orbit'
    QTest.keyClick(w,K.Key_F)
    assert w.camera.currentData()=='follow'
    w.quality.setCurrentIndex(w.quality.findData('quality'))
    w.limit.setCurrentIndex(w.limit.findData(45))
    w.camera_widgets['fov'].setValue(77)
    assert frames[-1]['profile']=='quality' and frames[-1]['fpsLimit']==45
    assert frames[-1]['cameraSettings']['fov']==77
    assert w.active_mode=='astar' and w.running
    QTest.keyClick(w,K.Key_Space)
    assert w.halted and w.active_mode=='manual'


def test_layout_shortcuts_and_momentary_mouse(deck):
    w=deck
    forward=w.drive_keys[K.Key_W]
    QTest.mousePress(forward,Qt.MouseButton.LeftButton)
    assert w.sliders[0].value()==70
    QTest.mouseRelease(forward,Qt.MouseButton.LeftButton)
    assert not w.keys and w.sliders[0].value()==0
    w.toggle_chart.click()
    assert w.graph.isHidden()
    QTest.keyClick(w,K.Key_Tab)
    assert w.immersive and w.hud.isVisible() and w.radar.isVisible()
    QTest.keyClick(w,K.Key_H)
    assert w.hud.isHidden() and w.radar.isHidden()
    QTest.keyClick(w,K.Key_Escape)
    assert not w.immersive and w.graph.isHidden() and not w.right.isHidden()
    QTest.keyClick(w,K.Key_F11)
    assert w.full_scene and w.isFullScreen()
    QTest.keyClick(w,K.Key_Escape)
    assert not w.immersive and not w.isFullScreen()


def test_process_experiment(deck):
    w = deck
    w.lab.count.setValue(1)
    w.lab.seconds.setValue(1)
    w.lab.start()
    assert w.lab.process.waitForFinished(15000)
    assert len(w.lab.rows)==4
    assert w.lab.export.isEnabled()


def test_manual_motion_is_visual_only_and_bound_to_current_report(deck):
    w=deck
    w.webgl=True
    w.running=True
    w.last=w.worker.latest
    state=w.state
    frames=[]
    w.bridge.frame.connect(lambda data:frames.append(json.loads(data)))
    motion=(w.last,{'t':state['t']+.02,'x':7.,'left':.7})
    w.send_scene(state,motion)
    assert frames[-1]['fastMotion'] and frames[-1]['x']==7.
    assert state['x']!=7. and state['t']==0.
    w.send_scene(state,(object(),motion[1]))
    assert frames[-1]['x']==state['x']
    w.send_scene(dict(state,generation=w.generation+1),motion)
    assert not frames[-1]['fastMotion'] and frames[-1]['t']==state['t']
    w.send_scene(dict(state,mode='astar'),motion)
    assert not frames[-1]['fastMotion'] and frames[-1]['t']==state['t']
    w.replay=1
    w.send_scene(state,motion)
    assert not frames[-1]['fastMotion'] and frames[-1]['t']==state['t']
    w.replay=None
    w.running=False
    w.send_scene(state,motion)
    assert not frames[-1]['fastMotion'] and frames[-1]['t']==state['t']


def test_occlusion_suspends_only_display_and_recovers_latest_pose(deck):
    w=deck
    w.webgl=True
    w.running=True
    frames=[]
    w.bridge.frame.connect(lambda payload:frames.append(json.loads(payload)))
    w.focus_changed(Qt.ApplicationState.ApplicationInactive)
    assert not w.covered and w.live_manual_scene(w.state)
    w.set_covered(True)
    w.set_covered(True)
    assert len(frames)==1 and frames[-1]['background'] and frames[-1]['capture']
    assert not frames[-1]['fastMotion']
    clock=w.clock.text()
    w.consume(dict(w.state,t=3.5,x=7.))
    assert w.clock.text()==clock and w.history[-1][0]==3.5
    assert frames[-1]['t']==3.5 and frames[-1]['background']
    w.set_covered(False)
    QTest.qWait(1)
    assert w.running and w.clock.text()!=clock and not frames[-1]['background']
    assert frames[-1]['x']==7. and frames[-1]['fastMotion']
    w.set_covered(True)
    w.set_covered(False)
    w.set_covered(True)
    QTest.qWait(1)
    assert frames[-1]['background']


def test_expanded_hud_updates_and_restores_dashboard(deck):
    w=deck
    w.maximize_scene()
    old_text=w.tiles[0].text()
    changed=dict(w.state,speed=1.31,t=7.3)
    w.show_frame(changed,periodic=True)
    assert '1.31' in w.hud_text.text() and w.tiles[0].text()==old_text
    assert w.hud.isVisible() and w.hud_status.isVisible()
    w.exit_scene()
    assert '1.31' in w.tiles[0].text() and not w.hud.isVisible()


def test_macos_activity_only_while_playing(deck):
    if deck.activity is None:
        pytest.skip('NSProcessInfo is only used on macOS')
    assert not deck.activity.active
    deck.set_running(True)
    deck.set_running(True)
    assert deck.activity.active
    deck.focus_changed(Qt.ApplicationState.ApplicationInactive)
    assert deck.activity.active
    deck.set_running(False)
    assert not deck.activity.active
    deck.set_running(True)
    deck.reset()
    assert not deck.activity.active
    deck.set_running(True)
    deck.close()
    assert not deck.activity.active


def test_dashboard_cadence_tracks_selected_cap_and_recovers_gradually():
    from drive_ui import PanelCadence
    cadence=PanelCadence()
    regular=cadence.interval
    for _ in range(5):
        cadence.sample(30,30)
    assert cadence.interval==regular
    cadence.sample(25,60)
    assert cadence.interval==regular
    cadence.sample(26,60)
    slow=cadence.interval
    assert slow>regular
    for _ in range(4):
        cadence.sample(53,60)
    assert regular<cadence.interval<slow
    for _ in range(4):
        cadence.sample(59,60)
    assert cadence.interval==regular


def test_dashboard_backoff_keeps_scene_and_status_updates(deck,monkeypatch):
    import main
    w=deck
    w.webgl=w.running=True
    w.bridge.fps(25.)
    w.bridge.fps(26.)
    frames=[]
    w.bridge.frame.connect(lambda payload:frames.append(json.loads(payload)))
    monkeypatch.setattr(w,'last_panel',main.time.monotonic()+1)
    s=dict(w.state,t=1.,speed=1.23)
    old=w.tiles[0].text()
    w.consume(s)
    assert w.tiles[0].text()==old
    assert w.history[-1][0]==1. and frames[-1]['speed']==1.23
    w.consume(dict(s,t=1.04,status='Durduruldu',safety_reason='motor'))
    assert w.scene_title.text()=='Durduruldu'
    w.limit.setCurrentIndex(w.limit.findData(30))
    assert w.panel_cadence.level==0


def test_dashboard_backs_off_when_godot_is_fast_but_qt_is_late():
    from drive_ui import PanelCadence
    cadence=PanelCadence()
    cadence.observe_poll(0.)
    cadence.observe_poll(.008)
    assert cadence.ui_level==0
    cadence.observe_poll(.078)
    assert cadence.ui_level==1
    cadence.observe_poll(.30)
    for i in range(4):
        cadence.sample(60,60)
    assert cadence.interval==cadence.intervals[2]
    for i in range(1,511):
        cadence.observe_poll(.30+i*.008)
    assert cadence.ui_level==1
    for i in range(511,1021):
        cadence.observe_poll(.30+i*.008)
    assert cadence.ui_level==0


def test_language_switch_preserves_mission_camera_and_settings(deck, tmp_path):
    from PySide6.QtCore import QSettings
    w = deck
    assert w.language_combo.currentData() == 'tr'
    w.draft('astar')
    w.start_mission()
    w.select_camera('orbit')
    w.camera_widgets['distance'].setValue(7.5)
    w.toggle_theme()
    w.record_toggle()
    before = (w.worker, w.generation, w.db.active, w.mode.currentData(), w.active_mode,
              list(w.points), dict(w.camera_options), w.pending, w.camera.currentData(), w.light)
    w.language_combo.setCurrentIndex(w.language_combo.findData('en'))
    assert w.running and w.db.active
    assert w.title.text() == 'Mission control'
    assert w.camera.currentText() == 'Orbit'
    assert w.mode.currentText() == 'A* route'
    assert 'Pause' in w.play.text() and 'Stop recording' in w.record.text()
    assert w.cards['astar'].isChecked() and w.start_button.text() == 'Start mission'
    assert w.theme_btn.text().endswith('Dark theme')
    assert QSettings(str(tmp_path/'display.ini'), QSettings.Format.IniFormat).value('language') == 'en'
    w.language_combo.setCurrentIndex(0)
    assert before == (w.worker, w.generation, w.db.active, w.mode.currentData(), w.active_mode,
                      w.points, w.camera_options, w.pending, w.camera.currentData(), w.light)
    assert w.camera.currentText() == 'Yörünge' and 'Duraklat' in w.play.text()
    w.stop_record()
    w.set_running(False)


def test_language_switch_preserves_route_edit_and_translates_telemetry(deck):
    w = deck
    w.switch(2)
    w.planner.setCurrentIndex(w.planner.findData('lawn'))
    w.pick(2, 4)
    corner = w.corner
    w.language_combo.setCurrentIndex(1)
    assert corner is not None and w.corner == corner
    assert 'First corner' in w.guidance.text() and 'Area (m)' in w.route_list.toPlainText()
    events = ['2.50 s · GPS sinyal kaybı giderildi']
    state = dict(w.state, status='Güvenli duruş', events=events)
    w.show_frame(state)
    assert w.scene_title.text() == 'Safety stop'
    assert 'Resolved · GPS signal lost' in w.log.text()
    assert state['status'] == 'Güvenli duruş' and state['events'] == events
    for i in range(12):
        w.switch(i)
        assert w.tab_titles[i].text() == w.title.text().upper()
    assert w.faults['jam'].text() == 'Conveyor jam'
    assert 'On belt' in w.values[6].text()
    assert w.lab.run.text() == 'Monte Carlo experiment'
    w.language_combo.setCurrentIndex(0)
    assert w.scene_title.text() == state['status']


def test_english_pdf_keeps_turkish_default(deck, tmp_path):
    from PySide6.QtPdf import QPdfDocument
    from reports import write_pdf
    for code, title in [('tr', 'Görev performans raporu'), ('en', 'Mission performance report')]:
        path = tmp_path / (code+'.pdf')
        write_pdf(deck.state, path, code)
        pdf = QPdfDocument(None)
        assert pdf.load(str(path)) == QPdfDocument.Error.None_
        assert title in pdf.metaData(QPdfDocument.MetaDataField.Title)
        assert pdf.pageCount() == 1
        pdf.close()


def test_language_restored_on_open(deck, tmp_path):
    import main
    deck.language_combo.setCurrentIndex(1)
    deck.close()
    reopened = main.Window(tmp_path)
    try:
        assert reopened.language_combo.currentData() == 'en'
        assert reopened.title.text() == 'Mission control'
        assert reopened.mode.currentText() == 'Manual'
        assert reopened.camera.currentText() == 'Follow'
        assert reopened.start_button.text() == 'Take manual control'
        assert reopened.t.language == 'en'
    finally:
        reopened.close()
