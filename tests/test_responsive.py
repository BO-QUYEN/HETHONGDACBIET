from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright


@pytest.mark.parametrize("engine,widths", [
    ("chromium", [320, 375, 390, 430, 768, 1024, 1280, 1440, 1920]),
    ("webkit", [390, 768]),
])
def test_responsive_navigation(server, engine, widths):
    screenshots = Path("test-results")
    screenshots.mkdir(exist_ok=True)
    with sync_playwright() as playwright:
        browser = getattr(playwright, engine).launch()
        page = browser.new_page(reduced_motion="reduce")
        page_errors = []
        page.on("pageerror", lambda error: page_errors.append(str(error)))
        page.goto(server + "/login")
        assert page.locator("body").evaluate("(element) => getComputedStyle(element).backgroundColor") == "rgb(8, 15, 31)"
        for width in widths:
            page.set_viewport_size({"width": width, "height": 900})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), ("/login", width)
            if width in (390, 768, 1440):
                page.screenshot(path=screenshots / f"{engine}-{width}-login.png")
        page.get_by_label("Tên đăng nhập").fill("admin")
        page.locator("#login-password").fill("admin")
        page.get_by_role("button", name="Hiện mật khẩu").click()
        assert page.locator("#login-password").get_attribute("type") == "text"
        page.get_by_role("button", name="Ẩn mật khẩu").click()
        page.locator("#login-password").press("Enter")
        page.wait_for_url(server + "/")
        for width in widths:
            dimensions = [(width, 900)]
            if width == 390:
                dimensions.append((844, 390))
            for viewport_width, height in dimensions:
                page.set_viewport_size({"width": viewport_width, "height": height})
                routes = ["/", "/audit", "/account"]
                if viewport_width in (390, 768, 1440):
                    routes.extend(("/account/manage", "/system/catalog", "/system/roles",
                                   "/system/assignments", "/system/logs"))
                for route in routes:
                    page.goto(server + route)
                    assert page.locator("body").evaluate("(element) => getComputedStyle(element).colorScheme") == "dark"
                    if route.startswith("/system/") or route == "/account/manage":
                        assert page.locator(".system-admin").is_visible()
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (route, viewport_width)
                    if viewport_width >= 1024:
                        nav = page.get_by_role("navigation", name="Điều hướng chính")
                        if not nav.is_visible():
                            page.get_by_role("button", name="Menu điều hướng").click()
                        assert nav.is_visible()
                        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                    if viewport_width in (390, 768, 1440):
                        suffix = route.strip("/").replace("/", "-") or "dashboard"
                        page.screenshot(path=screenshots / f"{engine}-{viewport_width}-{suffix}.png")
                if viewport_width < 1024:
                    page.get_by_role("button", name="Menu điều hướng").click()
                    assert page.get_by_role("navigation", name="Điều hướng chính").is_visible()
        page.goto(server + "/audit")
        page.get_by_label("Tài khoản", exact=True).fill("admin")
        page.get_by_role("button", name="Lọc nhật ký").click()
        page.wait_for_url("**/audit?*username=admin*")
        assert page.locator("#audit-results").is_visible()
        page.locator("[data-audit-detail]").first.click()
        assert page.locator("#audit-dialog").is_visible()
        page.locator("#event-details").wait_for()
        page.get_by_role("button", name="Đóng").click()
        assert not page_errors
        browser.close()
