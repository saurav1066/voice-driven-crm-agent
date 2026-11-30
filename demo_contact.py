"""Run the deterministic contact flow with fictional data."""

import argparse
import asyncio
from uuid import uuid4

from playwright.async_api import Error, async_playwright

from crm_browser import ContactBrowser, ContactError


async def run(headless: bool) -> int:
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=headless, channel="chrome")
        try:
            page = await browser.new_page()
            page.set_default_timeout(10_000)
            crm = ContactBrowser(page)
            await crm.open_draft()
            await expect_error(crm, "last name")
            await crm.update_draft(first_name="Sarah", last_name="Smith", email="invalid")
            await expect_error(crm, "valid email")
            suffix = uuid4().hex[:8]
            await crm.update_draft(last_name=f"Miller-{suffix}", email=f"sarah-{suffix}@example.com")
            draft = await crm.validate_draft()
            print(f"Read back from EspoCRM: {draft}", flush=True)
            if (await asyncio.to_thread(input, "Type SAVE to create this fictional contact: ")).strip() != "SAVE":
                print("Cancelled before submission.")
                return 0
            saved = await crm.save_confirmed(draft)
            print(f"Verified reopened contact {saved.id}: {saved.observed}\n{saved.url}", flush=True)
            if not headless:
                await asyncio.to_thread(input, "Press Enter to close the browser: ")
            return 0
        finally:
            await browser.close()


async def expect_error(crm: ContactBrowser, message: str) -> None:
    try:
        await crm.validate_draft()
    except ContactError as exc:
        if message not in str(exc):
            raise
        print(f"Validation observed: {exc}")
    else:
        raise ContactError(f"Expected validation for {message}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--headless", action="store_true")
    args = parser.parse_args()
    try:
        raise SystemExit(asyncio.run(run(args.headless)))
    except (ContactError, Error, AssertionError, EOFError) as exc:
        print(f"Browser workflow stopped: {exc}")
        if exc.__cause__:
            print(f"Details: {exc.__cause__}")
        raise SystemExit(1)
