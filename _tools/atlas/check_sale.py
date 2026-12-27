"""Test the atlas sale calculator in Edge, without contacting a data service."""
import argparse
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

from playwright.sync_api import expect, sync_playwright


PAGE = "卖菜算账.html"
ATLAS = Path(__file__).resolve().parents[2] / "人类阅读" / "图集"


def check(landing):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge")
        for width in (320, 390, 1200):
            page = browser.new_page(viewport={"width": width, "height": 860})
            requests, errors = [], []
            page.on("request", lambda req: requests.append(req.url))
            page.on("pageerror", lambda err: errors.append(str(err)))
            response = page.goto(landing)
            assert response and response.ok, landing

            def loc(id_):
                return page.locator("#" + id_)

            def field(buyer, key):
                return loc(f"buyer-{buyer}-{key}")

            def result(buyer, key, value):
                expect(page.locator(f".card:nth-child({buyer}) [data-result='{key}']")).to_have_text(value)

            def message(buyer, substring):
                expect(page.locator(f".card:nth-child({buyer}) .results")).to_contain_text(substring)

            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
            expect(loc("comparison")).to_contain_text("填好后")
            loc("calculate").click()
            expect(loc("basis-error")).to_contain_text("大于零")
            loc("example").click()
            expect(loc("example-note")).to_contain_text("假设算例")
            expect(loc("example-note")).to_contain_text("不能当作本地报价")
            for buyer, gross, net, today, cash, unit_price in (
                (1, "274.00", "250.00", "194.00", "170.00", "2.50"),
                (2, "275.20", "255.20", "240.20", "220.20", "2.55"),
            ):
                result(buyer, "gross", gross + " 元")
                result(buyer, "net", net + " 元")
                result(buyer, "received", today + " 元")
                result(buyer, "cash", cash + " 元")
                result(buyer, "per-kg", unit_price + " 元/公斤")
                result(buyer, "weight", "95 公斤")
                result(buyer, "remaining", "5 公斤")
            expect(loc("comparison")).to_have_text("全款结清后，乙家多 5.20 元。今天扣除费用后，乙家多 50.20 元。")

            # The comparison can favor different buyers for eventual net and cash today.
            field(2, "due").fill("140")
            expect(loc("comparison")).to_have_text("全款结清后，乙家多 5.20 元。今天扣除费用后，甲家多 54.80 元。")
            field(2, "due").fill("275.21")
            message(2, "欠款超过总货款 275.20 元")
            expect(loc("comparison")).to_contain_text("填好后")
            field(2, "due").fill("275.20")
            result(2, "received", "0.00 元")
            result(2, "cash", "−20.00 元")
            field(2, "weight1").fill("201")
            message(2, "超过出发净重")
            field(2, "weight1").fill("176")
            loc("start-unit").select_option("jin")
            message(1, "超过出发净重 50 公斤")
            message(2, "超过出发净重 50 公斤")
            loc("start-weight").fill("200")
            result(1, "per-kg", "2.50 元/公斤")

            # Print markup shows the exact values and units selected by the user.
            page.evaluate("window.print = () => { window.printWasInvoked = true; }")
            loc("print").click()
            assert page.evaluate("window.printWasInvoked === true")
            page.emulate_media(media="print")
            expect(loc("start-weight")).to_be_hidden()
            expect(page.locator("#start-weight + .print-values")).to_have_text("200")
            expect(page.locator("#buyer-2-unit + .print-values")).to_have_text("斤 · 元/斤")
            expect(loc("example-note")).to_be_visible()
            assert len(re.findall(rb"/Type /Page\b", page.pdf(prefer_css_page_size=True))) == 1
            page.emulate_media(media="screen")

            loc("clear").click()
            for input_ in page.locator("main input").all():
                expect(input_).to_have_value("")
            for select in page.locator("main select").all():
                expect(select).to_have_value("kg")
            expect(loc("start-weight")).to_be_focused()
            expect(loc("example-note")).to_be_hidden()
            assert page.locator("[data-result]").count() == 0

            # Milli-jin rounding, zero-price rejected grade, and three-grade total.
            loc("start-weight").fill("1")
            field(1, "unit").select_option("jin")
            field(1, "weight1").fill(".500")
            message(1, "填写零或正数单价")
            field(1, "price1").fill(".01")
            field(1, "weight2").fill("1.499")
            field(1, "price2").fill("0")
            field(1, "weight3").fill("0.001")
            field(1, "price3").fill("0")
            result(1, "gross", "0.01 元")
            result(1, "weight", "1 公斤")
            result(1, "remaining", "0 公斤")
            field(1, "weight3").fill("0.002")
            message(1, "结算重量合计 1.0005 公斤，超过出发净重 1 公斤")
            field(1, "weight3").fill("1.2345")
            message(1, "最多三位小数")
            field(1, "weight3").fill("-1")
            message(1, "大于零的重量")
            field(1, "weight3").fill("0.001")
            field(1, "price3").fill("0.001")
            message(1, "最多两位小数")
            field(1, "price3").fill("0")
            field(1, "fee").fill("-10")
            message(1, "费用填写零或正数")
            field(1, "fee").fill("0")
            field(2, "weight1").fill("1")
            field(2, "price1").fill("0.01")
            expect(loc("comparison")).to_have_text("全款结清后，两家相同。今天扣除费用后，两家相同。")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
            http_requests = [unquote(urlsplit(url).path) for url in requests if urlsplit(url).scheme in {"http", "https"}]
            expected_requests = [unquote(urlsplit(landing).path)] if landing.startswith(("http://", "https://")) else []
            assert http_requests == expected_requests, requests
            assert not errors, errors
            print(f"{width}px: comparisons, units, validation, clearing and one A4 print page passed")
            page.close()

        offline = browser.new_context(offline=True)
        page = offline.new_page()
        page.goto((ATLAS / PAGE).as_uri())
        page.locator("#example").click()
        expect(page.locator("#comparison")).to_contain_text("乙家多 5.20 元")
        offline.close()
        browser.close()
        print("Saved HTML calculation works with network disabled")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default=ATLAS.as_uri(), help="图集目录地址，可选")
    args = parser.parse_args()
    check(args.base.rstrip("/") + "/" + PAGE)
