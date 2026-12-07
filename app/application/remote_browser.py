from urllib.parse import urlencode, urlsplit

from playwright.sync_api import Error, sync_playwright

EOFFICE_URL = "https://eoffice.vnpt.vn/qlvbdh/main"
VIEWER_HOST = "production-sfo.browserless.io"
VIEWER_ORIGIN = f"https://{VIEWER_HOST}"
SESSION_MS = 300_000


class RemoteBrowserUnavailable(Exception):
    pass


def open_eoffice(token):
    query = urlencode({"token": token, "timeout": SESSION_MS})
    endpoint = f"wss://{VIEWER_HOST}/chromium?{query}"
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.connect_over_cdp(endpoint, timeout=10_000)
            page = browser.contexts[0].new_page()
            response = page.goto(EOFFICE_URL, wait_until="domcontentloaded", timeout=15_000)
            if response is None or not response.ok:
                raise RemoteBrowserUnavailable
            cdp = page.context.new_cdp_session(page)
            viewer = cdp.send("Browserless.liveURL", {"interactable": True, "timeout": SESSION_MS})
            if viewer.get("error") or not viewer.get("liveURL"):
                raise RemoteBrowserUnavailable
            url = urlsplit(viewer["liveURL"])
            if url.scheme != "https" or url.netloc != VIEWER_HOST:
                raise RemoteBrowserUnavailable
            # Reserve the remote session before the Playwright transport disconnects.
            reconnect = cdp.send("Browserless.reconnect", {"timeout": SESSION_MS})
            if reconnect.get("error") or not reconnect.get("browserWSEndpoint"):
                raise RemoteBrowserUnavailable
            return viewer["liveURL"]
    except (Error, ValueError, IndexError):
        # Playwright connection errors can contain the provider token.
        raise RemoteBrowserUnavailable from None
