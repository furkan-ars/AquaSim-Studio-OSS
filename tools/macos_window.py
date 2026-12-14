"""Check the app's own composited macOS window, without repainting Qt widgets."""
import ctypes as c

from PySide6.QtCore import QPoint
from PySide6.QtGui import QImage


class Rect(c.Structure):
    _fields_ = [(name, c.c_double) for name in ('x', 'y', 'width', 'height')]


def _function(lib, name, result, *args):
    fn = getattr(lib, name)
    fn.restype = result
    fn.argtypes = args
    return fn


def scene_image(window):
    """Read only the simulator's window from WindowServer on macOS 14."""
    ptr, size = c.c_void_p, c.c_size_t
    objc = c.CDLL('/usr/lib/libobjc.A.dylib')
    sel = _function(objc, 'sel_registerName', ptr, c.c_char_p)
    send = _function(objc, 'objc_msgSend', ptr, ptr, ptr)
    # winId() on a child would itself change the native widget hierarchy.
    ns_window = send(int(window.winId()), sel(b'window'))
    number = send(ns_window, sel(b'windowNumber'))
    if not number:
        raise RuntimeError('No NSWindow for this test window')

    cg = c.CDLL('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')
    capture = _function(cg, 'CGWindowListCreateImage', ptr, Rect, c.c_uint, c.c_uint, c.c_uint)
    # kCGWindowListOptionIncludingWindow and kCGWindowImageBoundsIgnoreFraming.
    image = capture(Rect.in_dll(cg, 'CGRectNull'), 8, number, 1)
    if not image:
        raise RuntimeError('WindowServer did not return the test window')
    try:
        def prop(key):
            return _function(cg, 'CGImageGet'+key, size, ptr)(image)
        width, height = prop('Width'), prop('Height')
        if prop('BitsPerPixel') != 32 or prop('BitsPerComponent') != 8:
            raise RuntimeError('Expected 8-bit BGRA window pixels')
        provider = _function(cg, 'CGImageGetDataProvider', ptr, ptr)(image)
        data = _function(cg, 'CGDataProviderCopyData', ptr, ptr)(provider)
        if not data:
            raise RuntimeError('No pixel data for simulator window')
        try:
            cf = c.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
            raw = _function(cf, 'CFDataGetBytePtr', ptr, ptr)(data)
            stride = prop('BytesPerRow')
            pixels = (c.c_ubyte * (height*stride)).from_address(raw)
            frame = QImage(pixels, width, height, stride, QImage.Format.Format_RGB32)
            scene = window.web
            origin = scene.mapTo(window, QPoint())
            scale = width/window.width()
            x = round(scale*origin.x())
            y = height-round(scale*(window.height()-origin.y()))
            return frame.copy(x, y, round(scene.width()*scale), round(scene.height()*scale))
        finally:
            _function(cf, 'CFRelease', None, ptr)(data)
    finally:
        _function(cg, 'CGImageRelease', None, ptr)(image)
