"""Check the atlas weather widget in Edge.

Install Playwright with `py -3 -m pip install "playwright>=1.45"`.
Run `py -3 _tools/atlas/check_weather.py` against both pages, or pass
page filenames as arguments. Use --live-base to check a published atlas.
Use --local-with-live-feed to check local pages with a real published feed.
The runner uses installed Microsoft Edge.
"""

import argparse
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[2]
ATLAS = ROOT / "人类阅读" / "图集"
from playwright.sync_api import sync_playwright, expect

ORIGIN = "http://atlas.test"
BEIJING = timezone(timedelta(hours=8))
NOW = datetime(2026, 12, 27, 0, 10, tzinfo=BEIJING)
PAGES = ("index.html", "02-天气与气候.html")


def stamp(when, sep="T"):
    return when.strftime(f"%Y-%m-%d{sep}%H:%M")


def forecast(start=0):
    return [
        dict(d=(NOW + timedelta(days=i)).date().isoformat(), tmin=7,
             tmax=20, p=2.1, pp=40)
        for i in range(start, 3)
    ]


def sample():
    return {
        "updated": stamp(NOW - timedelta(minutes=4), " "),
        "current": {
            "time": stamp(NOW - timedelta(minutes=10)),
            "temperature_2m": 19.7,
            "apparent_temperature": 18.6,
            "weather_code": 2,
            "relative_humidity_2m": 63,
            "cloud_cover": 55,
            "wind_direction_10m": 360,
            "wind_speed_10m": 6.2,
            "wind_gusts_10m": 14,
        },
        "daily": forecast(),
    }


def mutated(path, value):
    data = deepcopy(sample())
    field = data
    for key in path[:-1]:
        field = field[key]
    field[path[-1]] = value
    return data


CASES = [
    ("fresh", sample(), True),
    ("fresh across Beijing midnight", mutated(("daily",), forecast(-1)), True),
    ("two forecast days after midnight", {**sample(), "updated": stamp(NOW - timedelta(minutes=15)),
                                         "daily": forecast(-1)[:3]}, True),
    ("two forecast days without yesterday", mutated(("daily",), forecast()[:2]), False),
    ("missing third day after an update today", {**sample(), "updated": stamp(NOW),
                                                "daily": forecast(-1)[:3]}, False),
    ("exactly three hours old", mutated(("updated",), stamp(NOW - timedelta(hours=3))), True),
    ("exactly 15 minutes ahead", mutated(("updated",), stamp(NOW + timedelta(minutes=15))), True),
    ("old update", mutated(("updated",), stamp(NOW - timedelta(minutes=181))), False),
    ("old model time", mutated(("current","time"), stamp(NOW - timedelta(minutes=181))), False),
    ("future update", mutated(("updated",), stamp(NOW + timedelta(minutes=16))), False),
    ("future model time", mutated(("current","time"), stamp(NOW + timedelta(minutes=16))), False),
    ("impossible date", mutated(("updated",), "2026-11-31 00:06"), False),
    ("impossible time", mutated(("current","time"), "2026-12-26T24:00"), False),
    ("missing fields", {"updated": stamp(NOW)}, False),
    ("temperature string", mutated(("current","temperature_2m"), "19.7"), False),
    ("unknown weather code", mutated(("current","weather_code"), 4), False),
    ("absent forecast", mutated(("daily",), []), False),
    ("forward forecast gap", mutated(("daily",1,"d"), "2026-12-31"), False),
    ("swapped min and max", mutated(("daily",0,"tmax"), 6), False),
    ("invalid JSON", "not-json", False),
    ("HTTP 503", None, False),
    ("network failure", "abort", False),
    ("six second timeout", "delay", False),
]


