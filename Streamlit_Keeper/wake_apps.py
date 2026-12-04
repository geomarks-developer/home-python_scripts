from __future__ import annotations

import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import urlparse

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright

APPS = [
    "https://pyetftrends.streamlit.app",
    "https://pytickertrends.streamlit.app",
    "https://pystockchoice.streamlit.app",
    "https://pybooktracker.streamlit.app",
    "https://pyetfchoice.streamlit.app",
    "https://pymarketscope.streamlit.app",
]

WAKE_TEXT = "Yes, get this app back up!"
PAGE_TIMEOUT_MS = 120_000
WAKE_TIMEOUT_MS = 180_000
DWELL_MS = 8_000


@dataclass
class Result:
    name: str
    url: str
    status: str
    detail: str


def app_name(url: str) -> str:
    return urlparse(url).netloc.split(".")[0]


def check_app(page, url: str) -> Result:
    name = app_name(url)
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=PAGE_TIMEOUT_MS)
        page.wait_for_timeout(3_000)

        wake_button = page.get_by_text(WAKE_TEXT, exact=False)
        if wake_button.count() > 0 and wake_button.first.is_visible():
            wake_button.first.click()
            page.wait_for_timeout(5_000)
            page.wait_for_load_state("domcontentloaded", timeout=WAKE_TIMEOUT_MS)
            page.wait_for_timeout(DWELL_MS)
            return Result(name, url, "WOKE", "Sleeping app was woken and revisited.")

        page.wait_for_timeout(DWELL_MS)
        return Result(name, url, "ONLINE", "App page loaded successfully.")

    except PlaywrightTimeoutError as exc:
        return Result(name, url, "ERROR", f"Timed out: {exc}")
    except Exception as exc:  # noqa: BLE001
        return Result(name, url, "ERROR", f"{type(exc).__name__}: {exc}")


def main() -> int:
    print("=" * 70)
    print("Streamlit Keeper")
    print(datetime.now(timezone.utc).strftime("UTC run: %Y-%m-%d %H:%M:%S"))
    print("=" * 70)

    results: list[Result] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            viewport={"width": 1280, "height": 900},
            user_agent=(
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "Chrome/131.0 Safari/537.36"
            ),
        )
        page = context.new_page()

        for url in APPS:
            name = app_name(url)
            print(f"\nChecking {name}: {url}")
            result = check_app(page, url)
            results.append(result)
            symbol = "OK" if result.status in {"ONLINE", "WOKE"} else "FAIL"
            print(f"[{symbol}] {result.status}: {result.detail}")

        context.close()
        browser.close()

    good = sum(r.status in {"ONLINE", "WOKE"} for r in results)
    print("\n" + "=" * 70)
    print(f"Available: {good}/{len(results)}")
    for result in results:
        print(f"{result.name:20} {result.status}")
    print("=" * 70)

    return 0 if good == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
