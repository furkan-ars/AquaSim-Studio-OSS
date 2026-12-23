"""Test adapter selection without starting a Windows process on other platforms."""
import subprocess
import sys
from unittest.mock import Mock

import pytest

import windows_graphics as graphics


@pytest.mark.parametrize("status,warp", [(0, False), (1, True), (2, True)])
def test_webgl_readback(monkeypatch, status, warp):
    launch = Mock(return_value=subprocess.CompletedProcess([], status))
    monkeypatch.setattr(subprocess, "run", launch)
    monkeypatch.setattr(sys, "argv", ["main.py"])
    monkeypatch.setenv("QTWEBENGINE_CHROMIUM_FLAGS", "--lang=en")
    graphics.configure()
    command = launch.call_args.args[0]
    assert command[0] == sys.executable and command[-1] == "--probe-webgl"
    flags = graphics.os.environ["QTWEBENGINE_CHROMIUM_FLAGS"]
    assert flags.startswith("--lang=en")
    assert ("--use-angle=d3d11-warp" in flags) == warp


def test_packaged_probe_timeout(monkeypatch):
    launch = Mock(side_effect=subprocess.TimeoutExpired("probe", 15))
    monkeypatch.setattr(subprocess, "run", launch)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert not graphics.default_works()
    assert launch.call_args.args[0] == [sys.executable, "--probe-webgl"]


def test_explicit_adapter_has_priority(monkeypatch):
    launch = Mock()
    monkeypatch.setattr(subprocess, "run", launch)
    monkeypatch.setattr(sys, "argv", ["app.exe", "--warp"])
    monkeypatch.delenv("QTWEBENGINE_CHROMIUM_FLAGS", raising=False)
    graphics.configure()
    assert graphics.os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] == graphics.WARP_FLAGS
    monkeypatch.setenv("QTWEBENGINE_CHROMIUM_FLAGS", "--use-angle=d3d11")
    graphics.configure()
    assert graphics.os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] == "--use-angle=d3d11"
    launch.assert_not_called()
