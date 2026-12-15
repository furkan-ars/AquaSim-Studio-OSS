"""Check command-line experiments, build metadata and packaged test results."""
import csv
import json
import shutil
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

import lab
from tools import check_version, latency, verify_mac


def test_fixed_trial_exports_and_calibration(tmp_path, capsys):
    csv_path = tmp_path/'trials.csv'
    lab.main(['--fixed', '--seconds', '1', '--count', '2', '--csv', str(csv_path)])
    rows = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    with csv_path.open(encoding='utf-8-sig') as data:
        assert len(rows) == len(list(csv.DictReader(data))) == 8
    report = json.loads((tmp_path/'trials.csv.json').read_text())
    assert not report['vary'] and report['summary'] == lab.summarize(rows)
    assert all(group['n'] == 2 for group in report['summary'].values())
    samples = tmp_path/'maneuvers.csv'
    lab.main(['--synthetic', str(samples)])
    lab.main(['--calibrate', str(samples)])
    fit = json.loads(capsys.readouterr().out)
    assert (fit['train'], fit['validation']) == (1500, 500)
    assert all(error['after'] < 1e-6 for error in fit['errors'].values())


@pytest.mark.parametrize('count,seconds', [(0, 10), (1001, 1), (1, 3601)])
def test_invalid_experiment_limits(count, seconds):
    with pytest.raises(ValueError):
        list(lab.trials(lab.CONFIG, count, seconds))


def test_version_check_detects_stale_packages(monkeypatch, tmp_path):
    for name in ('main.py', 'AquaSim Studio.spec', 'build.command', 'README.md', 'README.tr.md'):
        shutil.copy(check_version.ROOT/name, tmp_path)
    monkeypatch.setattr(check_version, 'ROOT', tmp_path)
    monkeypatch.delenv('GITHUB_REF_TYPE', raising=False)
    check_version.check()
    monkeypatch.setenv('GITHUB_REF_TYPE', 'tag')
    monkeypatch.setenv('GITHUB_REF_NAME', 'wrong-version')
    with pytest.raises(SystemExit, match='Expected tag'):
        check_version.check()
    (tmp_path/'build.command').write_text('release="dist/0.0.0"')
    with pytest.raises(SystemExit, match='Inconsistent'):
        check_version.check()
    (tmp_path/'build.command').write_text('')
    with pytest.raises(SystemExit, match='Expected one version'):
        check_version.check()


def test_latency_reports_percentiles_and_stops_worker(monkeypatch, capsys):
    worker = MagicMock()
    samples = iter(range(1, 101))

    def respond(op, command=None):
        if op == 'cmd':
            worker.latest = json.dumps(dict(left=command['left'], runtime={'command_ms': next(samples)}))
    worker.send.side_effect = respond
    monkeypatch.setattr(latency, 'Worker', lambda *_: worker)
    monkeypatch.setattr(latency, 'time', MagicMock(monotonic=lambda: 0))
    latency.measure()
    assert json.loads(capsys.readouterr().out) == dict(samples=100, median_ms=50.5, p95_ms=95, max_ms=100)
    worker.send.assert_called_with('quit')
    worker.join.assert_called_once()
    worker.send.side_effect = None
    latency.time.monotonic = iter([0, 2]).__next__
    with pytest.raises(TimeoutError):
        latency.measure()
    assert worker.join.call_count == 2


def test_package_check_requires_all_scenes_and_summary(tmp_path, monkeypatch):
    app = tmp_path/'release'/'Studio.app'
    binary = app/'Contents/MacOS/AquaSim Studio'
    binary.parent.mkdir(parents=True)
    binary.touch()
    monkeypatch.setattr(verify_mac, 'ROOT', tmp_path)
    monkeypatch.setattr(verify_mac, 'sys', SimpleNamespace(platform='darwin',
                        argv=['verify', str(app), '--only', 'smoke']))
    monkeypatch.setattr(sys, 'argv', verify_mac.sys.argv)
    monkeypatch.setattr(verify_mac, 'cpu_limits', lambda: ('100', '100'))
    commands = []
    def spawn(cmd, stdout, **kwargs):
        commands.append(cmd)
        for stage in ('0', 'manual', 'orbit', 'light', 'dense', '1'):
            print(stage, 'scene colors=10', file=stdout)
        print('standard median 60', file=stdout)
        child = MagicMock(returncode=0)
        child.poll.side_effect = [None, 0, 0]
        return MagicMock(__enter__=lambda _: child)
    process = MagicMock(Popen=spawn)
    monkeypatch.setattr(verify_mac, 'subprocess', process)
    assert verify_mac.main() == 0
    process.run.assert_called_once()
    assert commands == [[binary, '--smoke-test']]
    results = next(tmp_path.rglob('results.json'))
    row = json.loads(results.read_text())['smoke']
    assert row['complete'] and row['snapshots'] == 6
    assert '100,100' in (results.parent/'limits.csv').read_text()


def test_stalled_package_is_killed_and_not_counted_as_success(tmp_path, monkeypatch):
    proc = MagicMock(returncode=-9)
    proc.poll.return_value = None
    proc.wait.side_effect = subprocess.TimeoutExpired('drive', 670)
    monkeypatch.setattr(verify_mac, 'subprocess', SimpleNamespace(
        Popen=lambda *a, **kw: MagicMock(__enter__=lambda _: proc),
        TimeoutExpired=subprocess.TimeoutExpired, STDOUT=subprocess.STDOUT))
    monkeypatch.setattr(verify_mac, 'cpu_limits', lambda: ('', ''))
    monkeypatch.setattr(verify_mac, 'time', SimpleNamespace(
        monotonic=iter([0, 1, 671]).__next__, time=lambda: 0))
    result = verify_mac.measure('app', 'drive', tmp_path)
    proc.kill.assert_called_once()
    assert not result['complete'] and result['exit'] == -9
