"""Compare synthetic runs with real PNG, CSV and HTML output. No GPU required."""
import csv
import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from PySide6.QtGui import QImage

from renderer_lab import analyze, run


def write_run(root, mode, round_id=1):
    directory = root / f"{round_id}-{mode}"
    directory.mkdir()
    for name, color in (("scene", "#125390"), ("end", "#1570b0")):
        image = QImage(1280, 720, QImage.Format.Format_RGB32)
        image.fill(color)
        assert image.save(str(directory / (name + ".png")))
    data = dict(info=dict(method=mode, size=[1280, 720], exposure=[[10, False], [80, True]]),
                frames=[[0, 0, -2], [16, 1, 12], [32, 1, 12], [160, 2, 154]])
    (directory / "result.json").write_text(json.dumps(data))
    physics = dict(seconds=0.2, steps_ms=[1, 2, 1, 2], hash="same")
    (directory / "physics.json").write_text(json.dumps(physics))
    (directory / "resources.jsonl").write_text(
        '{"seconds":0,"cpu":30,"rss_mib":50,"speed_limit":91}\n'
        '{"seconds":1,"cpu":70,"rss_mib":55,"speed_limit":84}\n')
    return directory


def test_export_comparable_runs(tmp_path, monkeypatch):
    out = tmp_path / 'export'
    for index in (1, 2):
        for mode in analyze.NAMES:
            write_run(tmp_path, mode, index)
    monkeypatch.setitem(analyze.NAMES, 'mobile', 'Mobile <preview>')
    analyze.analyze(tmp_path, out)
    with (out / 'average.csv').open() as f:
        summaries = list(csv.DictReader(f))
    assert len(summaries) == 5
    assert all(row['n'] == '8' and row['above100'] == '2' for row in summaries)
    assert all(row['runs'] == '2' and row['speed_min'] == '84' for row in summaries)
    html = (out / 'index.html').read_text()
    assert 'Mobile <preview>' not in html and '__REPORT_DATA__' not in html
    data = json.loads(html.split('const {rows,names,runs}=')[1].split(';\n')[0])
    assert data['names']['mobile'] == 'Mobile <preview>'
    assert len(data['runs']) == 10
    row = data['runs'][0]
    assert row['samples_pct'] == 75 and row['latency_ms'] == 4
    assert row['cpu_pct'] == 30 and row['covered_s'] == .07
    assert row['worst_ms'] == 128 and row['fps'] == 20
    assert {p.stem for p in out.glob('*.png')} == set(analyze.NAMES)

    (tmp_path/'1-qt'/'physics.json').write_text(
        json.dumps(dict(seconds=.2, steps_ms=[1], hash='other')))
    with pytest.raises(ValueError, match='Different physics'):
        analyze.analyze(tmp_path, out)


def test_invalid_runs_never_generate_report(tmp_path):
    folder = write_run(tmp_path, 'three')
    out = tmp_path/'report'
    with pytest.raises(ValueError, match='modes missing'):
        analyze.analyze(tmp_path, out)
    mobile = write_run(tmp_path, 'mobile')
    path = mobile/'result.json'
    data = json.loads(path.read_text())
    ref = analyze.rgb(folder/'scene.png')
    for changes, reason in [({'size': [10, 10]}, 'resolution'), ({'method': 'qt'}, 'fallback')]:
        path.write_text(json.dumps(data | {'info': data['info'] | changes}))
        with pytest.raises(ValueError, match=reason):
            analyze.stats(mobile, ref)
    path.write_text(json.dumps(data | {'frames': list(reversed(data['frames']))}))
    with pytest.raises(ValueError, match='timestamp'):
        analyze.stats(mobile, ref)
    with pytest.raises(ValueError, match='Incomplete'):
        analyze.analyze(tmp_path, out)
    assert not out.exists()


