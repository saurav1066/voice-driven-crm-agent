"""Loopback-only reviewer interface for the local EspoCRM agent."""

import asyncio
import json
from contextlib import suppress
from pathlib import Path
from typing import Any

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from playwright.async_api import Error, Page, async_playwright
from sounddevice import PortAudioError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from crm_browser import DEMO_URL, ContactBrowser
from text_agent import LocalModel, TextAgent
from voice_agent import VoiceSession, load_transcriber, speak

ASSETS = Path(__file__).with_name("reviewer")
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
app.mount("/assets", StaticFiles(directory=ASSETS), name="assets")
session_lock = asyncio.Lock()
Event = dict[str, str]


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(ASSETS / "index.html", headers={"Cache-Control": "no-store"})


async def run_session(socket: WebSocket, with_voice: bool) -> None:
    outbox: asyncio.Queue[Event] = asyncio.Queue()
    page: Page | None = None

    def notify(kind: str, text: str) -> None:
        outbox.put_nowait({"kind": kind, "text": text})

    async def send_frame() -> None:
        if page is None or page.is_closed():
            return
        try:
            frame = await page.screenshot(type="jpeg", quality=72, timeout=2_000)
        except Error:
            # Navigation can temporarily replace the page being captured.
            return
        await socket.send_bytes(frame)

    async def send_events() -> None:
        while True:
            try:
                event = await asyncio.wait_for(outbox.get(), timeout=0.4)
            except TimeoutError:
                await send_frame()
                continue
            if event["kind"] == "result":
                await send_frame()
            await socket.send_json(event)
            outbox.task_done()

    async def serve() -> None:
        nonlocal page
        notify("starting", "Opening Chrome")
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(channel="chrome", headless=True)
            page = await browser.new_page(viewport={"width": 1200, "height": 820})
            page.set_default_timeout(10_000)
            agent = TextAgent(
                ContactBrowser(page), LocalModel("qwen3:4b"),
                on_browser_action=lambda message: notify("executing", message),
            )
            voice: VoiceSession | None = None
            ongoing: set[asyncio.Task[None]] = set()
            try:
                await page.goto(DEMO_URL, wait_until="domcontentloaded", timeout=12_000)
                if with_voice:
                    notify("starting", "Loading local speech recognition")
                transcriber = await asyncio.to_thread(load_transcriber) if with_voice else None
                voice = VoiceSession(agent, transcriber, speak if with_voice else None, notify)

                def turn_done(task: asyncio.Task[None]) -> None:
                    ongoing.discard(task)
                    if not task.cancelled() and task.exception():
                        notify("error", "The text turn stopped before it could finish.")

                async def receive() -> None:
                    while True:
                        raw = await socket.receive_text()
                        if len(raw) > 4_000:
                            continue
                        try:
                            command: Any = json.loads(raw)
                        except ValueError:
                            continue
                        if not isinstance(command, dict):
                            continue
                        kind = command.get("kind")
                        if kind == "end":
                            return
                        text = command.get("text")
                        if kind == "text" and isinstance(text, str) and 0 < len(text.strip()) <= 1000:
                            revision = voice.speech_started()
                            task = asyncio.create_task(voice.respond_text(revision, text.strip()))
                            ongoing.add(task)
                            task.add_done_callback(turn_done)

                incoming = asyncio.create_task(receive())
                workers = {incoming}
                if with_voice:
                    workers.add(asyncio.create_task(voice.run(None)))
                ongoing.update(workers)
                if not with_voice:
                    notify("listening", "Ready for text")
                done, _ = await asyncio.wait(workers, return_when=asyncio.FIRST_COMPLETED)
                for worker in done:
                    await worker
            finally:
                if voice is not None:
                    voice.speech_started()
                # Protect any save already dispatched before the browser closes.
                async with agent.browser_lock:
                    pass
                remaining = tuple(ongoing)
                for task in remaining:
                    task.cancel()
                await asyncio.gather(*remaining, return_exceptions=True)
                await browser.close()

    sender = asyncio.create_task(send_events())
    session = asyncio.create_task(serve())
    try:
        done, _ = await asyncio.wait((sender, session), return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            await task
        await asyncio.wait_for(outbox.join(), timeout=3)
        await socket.send_json({"kind": "ended", "text": "Session ended"})
    finally:
        for task in (sender, session):
            task.cancel()
        await asyncio.gather(sender, session, return_exceptions=True)


@app.websocket("/session")
async def reviewer_session(socket: WebSocket) -> None:
    # The app is served on loopback. Reject other sites connecting to its control socket.
    if socket.headers.get("origin") != f"http://{socket.headers.get('host')}":
        await socket.close(code=1008)
        return
    mode = socket.query_params.get("mode")
    if mode not in ("voice", "text"):
        await socket.close(code=1008)
        return
    await socket.accept()
    if session_lock.locked():
        await socket.send_json({"kind": "error", "text": "A session is already open in another tab."})
        await socket.close()
        return
    async with session_lock:
        try:
            await run_session(socket, with_voice=mode == "voice")
        except WebSocketDisconnect:
            pass
        except (Error, OSError, RuntimeError, PortAudioError) as exc:
            message = str(exc).splitlines()[0] or "Unexpected local error"
            with suppress(WebSocketDisconnect, RuntimeError):
                await socket.send_json({"kind": "error", "text": f"Session stopped · {message}"})
    with suppress(WebSocketDisconnect, RuntimeError):
        await socket.close()
