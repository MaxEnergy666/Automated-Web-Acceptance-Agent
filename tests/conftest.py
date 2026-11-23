import os
from urllib.parse import urlsplit

import pytest


@pytest.fixture(scope="session")
def fixture_url():
    url = os.environ.get("P2_FIXTURE_URL", "http://127.0.0.1:8072").rstrip("/")
    origin = urlsplit(url)
    if (
        origin.scheme != "http" or origin.hostname != "127.0.0.1" or origin.path
        or origin.query or origin.fragment or origin.username or origin.password
    ):
        pytest.fail("Browser checks require an HTTP loopback origin")
    return url


@pytest.fixture(scope="session")
def browser(fixture_url):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        instance = playwright.chromium.launch(headless=True)
        try:
            yield instance
        finally:
            instance.close()


@pytest.fixture
def open_page(browser, fixture_url):
    contexts = []

    def make_page(session=None):
        context = browser.new_context(base_url=fixture_url)
        contexts.append(context)
        context.set_default_timeout(10_000)
        if session is not None:
            context.add_cookies(
                [
                    {
                        "name": "fixture_session",
                        "value": session.token,
                        "url": fixture_url + "/",
                        "httpOnly": True,
                        "sameSite": "Strict",
                    }
                ]
            )
        return context.new_page()

    try:
        yield make_page
    finally:
        for context in reversed(contexts):
            context.close()
