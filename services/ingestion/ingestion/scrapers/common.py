from __future__ import annotations

import asyncio
from pathlib import Path
import random
import re
from typing import Any

from playwright.async_api import BrowserContext, Page, Playwright


class AntiBotBlockedError(RuntimeError):
    """Raised when a platform presents a CAPTCHA, Cloudflare challenge, or anti-bot wall.

    Per policy, scrapers NEVER attempt to solve, click through, wait out, or bypass
    any CAPTCHA or anti-bot gate. They raise this error immediately and checkpoint BLOCKED.
    """

    def __init__(self, platform: str, reason: str, url: str = "") -> None:
        self.platform = platform
        self.reason = reason
        self.url = url
        super().__init__(f"[{platform}] Blocked by anti-bot/verification gate ({reason}) at {url}")


CLOUDFLARE_OR_CAPTCHA_SIGNALS = (
    "just a moment...",
    "performing security verification",
    "verify you are human",
    "attention required! | cloudflare",
    "checking if the site connection is secure",
    "our systems have detected unusual traffic",
    "g-recaptcha",
    "hcaptcha",
    "cf-turnstile",
    "px-captcha",
    "perimeterx",
    "press & hold",
)


async def check_for_antibot_block(page: Page, platform: str, status_code: int | None = None) -> None:
    """Detect CAPTCHA / Cloudflare / anti-bot gates and raise AntiBotBlockedError immediately."""
    url = page.url or ""
    if "/sorry/" in url.lower() or "recaptcha" in url.lower():
        raise AntiBotBlockedError(platform, "captcha_redirect", url)
    try:
        title = (await page.title() or "").strip().lower()
    except Exception:
        title = ""
    if any(sig in title for sig in ("just a moment", "attention required", "robot check", "captcha", "access denied")):
        raise AntiBotBlockedError(platform, f"challenge_title:{title}", url)
    if status_code == 403:
        try:
            body_snippet = (await page.locator("body").inner_text(timeout=3000) or "")[:800].lower()
        except Exception:
            body_snippet = ""
        for sig in CLOUDFLARE_OR_CAPTCHA_SIGNALS:
            if sig in body_snippet:
                raise AntiBotBlockedError(platform, f"http_403_challenge:{sig}", url)
    try:
        body_snippet = (await page.locator("body").inner_text(timeout=2500) or "")[:800].lower()
    except Exception:
        body_snippet = ""
    for sig in CLOUDFLARE_OR_CAPTCHA_SIGNALS:
        if sig in body_snippet:
            raise AntiBotBlockedError(platform, f"challenge_body:{sig}", url)


async def polite_delay(min_s: float = 1.5, max_s: float = 3.5) -> None:
    await asyncio.sleep(random.uniform(min_s, max_s))


async def open_browser_context(
    playwright: Playwright,
    headless: bool = True,
    user_data_dir: Path | None = None,
    use_system_chrome: bool = True,
) -> tuple[Any, BrowserContext]:
    """Open either an ephemeral headless/headed browser or a persistent user-data-dir profile."""
    common_kwargs: dict[str, Any] = {
        "viewport": {"width": 1366, "height": 900},
        "locale": "en-AU",
        "timezone_id": "Australia/Sydney",
    }
    if headless:
        common_kwargs["user_agent"] = (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        )

    if user_data_dir is not None:
        user_data_dir.mkdir(parents=True, exist_ok=True)
        # Prefer system Google Chrome when running headed persistent profile so Google Sign-In works cleanly
        if use_system_chrome and not headless:
            try:
                context = await playwright.chromium.launch_persistent_context(
                    user_data_dir=str(user_data_dir),
                    channel="chrome",
                    headless=False,
                    **common_kwargs,
                )
                return None, context
            except Exception:
                pass
        context = await playwright.chromium.launch_persistent_context(
            user_data_dir=str(user_data_dir),
            headless=headless,
            **common_kwargs,
        )
        return None, context

    browser = await playwright.chromium.launch(headless=headless)
    context = await browser.new_context(**common_kwargs)
    return browser, context


async def launch_interactive_login_browser(
    user_data_dir: Path,
    sentinel_file: Path,
) -> dict[str, Any]:
    """Open visible Chrome with persistent profile for Google Maps, Uber Eats, and DoorDash login/verification.

    Exits gracefully (flushing cookies to disk) either when the user closes the browser window
    OR when `sentinel_file` is created.
    """
    from playwright.async_api import async_playwright

    if sentinel_file.exists():
        sentinel_file.unlink()

    urls = [
        ("Google Maps", "https://www.google.com/maps/search/restaurants+in+Kingsford+NSW+2032/@-33.9226,151.2269,15z?hl=en"),
        ("Uber Eats AU", "https://www.ubereats.com/au"),
        ("DoorDash AU", "https://www.doordash.com/en-AU/food-delivery/kingsford-nsw-restaurants/"),
    ]

    async with async_playwright() as p:
        _, context = await open_browser_context(
            p, headless=False, user_data_dir=user_data_dir, use_system_chrome=True
        )
        closed_evt = asyncio.Event()
        context.on("close", lambda *_: closed_evt.set())

        first_page = context.pages[0] if context.pages else await context.new_page()
        for idx, (label, url) in enumerate(urls):
            pg = first_page if idx == 0 else await context.new_page()
            try:
                await pg.goto(url, wait_until="domcontentloaded", timeout=30000)
                print(f"[Login Browser] Opened {label}: {url}", flush=True)
            except Exception as e:
                print(f"[Login Browser] Warning opening {label}: {e}", flush=True)

        await first_page.bring_to_front()
        print(
            "\n[Login Browser] READY! Please sign in to Google (and verify Uber Eats / DoorDash if desired). "
            "Close the browser window when finished (or tell the assistant you are done).",
            flush=True,
        )

        # Wait until user closes the browser OR sentinel file appears
        while not closed_evt.is_set():
            if sentinel_file.exists():
                print("[Login Browser] Sentinel received; closing browser gracefully to flush cookies...", flush=True)
                try:
                    await context.close()
                except Exception:
                    pass
                break
            if len(context.pages) == 0:
                break
            await asyncio.sleep(0.5)

        if not closed_evt.is_set():
            try:
                await context.close()
            except Exception:
                pass

    return {"status": "login_session_saved", "profile_dir": str(user_data_dir)}


def parse_int_from_text(text: str | None) -> int | None:
    if not text:
        return None
    m = re.search(r"(\d[\d,]*)", text)
    if not m:
        return None
    try:
        return int(m.group(1).replace(",", ""))
    except ValueError:
        return None
