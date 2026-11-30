"""Browser-only contact creation in the EspoCRM public demo."""

import re
from collections.abc import Callable
from dataclasses import dataclass

from playwright.async_api import Error, Page, expect

DEMO_URL = "https://demo.us.espocrm.com/"
DEMO_ROUTE = r"^https://demo\.us\.espocrm\.com/(?:\?[^#]*)?"
CONTACT_DRAFT = re.compile(DEMO_ROUTE + r"#Contact/create$")
CONTACT_VIEW = re.compile(DEMO_ROUTE + r"#Contact/view/([A-Za-z0-9_-]+)$")


class ContactError(Exception):
    """The browser did not reach the expected workflow state."""


class TurnSuperseded(ContactError):
    """New input arrived before the next browser mutation."""


class SaveUnresolved(ContactError):
    """A Save may have been dispatched. Do not submit again automatically."""


@dataclass(frozen=True)
class Contact:
    first_name: str
    last_name: str
    email: str


@dataclass(frozen=True)
class SavedContact:
    id: str
    url: str
    observed: Contact


class ContactBrowser:
    def __init__(self, page: Page):
        self.page = page
        self.first_name = page.locator('input[data-name="firstName"]')
        self.last_name = page.locator('input[data-name="lastName"]')
        self.email = page.locator('.field[data-name="emailAddress"] input[type="email"]')
        self.save_button = page.locator('button[data-action="save"]')
        self.save_attempted = False

    async def open_draft(self, *, check_current: Callable[[], None] | None = None) -> None:
        if self.save_attempted:
            raise ContactError("Start a fresh browser session for another contact.")
        await self.page.goto(DEMO_URL, wait_until="domcontentloaded")
        contacts = self.page.locator('a[href="#Contact"]:visible')
        login = self.page.get_by_role("button", name="Login", exact=True)
        await expect(login.or_(contacts).first).to_be_visible()
        if await login.is_visible():
            if check_current is not None:
                check_current()
            await login.click()
        if check_current is not None:
            check_current()
        await contacts.click()
        create = self.page.locator('a[href="#Contact/create"]:visible')
        await expect(create).to_be_visible()
        if check_current is not None:
            check_current()
        await create.click()
        await self._expect_draft()

    async def _expect_draft(self) -> None:
        await expect(self.page).to_have_url(CONTACT_DRAFT)
        await expect(self.last_name).to_be_editable()

    async def update_draft(
        self, *, first_name: str | None = None, last_name: str | None = None,
        email: str | None = None, check_current: Callable[[], None] | None = None,
    ) -> Contact:
        await self._expect_draft()
        for field, value, limit in (
            (self.first_name, first_name, 100),
            (self.last_name, last_name, 100),
            (self.email, email, 255),
        ):
            if value is not None:
                value = value.strip()
                if len(value) > limit or "\n" in value or "\r" in value:
                    raise ContactError("Enter a single line within the field's length limit.")
                if check_current is not None:
                    check_current()
                await field.fill(value)
                await expect(field).to_have_value(value)
        return await self.read_draft()

    async def _read_fields(self) -> Contact:
        return Contact(
            await self.first_name.input_value(),
            await self.last_name.input_value(),
            await self.email.input_value(),
        )

    async def read_draft(self) -> Contact:
        await self._expect_draft()
        return await self._read_fields()

    async def validate_draft(self) -> Contact:
        observed = await self.read_draft()
        if not observed.last_name.strip():
            raise ContactError("Enter a last name before saving.")
        if observed.email and not await self.email.evaluate("(input) => input.validity.valid"):
            raise ContactError("Enter a valid email address or leave it blank.")
        return observed

    async def save_confirmed(
        self, confirmed: Contact, *, check_current: Callable[[], None] | None = None,
    ) -> SavedContact:
        if self.save_attempted:
            raise ContactError("Save has already been attempted in this session.")
        if await self.validate_draft() != confirmed:
            raise ContactError("The draft changed. Review its current values before saving.")
        if not await self.save_button.is_visible():
            raise ContactError("Save is unavailable. Reopen or review the CRM form.")
        if self.save_attempted:
            raise ContactError("Save has already been attempted in this session.")
        if check_current is not None:
            check_current()
        self.save_attempted = True
        try:
            # Check the visible form and dispatch in the same DOM operation.
            clicked = await self.save_button.evaluate(
                """(button, values) => {
                    const selectors = [
                        'input[data-name="firstName"]',
                        'input[data-name="lastName"]',
                        '.field[data-name="emailAddress"] input[type="email"]',
                    ];
                    if (location.origin !== 'https://demo.us.espocrm.com' ||
                        location.hash !== '#Contact/create' ||
                        !button.getClientRects().length ||
                        button.matches(':disabled, [aria-disabled="true"]') ||
                        !selectors.every((selector, i) => {
                            const inputs = document.querySelectorAll(selector);
                            return inputs.length === 1 && inputs[0].value === values[i];
                        })) return false;
                    button.click();
                    return true;
                }""",
                [confirmed.first_name, confirmed.last_name, confirmed.email],
                timeout=1_000,
            )
        except Error as exc:
            raise SaveUnresolved("Save dispatch could not be confirmed. Inspect the CRM.") from exc
        if not clicked:
            self.save_attempted = False
            raise ContactError("The form changed before Save. Review the current draft.")
        try:
            await expect(self.page).to_have_url(CONTACT_VIEW, timeout=10_000)
            url = self.page.url
            await self._expect_detail(confirmed)
            await self.page.reload(wait_until="domcontentloaded")
            await expect(self.page).to_have_url(url)
            await self._expect_detail(confirmed)

        except (Error, AssertionError, ContactError) as exc:
            raise SaveUnresolved(
                f"Save could not be verified at {self.page.url}. Inspect the CRM before submitting again."
            ) from exc
        match = CONTACT_VIEW.fullmatch(url)
        assert match is not None
        return SavedContact(match[1], url, confirmed)

    async def _expect_detail(self, contact: Contact) -> None:
        name = " ".join(filter(None, (contact.first_name, contact.last_name)))
        await expect(self.page.locator('.field[data-name="name"]')).to_have_text(name)
        email = self.page.locator('.field[data-name="emailAddress"]')
        if contact.email:
            await expect(email).to_have_text(contact.email)
        else:
            await expect(email.get_by_role("link", name=re.compile("@"))).to_have_count(0)
            await expect(email).to_be_visible()
