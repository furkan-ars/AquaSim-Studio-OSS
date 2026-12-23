"""Compare Qt WebEngine adapters in separate processes on Windows runners."""
import json
import os
import subprocess
import sys


def probe():
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication
    from PySide6.QtWebEngineWidgets import QWebEngineView

    app = QApplication([])
    view = QWebEngineView()

    def finish(result):
        print(os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "default"), result, flush=True)
        app.exit(0 if result and json.loads(result)["renderer"] else 1)

    view.loadFinished.connect(lambda ok: view.page().runJavaScript("""
        (() => {
          const canvas = document.createElement('canvas');
          let error = '';
          canvas.addEventListener('webglcontextcreationerror', e => error = e.statusMessage);
          const gl = canvas.getContext('webgl2');
          const info = gl && gl.getExtension('WEBGL_debug_renderer_info');
          return JSON.stringify({renderer: gl && gl.getParameter(
            info ? info.UNMASKED_RENDERER_WEBGL : gl.RENDERER), error});
        })()
    """, finish))
    view.show()
    view.setHtml('<html><body>WebGL</body></html>')
    QTimer.singleShot(12000, lambda: app.exit(2))
    return app.exec()


if __name__ == "__main__":
    if "--probe" in sys.argv:
        sys.exit(probe())
    for backend in ("default", "d3d11-warp", "warp", "d3d11"):
        env = os.environ.copy()
        if backend != "default":
            env["QTWEBENGINE_CHROMIUM_FLAGS"] = (
                f"--use-gl=angle --use-angle={backend} --enable-webgl --ignore-gpu-blocklist"
            )
        result = subprocess.run([sys.executable, __file__, "--probe"], env=env, timeout=30)
        print(backend, "status", result.returncode, flush=True)
