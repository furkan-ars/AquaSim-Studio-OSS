import csv
from io import StringIO
import pytest
from tools import route_sweep


def test_incomplete_runs_are_kept():
    stream = StringIO()
    route_sweep.write_csv(stream, [1, 2], seconds=1)
    records = list(csv.DictReader(StringIO(stream.getvalue())))
    assert [(r['seed'], r['mode']) for r in records] == [
        (seed, mode) for seed in ('1', '2') for mode in ('waypoint', 'astar')]
    assert all(r['completed'] == '0' and float(r['seconds']) == 1 for r in records)


def test_refuses_unpaired_maps(monkeypatch):
    monkeypatch.setattr(route_sweep, 'compare', lambda *_: [
        ('waypoint', {}, [], [1]), ('astar', {}, [], [2])])
    with pytest.raises(ValueError, match='Different maps'):
        list(route_sweep.rows([1]))
