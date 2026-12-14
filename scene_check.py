"""Test-only verification of the scene after desktop composition."""
import sys


def scene_sample(image):
    # Exclude the HUD, edges and minimap, which can hide a blank viewport.
    if image.isNull():
        return ()
    w, h = image.width(), image.height()
    sample = image.copy(w//4, h//4, w//2, h//2).scaled(24, 16)
    return tuple(sample.pixel(x, y) for y in range(16) for x in range(24))


def scene_colors(image):
    return len(set(scene_sample(image)))


class MotionCheck:
    """Compare ordered pixels during a moving drive, even across layout switches."""
    def __init__(self):
        self.previous = {}
        self.longest_ms = 0

    def observe(self, image, now):
        pixels = scene_sample(image)
        size = image.width(), image.height()
        last, since = self.previous.get(size, (None, now))
        if pixels and last == pixels:
            self.longest_ms = max(self.longest_ms, round(1000 * (now - since)))
        else:
            self.previous[size] = pixels, now
        return len(set(pixels))


def scene_image(window):
    if sys.platform == 'darwin':
        from tools.macos_window import scene_image as native_scene
        return native_scene(window)
    return window.web.grab().toImage()


def check_scene(window, stage):
    if not window.webgl or not window.web.isVisible() or window.is_map():
        raise RuntimeError(f'{stage}: 3D view is not active')
    handle = window.windowHandle()
    if handle is None or not handle.isExposed() or window.isMinimized():
        raise RuntimeError(f'{stage}: simulator window is not exposed, cannot verify presentation')
    image = scene_image(window)
    colors = scene_colors(image)
    print(f'{stage} scene colors={colors}', flush=True)
    if colors < 4:
        raise RuntimeError(f'{stage}: blank 3D viewport, FPS label={window.fps.text()}')
    return image
