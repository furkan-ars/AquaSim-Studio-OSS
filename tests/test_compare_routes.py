from xml.etree import ElementTree as ET
from tools.compare_routes import compare, plot


def test_paired_routes_and_svg():
    runs = list(compare(6, seconds=2))
    assert [r[0] for r in runs] == ['waypoint', 'astar']
    assert runs[0][3] == runs[1][3] and runs[0][3]
    assert all(len(r[2]) == 11 for r in runs)
    root = ET.fromstring(plot(6, runs))
    assert len(root.findall('.//{*}polyline')) == 2