def run_http(browser, filename, name, data, valid):
    context = browser.new_context(timezone_id="America/Los_Angeles", viewport={"width": 390, "height": 780})
    page = context.new_page()
    page.clock.install(time=NOW - timedelta(minutes=1))
    page.clock.pause_at(NOW)
    errors, feeds, pending = [], [], []
    page.on("pageerror", lambda error: errors.append(str(error)))

    def handle(route):
        path = unquote(urlsplit(route.request.url).path)
        if path.endswith("/_wx/now.json"):
            feeds.append(route.request.url)
            if data == "abort":
                route.abort("internetdisconnected")
            elif data == "delay":
                pending.append(route)
                return
            elif data is None:
                route.fulfill(status=503)
            elif isinstance(data, str):
                route.fulfill(content_type="application/json", body=data)
            else:
                route.fulfill(content_type="application/json", body=json.dumps(data))
            return
        if route.request.url.startswith(ORIGIN + "/"):
            local = (ATLAS / path.lstrip("/")).resolve()
            if ATLAS in local.parents and local.is_file():
                route.fulfill(path=local)
                return
        route.abort()

    page.route("**/*", handle)
    page.goto(f"{ORIGIN}/{filename}", wait_until="domcontentloaded")
    if data == "delay":
        page.clock.run_for(6100)
    up, body, f = (page.locator("#" + ident) for ident in ("wx-up", "wx-body", "wx-f"))
    if valid:
        required_dates = [r["d"] for r in forecast()]
        dates = [r["d"] for r in data["daily"] if r["d"] in required_dates]
        expect(up).to_have_text(f"{data['updated'][5:16].replace('T', ' ')} 更新（北京时间）")
        expect(body).to_contain_text("19.7 ℃")
        expect(body).to_contain_text("北风 6.2 km/h")
        expect(f).to_be_visible()
        expect(f.locator("br")).to_have_count(len(dates))
        for date in dates:
            expect(f).to_contain_text(date[5:])
        expect(f).to_contain_text("Open-Meteo · 当前模型时刻 12-27 00:00（北京时间）")
        expect(f).not_to_contain_text("12-26　")
    else:
        expect(up).to_have_text("暂不可用")
        expect(body).to_contain_text("气象预报与预警")
        expect(f).to_be_hidden()
        expect(f).to_be_empty()
    assert feeds == [f"{ORIGIN}/_wx/now.json"], (name, feeds)
    assert not errors, (name, errors)
    for route in pending:
        route.abort()
    context.close()
    print(f"PASS {filename} | {name}")


def run_file(browser, filename, javascript):
    context = browser.new_context(java_script_enabled=javascript)
    page = context.new_page()
    errors, requests = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda request: requests.append(request.url))
    page.goto((ATLAS / filename).as_uri())
    expect(page.locator("#wx-up")).to_contain_text("离线")
    expect(page.locator("#wx-body")).to_contain_text("气象预报与预警")
    forecast_el = page.locator("#wx-f")
    expect(forecast_el).to_be_hidden()
    expect(forecast_el).to_be_empty()
    assert not any("_wx/now.json" in url for url in requests), requests
    assert not errors, errors
    context.close()
    print(f"PASS {filename} | file: JavaScript {'on' if javascript else 'off'}")


def run_live(browser, filename, base, local=False):
    context = browser.new_context(timezone_id="America/Los_Angeles", viewport={"width": 390, "height": 780})
    published_feed = base.rstrip("/") + "/_wx/now.json"
    if local:
        page = context.new_page()

        def handle(route):
            url = route.request.url
            location = unquote(urlsplit(url).path)
            if url == ORIGIN + "/_wx/now.json":
                route.fulfill(response=context.request.get(published_feed, timeout=5500))
                return
            candidate = (ATLAS / location.lstrip("/")).resolve()
            if url.startswith(ORIGIN + "/") and ATLAS in candidate.parents and candidate.is_file():
                route.fulfill(path=candidate)
            else:
                route.abort()

        page.route("**/*", handle)
        page_url = ORIGIN + "/" + filename
    else:
        page = context.new_page()
        page_url = base.rstrip("/") + "/" + filename
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    with page.expect_response(lambda response: response.url.endswith("/_wx/now.json"), timeout=10000) as record:
        loaded = page.goto(page_url, wait_until="domcontentloaded")
    assert loaded and loaded.ok, (page_url, loaded)
    feed = record.value
    assert feed.ok, (feed.url, feed.status)
    data = feed.json()
    updated = datetime.fromisoformat(data["updated"]).replace(tzinfo=BEIJING)
    assert -timedelta(minutes=15) <= datetime.now(BEIJING) - updated <= timedelta(hours=3), updated
    expect(page.locator("#wx-up")).to_have_text(f"{data['updated'][5:16].replace('T', ' ')} 更新（北京时间）")
    temp = Decimal(float(data['current']['temperature_2m'])).quantize(Decimal(".1"), rounding=ROUND_HALF_UP)
    expect(page.locator("#wx-body")).to_contain_text(f"{temp} ℃")
    expect(page.locator("#wx-f")).to_be_visible()
    expect(page.locator("#wx-f")).to_contain_text("模型预报")
    current = data["current"]["time"][5:16].replace("T", " ")
    expect(page.locator("#wx-f")).to_contain_text(f"Open-Meteo · 当前模型时刻 {current}（北京时间）")
    assert not errors, errors
    context.close()
    print(f"PASS {filename} | {'local with real feed' if local else 'published'} | {data['updated']} Beijing | {data.get('source')}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    live = parser.add_mutually_exclusive_group()
    live.add_argument("--live-base")
    live.add_argument("--local-with-live-feed")
    parser.add_argument("pages", nargs="*", default=PAGES)
    args = parser.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge")
        for filename in args.pages:
            if args.live_base or args.local_with_live_feed:
                run_live(browser, filename, args.live_base or args.local_with_live_feed,
                         local=bool(args.local_with_live_feed))
                continue
            for name, data, valid in CASES:
                run_http(browser, filename, name, data, valid)
            for javascript in True, False:
                run_file(browser, filename, javascript)
        browser.close()


if __name__ == "__main__":
    main()
