from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright


def assert_text_contrast(page, route):
    failures = page.evaluate(r"""() => {
      const channels = value => value.match(/[\d.]+/g).map(Number);
      const luminance = rgb => rgb.slice(0, 3).map(v => {
        v /= 255;
        return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4;
      }).reduce((sum, v, i) => sum + v * [.2126, .7152, .0722][i], 0);
      const blend = (front, behind) => {
        const alpha = front[3] ?? 1;
        return behind.map((value, i) => alpha * front[i] + (1 - alpha) * value);
      };
      const failures = [];
      function check(element, text, foregroundColor) {
        let background = [8, 15, 31];
        const layers = [];
        for (let ancestor = element; ancestor; ancestor = ancestor.parentElement) {
          layers.push(channels(getComputedStyle(ancestor).backgroundColor));
        }
        for (const layer of layers.reverse()) background = blend(layer, background);
        const foreground = blend(channels(foregroundColor), background);
        const levels = [luminance(foreground), luminance(background)].sort((a, b) => b - a);
        const ratio = (levels[0] + .05) / (levels[1] + .05);
        if (ratio < 4.5) failures.push([text.slice(0, 65), ratio.toFixed(2), foregroundColor, background]);
      }
      const root = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      for (let node = root.nextNode(); node; node = root.nextNode()) {
        const text = node.textContent.trim();
        const element = node.parentElement;
        if (!text || element.closest('script, style, svg, .sr-only, select')) continue;
        const range = document.createRange();
        range.selectNodeContents(node);
        if (!range.getClientRects().length) continue;
        const style = getComputedStyle(element);
        if (style.visibility === 'visible') check(element, text, style.color);
      }
      for (const field of document.querySelectorAll('input:not([type="checkbox"]):not([type="hidden"]), textarea, select')) {
        if (!field.getClientRects().length || field.disabled) continue;
        const style = getComputedStyle(field);
        if (style.visibility !== 'visible') continue;
        check(field, field.name || 'Ô nhập', style.color);
        if (field.placeholder) check(field, field.placeholder, getComputedStyle(field, '::placeholder').color);
      }
      return failures;
    }""")
    if failures:
        pytest.fail(f"{route}: {failures!r}", pytrace=False)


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
                assert_text_contrast(page, "/login")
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
                                   "/system/assignments", "/system/logs", "/maxtool", "/browser/eoffice"))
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
                        assert_text_contrast(page, route)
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
        page.goto(server + "/error-test")
        assert_text_contrast(page, "/error-test")
        assert not page_errors
        browser.close()
