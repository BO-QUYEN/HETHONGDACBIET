from urllib.parse import urlencode, urlsplit

from playwright.sync_api import Error, sync_playwright

EOFFICE_URL = "https://eoffice.vnpt.vn/qlvbdh/main"
VIEWER_HOST = "production-sfo.browserless.io"
VIEWER_ORIGIN = f"https://{VIEWER_HOST}"
# Stay below the Browserless Free plan's two-minute session cap.
SESSION_MS = 115_000
VIEWER_MS = 90_000


class RemoteBrowserUnavailable(Exception):
    pass


def open_eoffice(token):
    query = urlencode({"token": token, "timeout": SESSION_MS})
    endpoint = f"wss://{VIEWER_HOST}/chromium?{query}"
    stage = "connect"
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.connect_over_cdp(endpoint, timeout=10_000)
            stage = "navigate"
            page = browser.contexts[0].new_page()
            response = page.goto(EOFFICE_URL, wait_until="domcontentloaded", timeout=15_000)
            if response is None or not response.ok:
                raise RemoteBrowserUnavailable("navigate")
            stage = "live_view"
            cdp = page.context.new_cdp_session(page)
            viewer = cdp.send("Browserless.liveURL", {"interactable": True, "timeout": VIEWER_MS})
            if viewer.get("error") or not viewer.get("liveURL"):
                raise RemoteBrowserUnavailable("live_view")
            url = urlsplit(viewer["liveURL"])
            if url.scheme != "https" or url.netloc != VIEWER_HOST:
                raise RemoteBrowserUnavailable("viewer_origin")
            # Reserve the remote session before the Playwright transport disconnects.
            stage = "reconnect"
            reconnect = cdp.send("Browserless.reconnect", {"timeout": SESSION_MS})
            if reconnect.get("error") or not reconnect.get("browserWSEndpoint"):
                raise RemoteBrowserUnavailable("reconnect")
            return viewer["liveURL"]
    except (Error, ValueError, IndexError):
        # Playwright connection errors can contain the provider token.
        raise RemoteBrowserUnavailable(stage) from None
