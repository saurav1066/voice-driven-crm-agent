"""Account-free text agent for creating one EspoCRM contact."""

import argparse
import asyncio
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum, auto
from urllib.request import ProxyHandler, Request, build_opener

from playwright.async_api import Error, async_playwright

from crm_browser import Contact, ContactBrowser, ContactError, SaveUnresolved, TurnSuperseded

FIELDS = ("first_name", "last_name", "email")
ACTIONS = ("open", "update", "review", "question", "cancel", "unsupported", "clarify")
CONFIRMATIONS = {
    "save", "save it", "please save it", "yes save it", "yes, save it",
    "that's fine. save it", "go ahead and save it",
}
EMAIL_INPUT = re.compile(
    r"(?:the email is |email is |email address is )?([^\s@]+@[^\s@]+\.[^\s@.]+)\.?",
    re.IGNORECASE,
)
OPENERS = {"create a contact", "help me create a contact", "create a new contact"}
READBACKS = {
    "review", "review the draft", "show me the draft", "show me the draft again",
    "read it back", "read back the draft",
}
RESTARTS = {"restart draft", "reopen contact form", "reopen the contact form"}
CANCELLATIONS = {"cancel", "stop", "don't save", "do not save", "don't save yet", "do not save yet"}
PROMPT = """Route the latest user message for a single EspoCRM contact creation workflow.
Call contact_turn exactly once. Never answer in prose.
open: user wants to start a new contact and hasn't provided fields.
update: user supplies or corrects contact fields, in any order. Include only fields
explicitly supplied in the latest message. Never repeat unchanged fields from history.
When a correction says 'Miller, not Smith', use Miller. An explicit request to clear
first name or email uses an empty string. Preserve spelling and email punctuation.
review: user asks to review or save. The application handles actual confirmation.
question: user asks about contact creation or form requirements without changing fields.
cancel: user asks to stop or hold off on saving, even if they also supply data.
unsupported: user asks for a different CRM operation.
clarify: the user's meaning or field value is ambiguous.
For a request to create a contact that includes data, choose update.
Fields and operation are the only allowed arguments.
"""
TOOL = {
    "type": "function",
    "function": {
        "name": "contact_turn",
        "description": "Route one user text turn to the contact-creation workflow.",
        "parameters": {
            "type": "object",
            "properties": {
                "operation": {"type": "string", "enum": list(ACTIONS)},
                "first_name": {"type": "string", "description": "New first name, if supplied."},
                "last_name": {"type": "string", "description": "New last name, if supplied."},
                "email": {"type": "string", "description": "New email, if supplied."},
            },
            "required": ["operation"],
            "additionalProperties": False,
        },
    },
}


@dataclass(frozen=True)
class Turn:
    operation: str
    fields: dict[str, str]


class LocalModel:
    def __init__(self, model: str):
        self.model = model
        self.opener = build_opener(ProxyHandler({}))

    async def route(self, message: str, observed: Contact | None) -> Turn:
        return await asyncio.to_thread(self._route, message, observed)

    def _route(self, message: str, observed: Contact | None) -> Turn:
        data = {
            "model": self.model,
            "stream": False,
            "think": False,
            "tools": [TOOL],
            "options": {"temperature": 0},
            "messages": [
                {"role": "system", "content": PROMPT},
                {"role": "system", "content": (
                    f"Current browser draft for context only: {observed!r}"
                    if observed else "There is no open draft."
                )},
                {"role": "user", "content": message},
            ],
        }
        request = Request(
            "http://127.0.0.1:11434/api/chat",
            json.dumps(data).encode(),
            {"Content-Type": "application/json"},
        )
        try:
            with self.opener.open(request, timeout=60) as response:
                calls = json.load(response).get("message", {}).get("tool_calls", [])
        except (OSError, ValueError) as exc:
            raise ContactError(
                f"Local model unavailable. Check that Ollama is running and '{self.model}' is installed."
            ) from exc
        if not isinstance(calls, list) or len(calls) != 1:
            return Turn("clarify", {})
        call = calls[0]
        if not isinstance(call, dict) or not isinstance(call.get("function"), dict):
            return Turn("clarify", {})
        function = call["function"]
        args = function.get("arguments")
        if function.get("name") != "contact_turn" or not isinstance(args, dict):
            return Turn("clarify", {})
        operation = args.get("operation")
        fields = {key: value for key, value in args.items() if key != "operation"}
        if (
            operation not in ACTIONS
            or (operation == "update") != bool(fields)
            or any(key not in FIELDS or not isinstance(value, str) for key, value in fields.items())
        ):
            return Turn("clarify", {})
        return Turn(operation, fields)


class Stage(Enum):
    IDLE = auto()
    DRAFT = auto()
    AWAITING_CONFIRMATION = auto()
    COMPLETED = auto()
    UNRESOLVED = auto()