def test_sample_includes_child_processes_once(tmp_path, monkeypatch):
    tool = tmp_path/'temperature'
    tool.touch()
    monkeypatch.setattr(run, 'TEMP', tool)
    outputs = {
        'ps': '2 1 7 1024\n3 2 4 512\n4 3 8 512\n5 1 100 50',
        'ioreg': '+-o AMD\n"PerformanceStatistics" = {"Device Utilization %"=31}',
        'pmset': 'CPU_Speed_Limit = 90', str(tool): 'CPU: 66.5 GPU: 0'
    }
    monkeypatch.setattr(run, 'output', lambda cmd, *args: outputs[cmd])
    assert run.sample(2) == dict(cpu=19, rss_mib=2, amd_pct=31, speed_limit=90, cpu_c=66.5)
    event = MagicMock()
    event.is_set.side_effect = [False, True]
    run.telemetry(2, event, tmp_path, run.time.perf_counter())
    assert json.loads((tmp_path/'resources.jsonl').read_text())['cpu'] == 19


def test_renderers_receive_identical_physics(tmp_path, monkeypatch):
    # Emulate the renderer's ready file and datagrams. Use the real SIL and clock.
    socket = MagicMock()
    sent = socket.return_value.__enter__.return_value.sendto
    monkeypatch.setattr(run, 'socket', SimpleNamespace(socket=socket, AF_INET=2, SOCK_DGRAM=2))
    monkeypatch.setattr(run, 'telemetry', lambda *args: None)
    monkeypatch.setattr(run, 'time', SimpleNamespace(**vars(run.time)))
    monkeypatch.setattr(run.time, 'sleep', lambda delay: None)
    hashes = []
    for mode in ('qt', 'mobile'):
        dst = tmp_path/mode
        proc = MagicMock()
        proc.poll.side_effect = [None] * 3 + [0]
        proc.wait.return_value = 0

        def launch(command, **options):
            assert mode in command
            (dst/'ready').write_text('2048')
            (dst/'scene.png').touch()
            (dst/'result.json').write_text('{"info":{}, "frames":[]}')
            return proc

        monkeypatch.setattr(run.subprocess, 'Popen', launch)
        run.run(mode, dst, .1)
        sent_frames = [json.loads(call.args[0]) for call in sent.call_args_list]
        assert [f[0] for f in sent_frames if f[0] >= 0] == list(range(5))
        assert len(sent_frames[-1][5]) == 43
        assert all(call.args[1] == ('127.0.0.1', 2048) for call in sent.call_args_list)
        sent.reset_mock()
        physics = json.loads((dst/'physics.json').read_text())
        assert len(physics['steps_ms']) == 5
        hashes.append(physics['hash'])
    assert hashes[0] == hashes[1]


def test_renderer_timeout_terminates_child(tmp_path, monkeypatch):
    proc = MagicMock()
    proc.poll.return_value = None
    monkeypatch.setattr(run.subprocess, 'Popen', lambda *args, **kw: proc)
    monotonic = iter([0, 101])
    monkeypatch.setattr(run, 'time', SimpleNamespace(monotonic=lambda: next(monotonic)))
    with pytest.raises(RuntimeError, match="did not start"):
        run.run('three', tmp_path/'failed', 1)
    proc.terminate.assert_called_once()


def test_generated_shader_and_mesh_bundle(tmp_path, monkeypatch):
    import base64
    import runpy
    import sys
    from pathlib import Path

    # Resolve the original module for coverage and redirect its generated output.
    data = tmp_path/'data'
    original = Path.__truediv__
    def redirect(path, name):
        if path == run.ROOT and name == 'build/renderer-lab/data':
            return data
        return original(path, name)
    monkeypatch.setattr(sys, 'path', sys.path.copy())
    with monkeypatch.context() as patch:
        patch.setattr(Path, '__truediv__', redirect)
        runpy.run_module('renderer_lab.prepare')
    payload = json.loads((data/'scene-data.js').read_text().removeprefix('const bundle=').rstrip(';'))
    assert set(payload['shaders']) == {'sky', 'solid', 'water'}
    assert base64.b64decode(payload['noise']) == (data/'noise.rgba').read_bytes()
    for key, mesh in payload['meshes'].items():
        assert base64.b64decode(mesh[-1]) == (data/(key+'.bin')).read_bytes()
    assert 'vessel' in payload['meshes']
    assert 'p.y=amplitude*' in (data/'water.gdshader').read_text()
    assert '255.0-uv.y' in (data/'water.frag').read_text()
