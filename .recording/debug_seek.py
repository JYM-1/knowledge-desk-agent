from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={"width": 1440, "height": 1100})
    page.goto("http://127.0.0.1:8124/index.html", wait_until="networkidle")
    page.click("#tab-mini")
    page.wait_for_timeout(1000)
    print(page.evaluate("""() => {
      const v = document.getElementById('miniVideo');
      return {duration: v.duration, readyState: v.readyState, seekable: v.seekable.length,
              range: v.seekable.length ? [v.seekable.start(0), v.seekable.end(0)] : null,
              netState: v.networkState, paused: v.paused, currentTime: v.currentTime};
    }"""))
    page.evaluate("""() => {
      const v = document.getElementById('miniVideo');
      v.currentTime = 34;
      v.play().catch(() => {});
    }""")
    page.wait_for_timeout(500)
    print("after 0.5", page.evaluate("() => { const v=document.getElementById('miniVideo'); return [v.currentTime, v.paused, v.readyState, v.seeking]; }"))
    page.wait_for_timeout(1500)
    print("after 2.0", page.evaluate("() => { const v=document.getElementById('miniVideo'); return [v.currentTime, v.paused, v.readyState, v.seeking]; }"))
    page.screenshot(path=".recording/demo-check/seek-debug.png")
    browser.close()
