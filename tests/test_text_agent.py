import asyncio
import json
import unittest
from dataclasses import replace
from io import BytesIO
from unittest.mock import Mock

from crm_browser import Contact, ContactError, SavedContact, SaveUnresolved
from text_agent import LocalModel, Stage, TextAgent, Turn


class DraftBrowser:
    def __init__(self):
        self.contact = Contact("", "", "")
        self.saves = []
        self.save_error = None

    async def open_draft(self, *, check_current=None):
        pass

    async def update_draft(self, *, check_current=None, **fields):
        self.contact = replace(self.contact, **fields)
        return self.contact

    async def read_draft(self):
        return self.contact

    async def validate_draft(self):
        if not self.contact.last_name:
            raise ContactError("Enter a last name before saving.")
        return self.contact

    async def save_confirmed(self, confirmed, *, check_current=None):
        if self.contact != confirmed:
            raise ContactError("The draft changed.")
        self.saves.append(confirmed)
        if self.save_error:
            raise self.save_error
        return SavedContact("example", "https://example.com/record", confirmed)


class ScriptedModel:
    def __init__(self, *turns):
        self.turns = iter(turns)

    async def route(self, text, observed):
        return next(self.turns)


class TextAgentTests(unittest.IsolatedAsyncioTestCase):
    async def test_out_of_order_correction_question_and_confirm(self):
        browser = DraftBrowser()
        agent = TextAgent(browser, ScriptedModel(
            Turn("update", {"email": "sarah@example.com"}),
            Turn("update", {"first_name": "Sarah", "last_name": "Smith"}),
            Turn("update", {"last_name": "Miller"}),
            Turn("question", {}),
        ))
        self.assertIn("last name", await agent.handle("email first"))
        self.assertIn("Sarah Smith", await agent.handle("name"))
        self.assertIn("Sarah Miller", await agent.handle("correction"))
        self.assertIn("email can be left blank", await agent.handle("question"))
        self.assertEqual(browser.saves, [])
        self.assertIn("Verified Sarah Miller", await agent.handle("save it"))
        await agent.handle("save it")
        self.assertEqual(browser.saves, [Contact("Sarah", "Miller", "sarah@example.com")])

    async def test_cancel_requires_new_confirmation(self):
        browser = DraftBrowser()
        agent = TextAgent(browser, ScriptedModel(Turn("update", {"last_name": "Miller"})))
        await agent.handle("last name")
        await agent.handle("don't save yet")
        self.assertIn("confirm", await agent.handle("save it"))
        self.assertEqual(browser.saves, [])
        await agent.handle("don't save yet")
        self.assertIn("confirm", await agent.handle("Show me the draft again."))
        self.assertEqual(browser.saves, [])

    async def test_model_cannot_dispatch_save(self):
        browser = DraftBrowser()
        agent = TextAgent(browser, ScriptedModel(
            Turn("update", {"last_name": "Miller"}), Turn("review", {})
        ))
        await agent.handle("last name")
        await agent.handle("go ahead if you think it's ready")
        self.assertEqual(browser.saves, [])

    async def test_changed_browser_snapshot_blocks_save(self):
        browser = DraftBrowser()
        agent = TextAgent(browser, ScriptedModel(Turn("update", {"last_name": "Miller"})))
        await agent.handle("last name")
        browser.contact = Contact("", "Manual change", "")
        self.assertIn("draft changed", await agent.handle("save it"))
        self.assertEqual(browser.saves, [])

    async def test_explicit_email_updates_and_requires_a_fresh_confirmation(self):
        browser = DraftBrowser()
        agent = TextAgent(browser, ScriptedModel(Turn("update", {"last_name": "Smith"})))
        await agent.handle("John Smith")
        reply = await agent.handle("The email is john.smith@example.com.")
        self.assertIn("john.smith@example.com", reply)
        self.assertEqual(agent.pending.email, "john.smith@example.com")
        self.assertEqual(browser.saves, [])

    async def test_restart_recovers_from_missing_form(self):
        class LostForm(DraftBrowser):
            available = True

            async def read_draft(self):
                if not self.available:
                    raise AssertionError("Draft route no longer matches.")
                return await super().read_draft()

            async def open_draft(self, *, check_current=None):
                self.available = True
                self.contact = Contact("", "", "")

        browser = LostForm()
        agent = TextAgent(browser, ScriptedModel(Turn("update", {"last_name": "Miller"})))
        await agent.handle("initial last name")
        browser.available = False
        self.assertIn("restart draft", await agent.handle("what goes here?"))
        self.assertIn("last name", await agent.handle("restart draft"))
        self.assertIsNone(agent.pending)
        self.assertEqual(agent.stage, Stage.DRAFT)

    async def test_unresolved_save_blocks_followup_submission(self):
        browser = DraftBrowser()
        browser.save_error = SaveUnresolved("Save could not be verified.")
        agent = TextAgent(browser, ScriptedModel(Turn("update", {"last_name": "Miller"})))
        await agent.handle("last name")
        self.assertIn("could not be verified", await agent.handle("save it"))
        self.assertEqual(agent.stage, Stage.UNRESOLVED)
        await agent.handle("save it")
        self.assertIn("could not be verified", await agent.handle("restart draft"))
        self.assertEqual(len(browser.saves), 1)


