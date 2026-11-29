"""Browser smoke test for the built map. Run with Python and Playwright Chromium."""
import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def check_map():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.goto((ROOT / "interactive_flood_map.html").as_uri(), wait_until="domcontentloaded")
        for reach, folder in [("agra", "pilot-data"), ("kalpi", "regional")]:
            page.locator(f"#btn-reach-{reach}").click()
            roads = page.locator("#chk-roads")
            roads.uncheck(force=True)
            expect(roads).not_to_be_checked()
            roads.check(force=True)
            bounds = json.loads((ROOT / folder / f"{reach}_probe_grid.json").read_text())["bounds"]
            lat, lon = (bounds[0] + bounds[2]) / 2, (bounds[1] + bounds[3]) / 2
            page.evaluate("([lat,lon]) => map.fire('click', {latlng:L.latLng(lat,lon)})", [lat, lon])
            body = page.locator("#probe-body")
            expect(body).to_contain_text("Terrain Slope")
            if reach == "agra":
                expect(body).not_to_contain_text("August 2022")
            else:
                expect(body).to_contain_text("August 2022")
        assert not errors, errors
        browser.close()


if __name__ == "__main__":
    check_map()
    print("Both reach switches, road controls and probe results passed.")
