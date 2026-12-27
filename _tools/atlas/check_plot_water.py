"""Open the field-water guide in Edge and test its offline calculations."""

import argparse
from pathlib import Path
from urllib.parse import quote

from playwright.sync_api import expect, sync_playwright


ATLAS = Path(__file__).resolve().parents[2] / "人类阅读/图集"
FILENAME = "沙中田间用水.html"


def run(page, url, width):
    errors = []
    requests = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda request: requests.append(request.url))
    page.goto(url)
    expect(page.get_by_role("heading", name="沙中田间用水", exact=True)).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
    page.get_by_role("link", name="换算水量").click()
    assert page.url.endswith("#calc")

    depth = page.locator("#depth-result")
    area = page.get_by_label("面积（亩）")
    depth_mm = page.get_by_label("水深（毫米）")
    calculate_depth = page.get_by_role("button", name="算折合水量")
    calculate_depth.click()
    expect(depth).to_have_text("请填写大于零的面积。")
    expect(area).to_be_focused()
    expect(area).to_have_attribute("aria-invalid", "true")
    area.fill("0")
    calculate_depth.click()
    expect(depth).to_have_attribute("data-error", "")
    area.fill("3")
    expect(area).not_to_have_attribute("aria-invalid", "true")
    expect(depth).to_have_text("数字或单位已改，请重新计算。")
    depth_mm.fill("-10")
    calculate_depth.click()
    expect(depth).to_have_text("请填写零或正数的水深。")
    for a, d, result in (
        ("3", "10", "按给定面积折合 约 20 立方米（20,000 升）。"),
        ("1.5", "0.5", "按给定面积折合 约 0.5 立方米（500 升）。"),
        ("1", "0.000001", "按给定面积折合 小于 0.001 升。"),
        ("2", "0", "按给定面积折合 0 立方米（0 升）。"),
        ("1e308", "1e308", "这个数太大，先核对单位，再分成几段换算。"),
    ):
        area.fill(a)
        depth_mm.fill(d)
        depth_mm.press("Enter")
        expect(depth).to_have_text(result)
    page.locator("#depth-form").get_by_role("button", name="清空").click()
    expect(area).to_have_value("")
    expect(depth_mm).to_have_value("")
    expect(depth).to_have_text("等你填入两项数字。")

    flow = page.locator("#flow-result")
    rate = page.get_by_label("流量", exact=True)
    time = page.get_by_label("持续时间")
    rate_unit = page.get_by_label("流量单位")
    time_unit = page.get_by_label("时间单位")
    calculate_flow = page.get_by_role("button", name="算经过的水量")
    rate.fill("20")
    calculate_flow.click()
    expect(flow).to_have_text("请填写零或正数的持续时间。")
    expect(time).to_be_focused()
    time.fill("30")
    calculate_flow.click()
    expect(flow).to_have_text("从该测点流过 约 0.6 立方米（600 升）。")
    time_unit.select_option("hour")
    expect(flow).to_have_text("数字或单位已改，请重新计算。")
    time.fill("0.5")
    calculate_flow.click()
    expect(flow).to_have_text("从该测点流过 约 0.6 立方米（600 升）。")
    rate_unit.select_option("m3ph")
    rate.fill("3")
    calculate_flow.click()
    expect(flow).to_have_text("从该测点流过 约 1.5 立方米（1,500 升）。")
    time_unit.select_option("min")
    time.fill("15")
    calculate_flow.click()
    expect(flow).to_have_text("从该测点流过 约 0.75 立方米（750 升）。")
    rate.fill("-3")
    calculate_flow.click()
    expect(flow).to_have_text("请填写零或正数的流量。")
    rate.fill("0")
    calculate_flow.click()
    expect(flow).to_have_text("从该测点流过 0 立方米（0 升）。")
    page.locator("#flow-form").get_by_role("button", name="清空").click()
    expect(flow).to_have_text("等你填入两项数字。")
    expect(rate).to_have_value("")
    expect(time).to_have_value("")
    expect(rate_unit).to_have_value("lpm")
    expect(time_unit).to_have_value("min")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
    assert not errors, errors
    assert len(requests) == 1, requests


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", help="Atlas base URL for the same tests over HTTP")
    args = parser.parse_args()
    url = args.base.rstrip("/") + "/" + quote(FILENAME) if args.base else (ATLAS / FILENAME).as_uri()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge")
        for width in (320, 390, 1200):
            page = browser.new_page(viewport={"width": width, "height": 900}, offline=not args.base)
            run(page, url, width)
            page.close()
            print(f"{width}px: both water calculations, input validation and zero additional requests passed")
        page = browser.new_page(java_script_enabled=False, offline=not args.base)
        page.goto(url)
        expect(page.get_by_text("脚本关闭，仍可参照两个例子手算。")).to_be_visible()
        expect(page.get_by_text("怎样安全估个小流量。")).to_be_visible()
        expect(page.get_by_role("button", name="算折合水量")).to_be_disabled()
        expect(page.get_by_role("link", name="打开沟渠通水记录表")).to_have_attribute(
            "href", "沙中走访手册.html#ditch"
        )
        browser.close()
        print("No JavaScript: formulas, safety note and link to the field record are available")


if __name__ == "__main__":
    main()
