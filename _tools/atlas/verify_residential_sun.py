#!/usr/bin/env python3
"""Recompute the residential atlas's idealized sunlight examples, without caches."""

from calendar import monthrange
from datetime import date, timedelta
from html.parser import HTMLParser
from math import asin, atan2, cos, degrees, pi, radians, sin
from pathlib import Path


LATITUDE = 25.6908
LONGITUDE = 100.5208
YEAR = 2026
STEP_MINUTES = 10
SILL, HEAD, ROOM_DEPTH, EAVE = 0.90, 2.40, 4.00, 0.60
SPAN = HEAD - SILL
PAGE = Path(__file__).resolve().parents[2] / "人类阅读/图集/10-光热与住宅手册.html"


def sun_vector(declination, hour_angle):
    """Unit vector in east, north, up coordinates from radian solar angles."""
    lat = radians(LATITUDE)
    return (
        -cos(declination) * sin(hour_angle),
        cos(lat) * sin(declination) - sin(lat) * cos(declination) * cos(hour_angle),
        sin(lat) * sin(declination) + cos(lat) * cos(declination) * cos(hour_angle),
    )


def normal_component(sun, wall_az):
    east, north, _ = sun
    return east * sin(radians(wall_az)) + north * cos(radians(wall_az))


def shade_ratio(sun, wall_az):
    """Depth divided by shaded vertical span for a laterally unbounded eave."""
    normal = normal_component(sun, wall_az)
    return normal / sun[2] if normal > 1e-12 and sun[2] > 0 else None


def solar_reference_rows():
    examples = (
        ("南墙 · 夏至 12:00", 180, 23.44, 12),
        ("南墙 · 春秋分 12:00", 180, 0.0, 12),
        ("南墙 · 冬至 12:00", 180, -23.44, 12),
        ("东墙 · 夏至 07:00", 90, 23.44, 7),
        ("东墙 · 夏至 09:00", 90, 23.44, 9),
        ("西墙 · 夏至 15:00", 270, 23.44, 15),
        ("西墙 · 夏至 17:00", 270, 23.44, 17),
        ("北墙 · 夏至 09:00", 0, 23.44, 9),
        ("北墙 · 夏至 15:00", 0, 23.44, 15),
    )
    for label, wall, declination, hour in examples:
        sun = sun_vector(radians(declination), radians(15 * (hour - 12)))
        alt = degrees(asin(sun[2]))
        az = degrees(atan2(sun[0], sun[1])) % 360
        ratio = shade_ratio(sun, wall)
        yield [label, f"{alt:.1f}", f"{az:.1f}", f"{ratio:.3f}" if ratio is not None else "背阳或在地平线下"]


def clock_sun_vector(doy, hour):
    """NOAA fractional-year approximation at UTC+8 clock time, non-leap year."""
    angle = 2 * pi / 365 * (doy - 1 + (hour - 12) / 24)
    declination = (
        0.006918 - 0.399912 * cos(angle) + 0.070257 * sin(angle)
        - 0.006758 * cos(2 * angle) + 0.000907 * sin(2 * angle)
        - 0.002697 * cos(3 * angle) + 0.00148 * sin(3 * angle)
    )
    eot = 229.18 * (
        0.000075 + 0.001868 * cos(angle) - 0.032077 * sin(angle)
        - 0.014615 * cos(2 * angle) - 0.040849 * sin(2 * angle)
    )
    solar_time = hour + (4 * (LONGITUDE - 120) + eot) / 60
    return sun_vector(declination, radians(15 * (solar_time - 12)))


def floor_light(profile_slope, depth):
    """Can an unshaded part of the opening send a ray to the floor?"""
    high = min(HEAD - depth * profile_slope, ROOM_DEPTH * profile_slope)
    return high > SILL


def window_rows():
    totals = [0, 0]
    for month in range(1, 13):
        counts = [0, 0]
        start = date(YEAR, month, 1)
        for day in range(monthrange(YEAR, month)[1]):
            doy = (start + timedelta(days=day)).timetuple().tm_yday
            for minute in range(0, 1440, STEP_MINUTES):
                sun = clock_sun_vector(doy, (minute + STEP_MINUTES / 2) / 60)
                ratio = shade_ratio(sun, 180)
                if ratio is not None:
                    counts[0] += floor_light(1 / ratio, 0.0)
                    counts[1] += floor_light(1 / ratio, EAVE)
        totals[0] += counts[0]
        totals[1] += counts[1]
        yield [str(month), *(f"{n * STEP_MINUTES / 60:.1f}" for n in counts)]
    yield ["全年", *(f"{n * STEP_MINUTES / 60:.1f}" for n in totals)]


class ExampleTables(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tables = {}
        self.table = self.row = self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            key = dict(attrs).get("data-solar-example")
            self.table = None
            if key is not None:
                if key in self.tables:
                    raise ValueError(f"Duplicate solar example table {key}")
                self.table = self.tables[key] = []
        elif tag == "tr" and self.table is not None:
            self.row = []
        elif tag == "td" and self.row is not None:
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag == "td" and self.cell is not None:
            self.row.append("".join(self.cell).strip())
            self.cell = None
        elif tag == "tr" and self.row is not None:
            if self.row:
                self.table.append(self.row)
            self.row = None
        elif tag == "table":
            self.table = None


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--print-rows", action="store_true")
    args = parser.parse_args()
    examples = {"angles": list(solar_reference_rows()), "window": list(window_rows())}
    if args.print_rows:
        for name, rows in examples.items():
            print(name)
            for row in rows:
                print(" | ".join(row))
        summer_noon = shade_ratio(sun_vector(radians(23.44), 0), 180)
        winter_noon = shade_ratio(sun_vector(radians(-23.44), 0), 180)
        print(f"Summer depth for 1.5 m window: {SPAN * summer_noon:.4f} m")
        print(f"Winter shaded fraction for same depth: {summer_noon / winter_noon:.3%}")
        return

    # Independent geometric checks for normal light, side light and range limits.
    assert abs(shade_ratio((0.0, -0.6, 0.8), 180) - 0.75) < 1e-12
    assert abs(shade_ratio((0.48, -0.36, 0.8), 180) - 0.45) < 1e-12
    assert shade_ratio((0.0, 0.6, 0.8), 180) is None
    assert floor_light(0.3, EAVE) and not floor_light(0.2, EAVE)
    assert not floor_light(3.0, EAVE) and floor_light(3.0, 0.0)

    page = ExampleTables()
    page.feed(PAGE.read_text(encoding="utf-8"))
    for name, rows in examples.items():
        if page.tables.get(name) != rows:
            raise SystemExit(f"{name} table differs from the computed rows: {rows}")
    print("Residential solar geometry matches HTML (9 angle rows, 12 months and annual total).")


if __name__ == "__main__":
    main()
