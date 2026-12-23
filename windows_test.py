"""Exercise the Windows bundle with a temporary mission and no operator data."""
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QTimer


def run(app, window_type):
    with TemporaryDirectory() as folder:
        window = window_type(folder)
        window.show()
        passed = False

        def start():
            window.cards['astar'].click()
            window.start_button.click()

        def check():
            nonlocal passed
            state = window.state
            if state['mode'] == 'astar' and state['t'] > 1 and state['distance'] > 0:
                passed = window.grab().save('mission.png')
                Path('result.txt').write_text(
                    f"A* simulation time={state['t']}, distance={state['distance']}, "
                    f"WebGL={window.webgl}", encoding='utf-8'
                )
            window.close()

        QTimer.singleShot(2000, start)
        QTimer.singleShot(12000, check)
        result = app.exec()
        return result if passed else 1
