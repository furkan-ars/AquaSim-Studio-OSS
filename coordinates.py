"""First-order WGS84 east/north chart for the 60 x 40 m test area."""
import json
import math
import xml.etree.ElementTree as ET
from pathlib import Path

DEFAULT_ORIGIN = (41., 29.)


def _scale(origin):
    lat, lon = origin
    if not (-89.9 < lat < 89.9 and -180 <= lon <= 180):
        raise ValueError("Geçersiz harita merkezi")
    angle = math.radians(lat)
    e2 = .00669437999014
    d = 1-e2*math.sin(angle)**2
    return (math.radians(6378137)*math.cos(angle)/math.sqrt(d),
            math.radians(6378137)*(1-e2)/d**1.5)


def enu(lat, lon, origin):
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("Geçersiz GPS ölçümü")
    east, north = _scale(origin)
    return [((lon-origin[1]+180)%360-180)*east, (lat-origin[0])*north]


def wgs84(x, y, origin):
    east, north = _scale(origin)
    return origin[0]+y/north, (origin[1]+x/east+180)%360-180


class _RouteTree(ET.TreeBuilder):
    """GPX data has no need for document types or custom entities."""

    def doctype(self, name, pubid, system):
        raise ValueError("GPX dosyasında DTD kullanılamaz")


def load_route(path, origin):
    path = Path(path)
    with path.open('rb') as stream:
        data = stream.read(2_000_001)
    if len(data) > 2_000_000:
        raise ValueError("Rota dosyası 2 MB sınırını aşıyor")
    if path.suffix.lower() == '.gpx':
        parser = ET.XMLParser(target=_RouteTree())
        parser.feed(data)
        root = parser.close()
        if root.tag.split('}')[-1] != 'gpx':
            raise ValueError("GPX belgesi bekleniyor")
        nodes = (root.findall('.//{*}rtept') or root.findall('.//{*}trkpt')
                 or root.findall('.//{*}wpt'))
        coords = [(float(p.attrib['lon']), float(p.attrib['lat'])) for p in nodes]
    else:
        obj = json.loads(data.decode('utf-8-sig'))
        if obj.get('type') == 'FeatureCollection':
            obj, = obj['features']
        geom = obj.get('geometry', obj)
        if geom['type'] != 'LineString':
            raise ValueError("Tek bir GeoJSON LineString bekleniyor")
        coords = geom['coordinates']
    points = [enu(float(lat), float(lon), origin) for lon, lat, *_ in coords]
    if not 1 <= len(points) <= 500 or any(abs(x)>28.75 or abs(y)>18.75 for x,y in points):
        raise ValueError("Rota gövde için güvenli alanın dışında veya nokta sayısı geçersiz")
    return points
