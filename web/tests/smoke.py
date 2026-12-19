"""Optional renderer smoke test: requires Python Playwright and Chromium."""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
from playwright.sync_api import sync_playwright

WEB = Path(__file__).resolve().parents[1]
class Silent(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--browser", help="Optional path to a Chromium executable")
    cli.add_argument("--screenshots", type=Path)
    args = cli.parse_args()
    if args.screenshots: args.screenshots.mkdir(exist_ok=True, parents=True)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), partial(Silent, directory=str(WEB)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{httpd.server_port}/"
    atlas = json.loads((WEB / "data/atlas.json").read_text())
    calibration = json.loads((WEB / "data/calibration.json").read_text())
    pts = {row["id"]:row for row in atlas["samples"]}
    lm = atlas["scenario"]["landmarks"]
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.browser, args=["--no-sandbox","--disable-dev-shm-usage"])
        page = browser.new_page(viewport={"width":1365,"height":900})
        errors = []
        page.on("pageerror", lambda ex: errors.append(str(ex)))
        page.goto(url)
        page.get_by_test_id("landmark").wait_for()
        for width in (1365, 390, 320):
            page.set_viewport_size({"width":width, "height":900})
            for mode in ("inspect","compare","walks","validate"):
                page.locator(f"[data-mode={mode}]").click()
                page.wait_for_function("(m) => document.querySelector('[data-mode='+m+']').getAttribute('aria-current') === 'page'",arg=mode)
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), f"Horizontal overflow: {width}/{mode}"
                if args.screenshots and width != 320:
                    page.screenshot(path=str(args.screenshots / f"{width}-{mode}.png"))
        page.locator("[data-mode=inspect]").click()
        for l in lm:
            page.get_by_test_id("landmark").select_option(l["sample_id"])
            v=pts[l["sample_id"]]["predicted_dbm"]
            assert ("Unknown" if v is None else f"{v:.1f}".replace("-","−")) in page.locator(".kpi").inner_text()
        # Project the landmark into browser pixels, including SVG letterboxing, then exercise the real pointer path.
        for landmark in (lm[1], lm[0]):
            x, y = page.locator("#mapplot").evaluate("""(el,q) => {const a=el.createSVGPoint();a.x=24+.88*q.x_m+.42*q.y_m;a.y=278+.19*q.x_m-.43*q.y_m;const b=a.matrixTransform(el.getScreenCTM());return [b.x,b.y]}""", landmark)
            page.mouse.click(x, y)
            assert page.get_by_test_id("landmark").input_value() == landmark["sample_id"]
        page.locator("#mapplot").press("ArrowRight")
        assert page.get_by_test_id("landmark").input_value() != lm[0]["sample_id"]
        page.locator("#field-toggle").click(); assert page.locator("#field-toggle").get_attribute("aria-pressed") == "false"
        page.locator("[data-mode=compare]").click()
        page.get_by_test_id("point-b").select_option(lm[0]["sample_id"])
        assert "0.0" in page.locator(".kpi").inner_text()
        page.get_by_test_id("point-b").select_option(lm[-1]["sample_id"])
        assert "Unknown" in page.locator(".kpi").inner_text()
        page.locator("[data-mode=walks]").click()
        for route in atlas["routes"]:
            page.get_by_test_id("route-picker").select_option(route["id"])
            for i in range(1,5):
                page.get_by_role("button",name="Next stop").click()
                assert page.get_by_test_id("route-step").input_value() == str(i)
                power=pts[route["sample_ids"][i]]["predicted_dbm"]
                assert (f"{power:.1f}".replace("-","−") if power is not None else "Unknown") in page.locator(".kpi").inner_text()
        page.goto(url+"#validate")
        txt=page.get_by_test_id("validation-results").inner_text()
        assert f"{calibration['raw']['mae_db']:.2f}" in txt
        assert f"{calibration['corrected']['mae_db']:.2f}" in txt
        assert not errors, errors
        browser.close()
    httpd.shutdown()
    print("PASS: four views at 1365, 390 and 320 px, named samples, unknowns, keyboard selection, field layer, same-point comparison, route stepping, validation and console checks")

if __name__ == "__main__": main()
