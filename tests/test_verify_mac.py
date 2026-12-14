import csv
from types import SimpleNamespace

import pytest

from tools import verify_mac


def test_partial_log_keeps_evidence_without_passing(tmp_path):
    log = tmp_path / "drive.log"
    log.write_text(
        'Window state ApplicationActive 0.0\nmanual-start scene colors=320\n'
        'check-1 scene colors=1\n{"elapsed": 15, "fps": 60}\n{"frames":'
    )
    totals, samples = verify_mac.extract(log)
    assert not verify_mac.complete("drive", totals, samples)
    assert not totals
    with (tmp_path / "drive.csv").open() as data:
        assert list(csv.DictReader(data)) == [{"elapsed": "15", "fps": "60"}]
    assert (tmp_path / "drive-scene.csv").read_text().endswith("check-1,1\n")


def test_frame_check_needs_all_modes_and_visible_scene(tmp_path):
    log = tmp_path / "frames.log"
    log.write_text("".join(
        f'{name}-start scene colors=300\n{name}-end scene colors=310\n'
        f'{{"stage":"{name}","fps":59.5}}\n'
        for name in ("manual", "astar", "dense")
    ))
    totals, samples = verify_mac.extract(log)
    assert verify_mac.complete("frames", totals, samples)
    assert not verify_mac.complete("frames", totals[:-1], samples)
    samples[-1]["colors"] = 1
    assert not verify_mac.complete("frames", totals, samples)


@pytest.mark.parametrize("output, expected", [
    ("CPU_Scheduler_Limit = 100\n CPU_Speed_Limit = 26", ("26", "100")),
    ("No CPU power status", ("", "")),
])
def test_missing_thermal_data_is_not_full_speed(monkeypatch, output, expected):
    monkeypatch.setattr(verify_mac.subprocess, "run", lambda *a, **kw: SimpleNamespace(stdout=output))
    assert verify_mac.cpu_limits() == expected
