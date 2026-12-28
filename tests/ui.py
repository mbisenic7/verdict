"""Optional end-to-end check. Run with a fresh, local API process and built UI."""

import os
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.getenv("CHROME") or None)
    page = browser.new_page(viewport={"width": 1340, "height": 950})
    page.set_default_timeout(15000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: print(m.text) if m.type == "error" else None)
    page.goto("http://127.0.0.1:8000/")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    click("Generate sample data")
    page.locator("tbody tr").first.wait_for()
    page.screenshot(path="docs/dashboard.png")
    click("New transaction")
    click("Evaluate")
    page.get_by_text("Decision details").wait_for()
    click("Close")
    page.locator('input[placeholder="Search transactions"]').fill("A-021")
    page.locator("tbody tr").first.wait_for()
    page.get_by_label("Outcome", exact=True).select_option("review")
    page.get_by_placeholder("Search transactions").fill("")
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.set_viewport_size({"width": 1340, "height": 950})
    click("Policy lab")
    page.get_by_label("Decision rules").fill("decline large when cents >= 100000\nreview intl when foreign == true\nreview elevated when cents >= 10000\napprove otherwise")
    click("Replay draft")
    page.get_by_text("of 101 changed", exact=False).wait_for()
    page.screenshot(path="docs/replay.png")
    click("Publish version")
    page.get_by_text("Published v2").wait_for()
    click("Decisions")
    click("Start stream")
    page.wait_for_timeout(2600)
    click("Stop stream")
    assert (
        page.request.get("http://127.0.0.1:8000/api/decisions").json()[0]["version"]
        == 2
    )
    assert not errors, errors
    print("PASS simulation, form, filter, mobile bounds, replay, publish, streaming")
    browser.close()
