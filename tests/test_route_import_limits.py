import pytest
from coordinates import DEFAULT_ORIGIN, load_route


@pytest.mark.parametrize("encoding", ["utf-8", "utf-16"])
def test_gpx_rejects_doctype(tmp_path, encoding):
    path = tmp_path / "sample.gpx"
    path.write_text('<!DOCTYPE gpx><gpx><wpt lat="41" lon="29"/></gpx>', encoding=encoding)
    with pytest.raises(ValueError, match="DTD"):
        load_route(path, DEFAULT_ORIGIN)


def test_namespaced_gpx_and_wrong_root(tmp_path):
    path = tmp_path / "sample.GPX"
    point = '<wpt lat="41" lon="29"/>'
    path.write_text(f'<gpx xmlns="http://www.topografix.com/GPX/1/1">{point}</gpx>')
    assert load_route(path, DEFAULT_ORIGIN) == [[0., 0.]]
    path.write_text(f'<other>{point}</other>')
    with pytest.raises(ValueError, match="GPX"):
        load_route(path, DEFAULT_ORIGIN)


@pytest.mark.parametrize("suffix", [".gpx", ".geojson"])
def test_size_limit_precedes_parsing(tmp_path, suffix):
    path = tmp_path / ("sample" + suffix)
    path.write_bytes(b' ' * 2_000_001)
    with pytest.raises(ValueError, match="2 MB"):
        load_route(path, DEFAULT_ORIGIN)
