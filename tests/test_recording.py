import csv
import json

import pytest

from recording import Recorder


def test_roundtrip_reopen_and_order(tmp_path):
    db = tmp_path / "sessions.db"
    log = Recorder(db)
    log.append({"t": 2})
    first = log.start({"seed": 5})
    log.append({"t": 10, "note": "başla"})
    log.append({"t": 10, "note": "dur"})
    log.append({"t": 11.5})
    second = log.start({})
    log.append({"t": 0})
    log.stop()
    log.append({"t": 1})
    log.close()
    log = Recorder(db)
    new, old = log.sessions()
    assert new["id"] == second and new["count"] == 1
    assert old["cfg"] == {"seed": 5} and old["duration"] == 1.5
    assert log.at(first, 1) == {"t": 10, "note": "dur"}
    with pytest.raises(IndexError):
        log.at(second, 1)
    assert list(log.frames(first)) == [
        {"t": 10, "note": "başla"}, {"t": 10, "note": "dur"}, {"t": 11.5}
    ]
    log.close()


def test_export_optional_nested_columns(tmp_path):
    log = Recorder(":memory:")
    task = log.start({})
    path = tmp_path / "data.csv"
    with pytest.raises(ValueError):
        log.export(task, path)
    log.append({"t": 0, "sensor": {"ranges": [1, 2], "x": -4}})
    log.append({"t": 1, "note": "=1+1", "event": "Dönüş"})
    log.export(task, path)
    with path.open(encoding="utf-8-sig", newline="") as fp:
        a, b = csv.DictReader(fp)
    assert json.loads(a["sensor.ranges"]) == [1, 2]
    assert a["sensor.x"] == "-4" and a["event"] == ""
    assert b["event"] == "Dönüş" and b["note"] == "'=1+1"
    log.close()
