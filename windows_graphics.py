"""Choose the Windows ANGLE backend before Qt WebEngine starts."""
import ctypes
import os


def hardware_available():
    # Query D3D feature support without allocating a device or immediate context.
    level = ctypes.c_uint()
    try:
        result = ctypes.WinDLL("d3d11.dll").D3D11CreateDevice(
            None, 1, None, 0, None, 0, 7, None, ctypes.byref(level), None
        )
    except OSError:
        return False
    return result >= 0 and level.value >= 0xB000


def configure():
    flags = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
    if "--use-angle" in flags or "--use-gl" in flags or "--disable-gpu" in flags:
        return
    if os.getenv("AQUASIM_WARP") == "1" or not hardware_available():
        os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = (
            flags + " --use-gl=angle --use-angle=warp --enable-webgl --ignore-gpu-blocklist"
        ).strip()
        os.environ.setdefault("QSG_RHI_PREFER_SOFTWARE_RENDERER", "1")
