from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(".recording/demo-check")
OUT.mkdir(parents=True, exist_ok=True)

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={"width": 1440, "height": 1100})
    errors = []
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto("http://127.0.0.1:8124/index.html", wait_until="networkidle")
    page.click("#tab-mini")
    page.wait_for_timeout(1500)
    info = page.evaluate(
        """() => {
          const v = document.getElementById('miniVideo');
          return {
            duration: v.duration, width: v.videoWidth, height: v.videoHeight,
            readyState: v.readyState, hidden: v.hidden,
            chapters: document.querySelectorAll('#miniChapters .chapter').length
          };
        }"""
    )
    print("MINI", info)
    page.locator("#panel-mini").scroll_into_view_if_needed()
    page.wait_for_timeout(500)
    page.screenshot(path=str(OUT / "mini-tab.png"))
    page.click('#miniChapters .chapter[data-time="34"]')
    page.wait_for_timeout(1200)
    print("SEEK", page.evaluate("() => document.getElementById('miniVideo').currentTime"))
    page.screenshot(path=str(OUT / "mini-chapter.png"))
    page.click("#tab-web")
    page.wait_for_timeout(800)
    page.locator("#panel-web").scroll_into_view_if_needed()
    page.screenshot(path=str(OUT / "web-tab.png"))
    print("ERRORS", errors)
    browser.close()
