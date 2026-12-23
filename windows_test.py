"""Require real scene motion and A* progress in the packaged Windows application."""
import os
import traceback
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

from PySide6.QtCore import QTimer
from scene_check import check_scene, scene_sample


def run(app, window_type):
    with TemporaryDirectory() as folder:
        window = window_type(folder)
        report = Path("result.txt")
        report.write_text(os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "default") + "\n",
                          encoding="utf-8")
        window.webpage.javaScriptConsoleMessage = lambda level, msg, line, source: log(
            f"{level} {source}:{line} {msg[:300]}"
        )

        def log(message):
            with report.open("a", encoding="utf-8") as file:
                print(message, file=file)

        window.webpage.loadFinished.connect(lambda ok: log(f"Scene loaded={ok}"))
        window.web.renderProcessTerminated.connect(lambda *args: log(str(args)))
        window.show()
        passed = False
        first = None
        started = monotonic()
        timer = QTimer(window)

        def begin():
            window.cards["astar"].click()
            window.start_button.click()
            timer.start(900)

        def check():
            nonlocal first, passed
            try:
                state = window.state
                if monotonic() - started > 55 or window.web_failed:
                    raise RuntimeError(f"WebGL={window.webgl}, failed={window.web_failed}, "
                                       f"map={window.is_map()}, t={state['t']}")
                if not window.webgl or state["mode"] != "astar" or state["distance"] <= 0:
                    return
                if first and state["t"] < first[0] + 2:
                    return
                try:
                    image = check_scene(window, "Windows")
                except RuntimeError as error:
                    log(str(error))
                    return
                pixels = scene_sample(image)
                if not first:
                    first = state["t"], pixels, state["distance"]
                    if not image.save("scene-start.png"):
                        raise OSError("Cannot save first frame")
                    return
                changed = sum(a != b for a, b in zip(first[1], pixels))
                if changed < 20 or state["distance"] <= first[2]:
                    return
                if not image.save("scene-end.png") or not window.grab().save("mission.png"):
                    raise OSError("Cannot save final frames")
                log(f"WebGL=True A* time={state['t']} distance={state['distance']} "
                    f"changed={changed}/{len(pixels)} colors={len(set(pixels))}")
                passed = True
            except Exception:
                log(traceback.format_exc())
            timer.stop()
            window.close()

        timer.timeout.connect(check)
        QTimer.singleShot(2000, begin)
        result = app.exec()
        return result if passed else 1
