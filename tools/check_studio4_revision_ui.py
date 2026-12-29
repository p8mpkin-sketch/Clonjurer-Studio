"""Exercise precision planning without creating a paid job."""

from playwright.sync_api import sync_playwright, expect

with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome", headless=True)
    page = browser.new_page(viewport=dict(width=390, height=844))
    page.set_default_timeout(12000)
    page_errors = []
    page.on("pageerror", lambda e: page_errors.append(e.message))
    page.on(
        "request",
        lambda r: page_errors.append("unexpected charge") if r.url.endswith("/studio/create") else None,
    )
    page.goto("http://127.0.0.1:8899/#task/152")
    button = page.get_by_role("button", name="精修此稿")
    button.wait_for()
    button.click()
    page.locator(".s4-prompt textarea").wait_for()
    expect(page.locator(".s4-hint")).to_contain_text("精修 #152")
    page.get_by_label("网页创作模式").select_option("refine")
    page.locator(".s4-go").first.click()
    expect(page.locator(".s4-dialog[open]")).to_contain_text("沿用 #152")
    page.keyboard.press("Escape")
    page.locator(".s4-prompt textarea").fill("为新展览设计一张交互图表")
    expect(page.locator(".s4-hint")).not_to_contain_text("精修 #152")
    page.locator(".s4-go").first.click()
    expect(page.locator(".s4-dialog[open]")).not_to_contain_text("沿用 #152")
    assert not page_errors, page_errors
    browser.close()
print("PASS independent revision plan, editing resets the parent, no submission")
