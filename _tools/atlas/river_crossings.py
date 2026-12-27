"""Screen local map crossings near model tributaries, without inferring connection."""
import argparse
import hashlib
import json
from math import cos, radians
from pathlib import Path

from shapely.geometry import LineString, Point

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / '02-自然/地形水系/宾居河_汇水复核.json'
RESULT = SOURCE.with_name('宾居河_村边图上核查.json')
SCALE_X = 111320 * cos(radians(25.71))
SCALE_Y = 110800
RADIUS = 160
HASHES = {
    'roads': '88d20effabf905be538bdf9f992d447505da4adc38e537d4a5bfa1b864b3db93',
    'water': '1b26158ea91ca21aa5b8b59b4f4443a97325466bf6132c3ea76b2e11718493d1',
}


def forward(point):
    lon, lat = point
    return (lon - 100.45) * SCALE_X, (lat - 25.71) * SCALE_Y


def reverse(point):
    return [round(100.45 + point.x / SCALE_X, 7), round(25.71 + point.y / SCALE_Y, 7)]


def line(points):
    return LineString([forward(p) for p in points])


def load_cache(folder, category):
    raw = (folder / f'{category}.json').read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != HASHES[category]:
        raise ValueError(f'{category}.json cache changed: {digest}')
    data = json.loads(raw)
    ways = []
    for item in data['elements']:
        tags = item.get('tags', {})
        geometry = item.get('geometry', [])
        if len(geometry) < 2:
            continue
        if category == 'water' and (item['id'] == 391247200 or not tags.get('waterway')):
            continue
        ways.append((item['id'], tags, line((p['lon'], p['lat']) for p in geometry)))
    return data['osm3s']['timestamp_osm_base'], ways


def audit(folder):
    raw = SOURCE.read_bytes()
    data = json.loads(raw)
    river = line(data['osm']['named_binjuriver']['coordinates'])
    dates, network = {}, {}
    for category in HASHES:
        dates[category], network[category] = load_cache(folder, category)
    rows = []
    for number in range(5, 12):
        branch = data['model']['tributaries'][number - 1]
        center = Point(forward(branch['confluence']['point']))
        row = {'number': number, 'point': branch['confluence']['point'],
               'distance_to_river_m': round(center.distance(river))}
        for category, ways in network.items():
            hits = []
            for way_id, tags, geometry in ways:
                distance = center.distance(geometry)
                if distance > RADIUS:
                    continue
                intersection = river.intersection(geometry)
                points = (list(intersection.geoms) if intersection.geom_type == 'MultiPoint'
                          else [intersection] if intersection.geom_type == 'Point' else [])
                crossings = [{'point': reverse(p), 'distance_m': round(p.distance(center))}
                             for p in sorted(points, key=lambda p: (p.distance(center), p.x, p.y))
                             if p.distance(center) <= RADIUS]
                hits.append((distance, {'way_id': way_id, 'distance_m': round(distance),
                             'tags': {k: tags[k] for k in
                                      ('name', 'highway', 'waterway', 'bridge', 'tunnel', 'layer')
                                      if k in tags},
                             'river_crossings_in_radius': crossings}))
            row[category] = [item for _, item in sorted(hits, key=lambda h: (h[0], h[1]['way_id']))]
        rows.append(row)
    return {'input_sha256': {'model': hashlib.sha256(raw).hexdigest(), **HASHES},
            'osm_base_utc': dates, 'radius_m': RADIUS,
            'coordinate_order': 'WGS84 longitude, latitude',
            'approximation': 'local planar distances to the model cell center',
            'attribution': 'OpenStreetMap contributors, ODbL 1.0',
            'attribution_url': 'https://www.openstreetmap.org/copyright', 'rows': rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, default=Path('C:/tmp/geo/osm'))
    parser.add_argument('--out', type=Path, default=RESULT)
    args = parser.parse_args()
    data = audit(args.cache)
    args.out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n',
                        encoding='utf-8', newline='\n')
    for row in data['rows']:
        number = row['number']
        print(f'{number}: {len(row["roads"])} roads, {len(row["water"])} other waterways, '
              f'{sum(len(r["river_crossings_in_radius"]) for r in row["roads"])} road crossings')


if __name__ == '__main__':
    main()
