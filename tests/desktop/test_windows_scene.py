"""Check Windows EXE acceptance criteria with a virtual clock and Qt images."""
from unittest.mock import MagicMock

import pytest
from PySide6.QtGui import QImage

import scene_check
import windows_test


@pytest.mark.parametrize("case", ["motion", "map", "blank", "frozen", "stationary", "lost"])
def test_windows_scene(monkeypatch, tmp_path, case):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(scene_check, "scene_image", lambda w: w.web.grab().toImage())
    timer = MagicMock()
    timer.singleShot.side_effect = lambda delay, callback: callback()
    monkeypatch.setattr(windows_test, "QTimer", timer)
    app, window = MagicMock(), MagicMock()
    window.webgl = case != "map"
    window.web_failed = case == "lost"
    window.is_map.return_value = case == "map"
    window.isMinimized.return_value = False
    clock = [0]
    monkeypatch.setattr(windows_test, "monotonic", lambda: clock[0])

    def drive():
        tick = timer.return_value.timeout.connect.call_args.args[0]
        for t in (1, 2, 4, 60):
            clock[0] = t
            window.state = dict(t=t, mode="astar", distance=1 if case == "stationary" else t)
            image = QImage(96, 64, QImage.Format.Format_RGB32)
            image.fill(0)
            if case != "blank":
                offset = 0 if case == "frozen" else t
                for x in range(image.width()):
                    for y in range(image.height()):
                        image.setPixel(x, y, 0xff000000 | (x + offset) << 8 | y)
            window.web.grab.return_value.toImage.return_value = image
            window.grab.return_value = image
            tick()
            if window.close.called:
                break
        return 0

    app.exec.side_effect = drive
    result = windows_test.run(app, lambda folder: window)
    window.close.assert_called_once()
    assert result == (0 if case == "motion" else 1)
    assert (tmp_path / "scene-end.png").exists() == (case == "motion")
