"""Check atlas recovery and the real standalone browser edition."""
import argparse
import hashlib
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys
import tempfile
from threading import Thread

from playwright.sync_api import sync_playwright
from smoke import WEB, Silent

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--browser")
args = parser.parse_args()
sys.path.insert(0, str(WEB.parent / "scripts"))
from build_portable_atlas import build

with ThreadingHTTPServer(("127.0.0.1", 0), partial(Silent, directory=str(WEB))) as server:
    Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=args.browser)
        page = browser.new_page(viewport={"width": 320, "height": 750})
        page.route("**/data/atlas.json", lambda r: r.fulfill(status=503))
        page.goto(url)
        page.get_by_role("heading", name="The district data didn’t load").wait_for()
        assert page.get_by_role("button", name="Compare").is_disabled()
        page.unroute("**/data/atlas.json")
        page.get_by_role("button", name="Reload atlas").click()
        page.get_by_test_id("landmark").wait_for()
        page.close()

        page = browser.new_page(viewport={"width": 375, "height": 750})
        page.route("**/data/calibration.json", lambda r: r.fulfill(status=503))
        page.goto(url + "#validate")
        page.get_by_role("button", name="Retry validation").wait_for()
        page.get_by_role("button", name="Explore", exact=True).click()
        page.get_by_test_id("landmark").wait_for()
        page.get_by_role("button", name="Validate").click()
        page.unroute("**/data/calibration.json")
        page.get_by_role("button", name="Retry validation").click()
        page.get_by_test_id("validation-results").wait_for()
        assert "Synthetic examples, not field accuracy" in page.get_by_test_id("validation-results").inner_text()
        page.close()

        page = browser.new_page(java_script_enabled=False)
        page.goto(url)
        assert page.get_by_role("heading", name="Read the atlas without the map").is_visible()
        assert not page.get_by_role("button", name="Compare", exact=True).is_visible()
        page.close()

        with tempfile.TemporaryDirectory() as temp:
            standalone = Path(temp) / "atlas.html"
            standalone.write_text(build(), encoding="utf-8")
            offline = browser.new_context(offline=True, viewport={"width": 390, "height": 840})
            page = offline.new_page()
            network = []
            page.on("request", lambda r: network.append(r.url))
            page.goto(standalone.as_uri())
            for label in ("Explore", "Compare", "Walks", "Validate"):
                page.get_by_role("button", name=label, exact=True).click()
                assert not page.locator(".empty").count()
                assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
            assert "Synthetic examples, not field accuracy" in page.get_by_test_id("validation-results").inner_text()
            assert not any(r.startswith(("http:", "https:")) for r in network)
            print("Offline fixture sha256:", hashlib.sha256(standalone.read_bytes()).hexdigest())
            offline.close()
        browser.close()
    server.shutdown()
print("PASS: atlas and validation recovery, JavaScript-off reading path, four tabs offline without network.")