class LocalModelTests(unittest.TestCase):
    def test_tool_arguments_are_checked_before_routing(self):
        model = LocalModel("example")
        model.opener = Mock()
        for arguments, expected in (
            ({"operation": "update", "last_name": "Miller"}, Turn("update", {"last_name": "Miller"})),
            ({"operation": "update", "last_name": 123}, Turn("clarify", {})),
            ({"operation": "save"}, Turn("clarify", {})),
            ({"operation": "update", "url": "https://example.com"}, Turn("clarify", {})),
            ({"operation": "open", "last_name": "Miller"}, Turn("clarify", {})),
        ):
            with self.subTest(arguments=arguments):
                payload = {"message": {"tool_calls": [{
                    "function": {"name": "contact_turn", "arguments": arguments}
                }]}}
                model.opener.open.return_value = BytesIO(json.dumps(payload).encode())
                self.assertEqual(model._route("test text", None), expected)


class InterruptedAgentTests(unittest.IsolatedAsyncioTestCase):
    async def test_late_model_result_cannot_overwrite_latest_draft(self):
        started, release = asyncio.Event(), asyncio.Event()

        class Model:
            async def route(self, text, observed):
                if text == "old":
                    started.set()
                    await release.wait()
                return Turn("update", {"last_name": "Smith" if text == "old" else "Miller"})

        browser = DraftBrowser()
        agent = TextAgent(browser, Model())
        stale = asyncio.create_task(agent.handle("old"))
        await started.wait()
        self.assertIn("Miller", await agent.handle("current"))
        release.set()
        self.assertEqual(await stale, "")
        self.assertEqual(browser.contact.last_name, "Miller")

    async def test_inflight_fill_settles_before_correction_reads_browser(self):
        started, release = asyncio.Event(), asyncio.Event()

        class SlowBrowser(DraftBrowser):
            async def update_draft(self, *, check_current=None, **fields):
                if fields.get("last_name") == "Smith":
                    started.set()
                    await release.wait()
                return await super().update_draft(**fields)

        browser = SlowBrowser()
        agent = TextAgent(browser, ScriptedModel(
            Turn("update", {"last_name": "Smith"}), Turn("update", {"last_name": "Miller"})
        ))
        stale = asyncio.create_task(agent.handle("initial value"))
        await started.wait()
        correction = asyncio.create_task(agent.handle("correction"))
        await asyncio.sleep(0)
        self.assertFalse(correction.done())
        release.set()
        self.assertEqual(await stale, "")
        self.assertIn("Miller", await correction)
        self.assertEqual(agent.observed.last_name, "Miller")

    async def test_a_superseded_correction_disarms_old_readback(self):
        browser = DraftBrowser()
        agent = TextAgent(browser, ScriptedModel(Turn("update", {"last_name": "Smith"})))
        await agent.handle("initial value")
        correction = agent.begin_turn()
        current = agent.begin_turn()
        self.assertEqual(await agent.handle("correction", revision=correction), "")
        self.assertIn("confirm", await agent.handle("save it", revision=current))
        self.assertEqual(browser.saves, [])

    async def test_interrupt_before_dispatch_discards_save(self):
        started, release = asyncio.Event(), asyncio.Event()

        class SlowBrowser(DraftBrowser):
            async def save_confirmed(self, confirmed, *, check_current=None):
                started.set()
                await release.wait()
                check_current()
                return await super().save_confirmed(confirmed)

        browser = SlowBrowser()
        agent = TextAgent(browser, ScriptedModel(Turn("update", {"last_name": "Miller"})))
        await agent.handle("initial value")
        saving = asyncio.create_task(agent.handle("save it"))
        await started.wait()
        stopping = asyncio.create_task(agent.handle("stop"))
        await asyncio.sleep(0)
        release.set()
        self.assertEqual(await saving, "")
        self.assertIn("cancelled", await stopping)
        self.assertEqual(browser.saves, [])

    async def test_interrupt_after_dispatch_reports_verified_record_once(self):
        dispatched, release = asyncio.Event(), asyncio.Event()

        class SlowBrowser(DraftBrowser):
            async def save_confirmed(self, confirmed, *, check_current=None):
                check_current()
                result = await super().save_confirmed(confirmed)
                dispatched.set()
                await release.wait()
                return result

        browser = SlowBrowser()
        agent = TextAgent(browser, ScriptedModel(Turn("update", {"last_name": "Miller"})))
        await agent.handle("initial value")
        saving = asyncio.create_task(agent.handle("save it"))
        await dispatched.wait()
        stopping = asyncio.create_task(agent.handle("stop"))
        await asyncio.sleep(0)
        release.set()
        self.assertIn("Verified Miller", await saving)
        self.assertIn("Verified Miller", await stopping)
        self.assertEqual(len(browser.saves), 1)
