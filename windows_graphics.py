"""Test the actual WebEngine renderer before selecting a Windows adapter."""
import os
import subprocess
import sys
from pathlib import Path

WARP_FLAGS = '--use-gl=angle --use-angle=d3d11-warp --enable-webgl --ignore-gpu-blocklist'


def probe():
    """Run in a child because Chromium locks its backend at initialization."""
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication
    from PySide6.QtWebEngineWidgets import QWebEngineView

    app = QApplication([])
    view = QWebEngineView()

    def loaded(ok):
        if not ok:
            app.exit(1)
            return
        view.page().runJavaScript("""
            (() => {
                const gl = document.createElement('canvas').getContext('webgl2');
                if (!gl || gl.isContextLost()) return false;
                gl.clearColor(1, 0, 0, 1);
                gl.clear(gl.COLOR_BUFFER_BIT);
                const pixel = new Uint8Array(4);
                gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, pixel);
                return pixel[0] === 255 && pixel[1] === 0 && pixel[3] === 255;
            })()
        """, lambda ok: app.exit(0 if ok is True else 1))

    view.loadFinished.connect(loaded)
    view.resize(64, 64)
    view.setWindowOpacity(0)
    view.show()
    view.setHtml("<html><body></body></html>")
    QTimer.singleShot(8000, lambda: app.exit(2))
    return app.exec()


def default_works():
    command = [sys.executable]
    if not getattr(sys, "frozen", False):
        command.append(str(Path(__file__).with_name("main.py")))
    try:
        result = subprocess.run(command + ["--probe-webgl"], timeout=15)
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def configure():
    flags = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
    if "--use-angle" in flags or "--use-gl" in flags or "--disable-gpu" in flags:
        return
    if "--warp" in sys.argv or not default_works():
        os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = (flags + " " + WARP_FLAGS).strip()
