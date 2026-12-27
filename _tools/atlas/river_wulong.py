"""Compare dam locations in published sources to the fixed D8 zones."""
import argparse
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
ZONES = ROOT / '02-自然/地形水系/宾居河_上游地名对照.json'
# County Water Bureau notice dated 2026-11-26. Datum is unspecified.
DAM = (100 + 26/60 + 25/3600, 25 + 39/60)
# 2020 county press report and 2026-11-26 Renchihu notice. See 工程来水证据.
MAOCAOPING = (100 + 19/60 + 2/3600, 25 + 46/60 + 19/3600)
RENCHIHU = ((100 + 29/60 + 44/3600, 25 + 41/60 + 18/3600),
            (100 + 30/60 + 35/3600, 25 + 41/60 + 37/3600))


def main():
    from shapely.affinity import scale
    from shapely.geometry import Point, box, shape

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, default=Path('C:/tmp/geo'))
    meta = (parser.parse_args().cache / 'vol3/meta30.json').read_bytes()
    places = json.loads(ZONES.read_text(encoding='utf8'))
    if hashlib.sha256(meta).hexdigest() != places['terrain_inputs']['vol3/meta30.json']:
        raise ValueError('Grid metadata differs from the partition source')
    m = json.loads(meta)
    p = Point(DAM)
    zones = [shape(g) for g in places['zones']]
    groups = [n for n, zone in enumerate(zones, 1) if zone.contains(p)]
    if groups != [11]:
        raise ValueError(f'Unexpected zone for the reported dam: {groups}')
    outline = json.loads((ZONES.parent / '宾居河_汇水复核.json').read_text(encoding='utf8'))
    basin = shape(outline['model']['catchment_display_outline']['geometry'])
    for name, location in [('Maocaoping', Point(MAOCAOPING)), ('Renchihu', box(*RENCHIHU[0], *RENCHIHU[1]))]:
        if not basin.contains(location) or any(z.intersects(location) for z in zones):
            raise ValueError(f'{name} no longer within the unnumbered area of the display map')
        print(f'{name}: within the overview outline and outside all 12 numbered areas')
    sx = m['sx'] * (m['nx'] - 1) / (m['lon1'] - m['lon0'])
    sy = m['sy'] * (m['ny'] - 1) / (m['lat1'] - m['lat0'])
    zone_m = scale(zones[10], xfact=sx, yfact=sy, origin=DAM)
    print(f'{DAM[0]:.7f} E, {DAM[1]:.7f} N: zone 11; '
          f'{zone_m.boundary.distance(p):.1f} m to the nearest modeled zone boundary')


if __name__ == '__main__':
    main()
