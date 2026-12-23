"""Validate actual rendering and readback, independently of the main simulation."""
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from windows_graphics import WARP_FLAGS, default_works

if __name__ == "__main__":
    print("Default WebGL 2 readback:", default_works(), flush=True)
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = WARP_FLAGS
    if not default_works():
        sys.exit("Direct3D WARP WebGL 2 readback failed")
    print("Direct3D WARP WebGL 2 readback passed")
