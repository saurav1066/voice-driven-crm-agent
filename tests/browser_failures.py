"""Playwright fault checks using a local fixture and no CRM network traffic."""

import unittest

from playwright.async_api import async_playwright

from crm_browser import DEMO_URL, ContactBrowser, ContactError
from text_agent import Stage, TextAgent

FORM = """
<form>
  <input data-name="firstName" value="Sarah">
  <input data-name="lastName" value="Miller">
  <div class="field" data-name="emailAddress"><input type="email" value=""></div>
  <button type="button" data-action="save">Save</button>
</form>
<script>
  window.clicks = 0;
  document.querySelector('button').addEventListener('click', () => {
    window.clicks++;
    document.querySelector('form').insertAdjacentHTML(
      'beforeend', '<div role="alert">Could not save the contact</div>'
    );
  });
</script>
"""


class BrowserFaultTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        playwright = await self.enterAsyncContext(async_playwright())
        browser = await playwright.chromium.launch(channel="chrome", headless=True)
        self.addAsyncCleanup(browser.close)
        self.page = await browser.new_page()
        await self.page.route("**/*", self.serve_fixture)
        await self.page.goto(DEMO_URL + "#Contact/create")
        self.crm = ContactBrowser(self.page)

    async def serve_fixture(self, route):
        if route.request.is_navigation_request() and route.request.url == DEMO_URL:
            await route.fulfill(content_type="text/html", body=FORM)
        else:
            await route.abort()

    async def test_missing_save_control_is_recoverable_before_dispatch(self):
        await self.page.get_by_role("button", name="Save").evaluate("(button) => button.remove()")
        with self.assertRaisesRegex(ContactError, "Save is unavailable"):
            await self.crm.save_confirmed(await self.crm.read_draft())
        self.assertEqual(await self.page.evaluate("window.clicks"), 0)
        self.assertFalse(self.crm.save_attempted)
        await self.page.reload()
        self.assertEqual((await self.crm.read_draft()).last_name, "Miller")

    async def test_failed_save_never_reports_success_or_clicks_twice(self):
        agent = TextAgent(self.crm, None)
        agent.stage = Stage.DRAFT
        self.assertIn("confirm", await agent.handle("save it"))
        reply = await agent.handle("save it")
        self.assertIn("could not be verified", reply)
        self.assertEqual(agent.stage, Stage.UNRESOLVED)
        self.assertIn("Could not save", await self.page.get_by_role("alert").inner_text())
        self.assertEqual(await agent.handle("save it"), reply)
        self.assertEqual(await self.page.evaluate("window.clicks"), 1)


    async def test_wrong_detail_record_leaves_save_unresolved(self):
        await self.page.evaluate("""() => {
            document.querySelector('button').addEventListener('click', () => {
                location.hash = '#Contact/view/wrong-record';
                document.body.innerHTML =
                  '<div class="field" data-name="name">Another Contact</div>';
            });
        }""")
        agent = TextAgent(self.crm, None)
        agent.stage = Stage.DRAFT
        await agent.handle("save it")
        reply = await agent.handle("save it")
        self.assertIn("could not be verified", reply)
        self.assertNotIn("Verified Sarah Miller", reply)
        self.assertEqual(agent.stage, Stage.UNRESOLVED)
        self.assertEqual(await agent.handle("restart draft"), reply)
        self.assertEqual(await self.page.evaluate("window.clicks"), 1)


if __name__ == "__main__":
    unittest.main()