class TextAgent:
    def __init__(
        self, browser: ContactBrowser, model: LocalModel,
        on_browser_action: Callable[[str], None] | None = None,
    ):
        self.browser = browser
        self.model = model
        self.on_browser_action = on_browser_action
        self.stage = Stage.IDLE
        self.observed: Contact | None = None
        self.pending: Contact | None = None
        self.revision = 0
        self.pending_revision: int | None = None
        self.browser_lock = asyncio.Lock()
        self.save_result: str | None = None

    def begin_turn(self, *, interrupted_playback: bool = False) -> int:
        if interrupted_playback or self.pending_revision != self.revision:
            self._clear_confirmation()
        self.revision += 1
        return self.revision

    def abandon_turn(self, revision: int) -> None:
        if revision == self.revision:
            self._clear_confirmation()

    async def handle(self, text: str, *, revision: int | None = None) -> str:
        if revision is None:
            revision = self.begin_turn()

        def check_current() -> None:
            if revision != self.revision:
                raise TurnSuperseded()

        normalized = re.sub(r"\s+", " ", text.strip().lower().rstrip(".!")).replace("’", "'")
        try:
            async with self.browser_lock:
                check_current()
                if self.save_result is not None:
                    return self.save_result
                if normalized in CANCELLATIONS:
                    return self._cancel()
                if normalized in OPENERS:
                    return await self._apply(Turn("open", {}), check_current)
                if normalized in RESTARTS:
                    self._clear_confirmation()
                    self.stage = Stage.IDLE
                    self.observed = None
                    return await self._apply(Turn("open", {}), check_current)
                if normalized in CONFIRMATIONS:
                    return await self._confirm(check_current)
                if normalized in READBACKS:
                    return await self._review(check_current)
                email = EMAIL_INPUT.fullmatch(text.strip())
                if email:
                    address = email[1].removesuffix(".")
                    return await self._apply(Turn("update", {"email": address}), check_current)
                if self.stage != Stage.IDLE:
                    try:
                        self.observed = await self.browser.read_draft()
                    except (Error, AssertionError) as exc:
                        raise ContactError(
                            "The contact form is unavailable. Say 'restart draft' to open a new form."
                        ) from exc
                    check_current()
                observed = self.observed

            # A slow model call does not hold the browser lock.
            turn = await self.model.route(text, observed)
            async with self.browser_lock:
                check_current()
                return await self._apply(turn, check_current)
        except TurnSuperseded:
            return ""
        except SaveUnresolved as exc:
            self.stage = Stage.UNRESOLVED
            self.save_result = str(exc)
            return self.save_result
        except (ContactError, Error, AssertionError) as exc:
            if revision != self.revision:
                return ""
            self._clear_confirmation()
            return f"The workflow paused. {str(exc).splitlines()[0]}"

    async def _confirm(self, check_current: Callable[[], None]) -> str:
        if self.pending is None:
            return await self._review(check_current)
        confirmed = self.pending
        self._clear_confirmation()
        self._browser_action("Saving and verifying the contact")
        saved = await self.browser.save_confirmed(confirmed, check_current=check_current)
        self.stage = Stage.COMPLETED
        name = self._name(saved.observed)
        self.save_result = f"Verified {name} in the saved contact record. {saved.url}"
        return self.save_result

    async def _apply(self, turn: Turn, check_current: Callable[[], None]) -> str:
        if turn.operation == "question":
            if self.pending is not None:
                self.pending_revision = self.revision
            answer = (
                "Last name is required. First name and email can be left blank. "
                "EspoCRM opens the contact record after Save."
            )
            if self.observed is not None:
                answer += " Your current draft stays as it is."
            return answer
        self._clear_confirmation()
        if turn.operation in {"open", "update"}:
            if self.stage == Stage.IDLE:
                self._browser_action("Opening the contact form")
                await self.browser.open_draft(check_current=check_current)
                self.stage = Stage.DRAFT
                check_current()
            if turn.operation == "update":
                self._browser_action("Updating the contact form")
                self.observed = await self.browser.update_draft(
                    **turn.fields, check_current=check_current,
                )
            check_current()
            return await self._review(check_current)
        if turn.operation == "review":
            return await self._review(check_current)
        if turn.operation == "cancel":
            return self._cancel()
        if turn.operation == "unsupported":
            return "I can create a contact. Tell me the new contact's details to continue."
        return "I need a little more detail. Tell me which contact field to fill or correct."

    def _browser_action(self, message: str) -> None:
        if self.on_browser_action is not None:
            self.on_browser_action(message)

    def _clear_confirmation(self) -> None:
        self.pending = None
        self.pending_revision = None
        if self.stage == Stage.AWAITING_CONFIRMATION:
            self.stage = Stage.DRAFT

    def _cancel(self) -> str:
        self._clear_confirmation()
        return "Save is cancelled. You can continue editing or ask to review the draft."

    async def _review(self, check_current: Callable[[], None]) -> str:
        if self.stage == Stage.IDLE:
            return "Tell me the contact's name to start a draft."
        self.observed = await self.browser.read_draft()
        try:
            validated = await self.browser.validate_draft()
        except ContactError as exc:
            self._clear_confirmation()
            return str(exc)
        check_current()
        self.pending = validated
        self.pending_revision = self.revision
        self.stage = Stage.AWAITING_CONFIRMATION
        name = self._name(validated)
        email = validated.email or "blank"
        return f"On the form I see {name}, email {email}. Reply 'save it' to confirm."

    @staticmethod
    def _name(contact: Contact) -> str:
        return " ".join(filter(None, (contact.first_name, contact.last_name)))


async def run(model: str, headless: bool) -> None:
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(channel="chrome", headless=headless)
        try:
            page = await browser.new_page()
            page.set_default_timeout(10_000)
            agent = TextAgent(ContactBrowser(page), LocalModel(model))
            print("Use fictional contact details. Type /exit to close Chrome.", flush=True)
            while True:
                try:
                    text = (await asyncio.to_thread(input, "You: ")).strip()
                except EOFError:
                    break
                if text == "/exit":
                    break
                if text:
                    print(f"Agent: {await agent.handle(text)}", flush=True)
        finally:
            await browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="qwen3:4b")
    parser.add_argument("--headless", action="store_true")
    args = parser.parse_args()
    asyncio.run(run(args.model, args.headless))
