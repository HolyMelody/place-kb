"""Verify the map volumes and their shared figure in Edge."""

import argparse
from pathlib import Path

from playwright.sync_api import sync_playwright


ATLAS = Path(__file__).resolve().parents[2] / "人类阅读/图集"
VOLUMES = {
    "05-路与视野.html": 10,
    "06-地质与震动.html": 8,
    "07-把图连起来读.html": 5,
    "11-在这里生活.html": 2,
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default=ATLAS.as_uri())
    base = parser.parse_args().base.rstrip("/") + "/"
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge")
        for width in (320, 390, 1200):
            page = browser.new_page(viewport={"width": width, "height": 900})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            for name, count in VOLUMES.items():
                response = page.goto(base + name)
                assert response and response.ok, (name, response)
                assert page.locator("figure img").count() == count, name
                assert page.evaluate(
                    """async expected => {
                        const images = [...document.querySelectorAll('figure img')];
                        await Promise.all(images.map(img => img.decode()));
                        return images.length === expected && images.every(img => img.naturalWidth > 0);
                    }""", count
                ), name
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (width, name)
            assert not errors, errors
            print(f"{width}px: {len(VOLUMES)} volumes, {sum(VOLUMES.values())} figures passed")
            page.close()
        browser.close()


if __name__ == "__main__":
    main()
