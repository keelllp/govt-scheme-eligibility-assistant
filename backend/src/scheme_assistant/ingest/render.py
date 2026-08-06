"""Headless rendering for JavaScript-driven scheme portals.

Aggregator portals (UMANG, myScheme) ship an empty app shell and load
their content from an API after boot, so a plain HTTP fetch returns no
text at all. Scheme-specific portals are usually static and never need
this - which is why rendering is a fallback rather than the default.

Playwright is imported lazily: the rest of the pipeline must remain
usable without a browser installed.
"""

DEFAULT_TIMEOUT_MS = 30_000
DEFAULT_WAIT_UNTIL = "networkidle"


def render_html(url: str, timeout_ms: int = DEFAULT_TIMEOUT_MS) -> str:
    """Return the DOM's HTML after scripts have run."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            page.goto(url, timeout=timeout_ms, wait_until=DEFAULT_WAIT_UNTIL)
            return page.content()
        finally:
            browser.close()
