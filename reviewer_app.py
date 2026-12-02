"""Reviewer interface for the local EspoCRM agent."""

import asyncio
import base64
import hmac
import json
import os
from collections.abc import AsyncIterator, Coroutine
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from time import perf_counter
from typing import Any
from urllib.parse import urlsplit

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from playwright.async_api import Browser, Error, Page, async_playwright
from starlette.middleware.trustedhost import TrustedHostMiddleware

from browser_audio import render_speech
from crm_browser import DEMO_URL, ContactBrowser
from text_agent import LocalModel, TextAgent
from voice_agent import FRAME_SAMPLES, TurnDetector, Utterance, VoiceSession, load_transcriber

ASSETS = Path(__file__).with_name("reviewer")
PUBLIC_ORIGIN = os.environ.get("REVIEWER_ORIGIN", "").rstrip("/")
ACCESS_CODE = os.environ.get("REVIEWER_ACCESS_CODE", "")
if bool(PUBLIC_ORIGIN) != bool(ACCESS_CODE) or (
    PUBLIC_ORIGIN and (not PUBLIC_ORIGIN.startswith("https://") or len(ACCESS_CODE) < 24)
):
    raise RuntimeError("Remote review requires an HTTPS origin and a random access code.")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    playwright = await async_playwright().start()
    try:
        browser = await playwright.chromium.launch(channel="chrome", headless=True)
        app.state.browser = browser
        try:
            yield
        finally:
            with suppress(TimeoutError):
                await asyncio.wait_for(browser.close(), timeout=3)
    finally:
        with suppress(TimeoutError):
            await asyncio.wait_for(playwright.stop(), timeout=3)


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
hosts = ["127.0.0.1", "localhost"]
if PUBLIC_ORIGIN:
    hosts.append(urlsplit(PUBLIC_ORIGIN).hostname)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts)
app.mount("/assets", StaticFiles(directory=ASSETS), name="assets")
session_lock = asyncio.Lock()
Event = dict[str, str | int]


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(ASSETS / "index.html", headers={"Cache-Control": "no-store"})


async def run_session(
    socket: WebSocket, browser: Browser, with_voice: bool, *, hold_to_talk: bool = False,
) -> None:
    outbox: asyncio.Queue[Event] = asyncio.Queue()
    page: Page | None = None
    closing = False
    frame_lock = asyncio.Lock()

    def notify(kind: str, text: str) -> None:
        outbox.put_nowait({"kind": kind, "text": text})

    async def send_frame() -> None:
        async with frame_lock:
            if closing or page is None or page.is_closed():
                return
            try:
                frame = await asyncio.wait_for(
                    page.screenshot(type="jpeg", quality=72, timeout=2_000), timeout=2.5
                )
            except (Error, TimeoutError):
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
        nonlocal page, closing
        notify("starting", "Opening Chrome")
        context = await browser.new_context(viewport={"width": 1200, "height": 820})
        page = await context.new_page()
        page.set_default_timeout(10_000)
        agent = TextAgent(
            ContactBrowser(page), LocalModel("qwen3:4b"),
            on_browser_action=lambda message: notify("executing", message),
        )
        voice: VoiceSession | None = None
        playback_acks: dict[int, asyncio.Future[bool]] = {}
        audio_id = 0
        ongoing: set[asyncio.Task[None]] = set()
        try:
            await page.goto(DEMO_URL, wait_until="domcontentloaded", timeout=12_000)
            if with_voice:
                notify("starting", "Loading local speech recognition")
            transcriber = await asyncio.to_thread(load_transcriber) if with_voice else None
            detector = TurnDetector()
            revision = 0
            tentative = False
            clipped: Utterance | None = None

            async def speak_in_browser(text: str) -> None:
                nonlocal audio_id
                owner_revision = agent.revision
                audio_id += 1
                reply_id = audio_id
                acknowledged = asyncio.get_running_loop().create_future()
                playback_acks[reply_id] = acknowledged
                played = False
                try:
                    audio = await render_speech(text)
                    outbox.put_nowait({
                        "kind": "audio", "id": reply_id, "data": base64.b64encode(audio).decode("ascii"),
                    })
                    played = await asyncio.wait_for(acknowledged, timeout=25)
                finally:
                    playback_acks.pop(reply_id, None)
                    if not played:
                        agent.abandon_turn(owner_revision)
                        if not closing:
                            outbox.put_nowait({"kind": "stop_audio", "id": reply_id})

            voice = VoiceSession(agent, transcriber, speak_in_browser if with_voice else None, notify)

            def turn_done(task: asyncio.Task[None]) -> None:
                ongoing.discard(task)
                if not task.cancelled() and task.exception():
                    notify("error", "The turn stopped before it could finish.")

            def start_turn(coro: Coroutine[Any, Any, None]) -> None:
                task = asyncio.create_task(coro)
                ongoing.add(task)
                task.add_done_callback(turn_done)

            async def receive() -> None:
                nonlocal detector, revision, tentative, clipped
                while True:
                    message = await socket.receive()
                    if message["type"] == "websocket.disconnect":
                        raise WebSocketDisconnect(message.get("code", 1000))
                    frame = message.get("bytes")
                    if frame is not None:
                        if not with_voice or clipped is not None or len(frame) != FRAME_SAMPLES * 2:
                            continue
                        was_active = bool(detector.frames)
                        turn = detector.feed(frame, perf_counter(), auto_finish=not hold_to_talk)
                        if not was_active and detector.frames:
                            revision, tentative = voice.browser_speech_started()
                        if turn is not None:
                            if hold_to_talk:
                                clipped = turn
                            else:
                                detector = TurnDetector()
                                start_turn(voice.respond(revision, turn, tentative=tentative))
                        continue
                    raw = message.get("text", "")
                    if len(raw) > 4_000:
                        continue
                    try:
                        command = json.loads(raw)
                    except ValueError:
                        continue
                    if not isinstance(command, dict):
                        continue
                    kind = command.get("kind")
                    if kind == "end":
                        return
                    if hold_to_talk and kind in ("audio_commit", "audio_cancel"):
                        turn = clipped or detector.finish()
                        detector = TurnDetector()
                        clipped = None
                        if kind == "audio_commit" and turn is not None:
                            start_turn(voice.respond(revision, turn, tentative=tentative))
                        else:
                            notify("listening", "Hold to talk")
                        continue
                    if kind == "audio_done" and type(command.get("id")) is int:
                        ack = playback_acks.get(command["id"])
                        if ack is not None and not ack.done():
                            ack.set_result(command.get("played") is True)
                        continue
                    text = command.get("text")
                    if kind == "text" and isinstance(text, str) and 0 < len(text.strip()) <= 1000:
                        start_turn(voice.respond_text(voice.speech_started(), text.strip()))

            workers = {asyncio.create_task(receive()), asyncio.create_task(voice.finished.wait())}
            ongoing.update(workers)
            notify("listening", "Listening" if with_voice else "Ready for text")
            done, _ = await asyncio.wait(workers, return_when=asyncio.FIRST_COMPLETED)
            for worker in done:
                await worker
        finally:
            closing = True
            if voice is not None:
                voice.finished.set()
                voice.speech_started()
            # Protect any save already dispatched before the browser closes.
            async with agent.browser_lock:
                pass
            remaining = tuple(ongoing)
            for task in remaining:
                task.cancel()
            await asyncio.gather(*remaining, return_exceptions=True)
            async with frame_lock:
                await asyncio.wait_for(context.close(), timeout=5)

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
    origin = PUBLIC_ORIGIN or f"http://{socket.headers.get('host')}"
    if socket.headers.get("origin") != origin:
        await socket.close(code=1008)
        return
    mode = socket.query_params.get("mode")
    if mode not in ("voice", "text"):
        await socket.close(code=1008)
        return
    await socket.accept()
    if ACCESS_CODE:
        try:
            message = await asyncio.wait_for(socket.receive(), timeout=5)
        except TimeoutError:
            await socket.close(code=1008)
            return
        if message["type"] == "websocket.disconnect":
            return
        supplied = message.get("text")
        if not isinstance(supplied, str) or not hmac.compare_digest(supplied.encode(), ACCESS_CODE.encode()):
            await socket.send_json({"kind": "error", "text": "Open the complete reviewer link."})
            await socket.close(code=1008)
            return
    if session_lock.locked():
        await socket.send_json({"kind": "error", "text": "A session is already open in another tab."})
        await socket.close()
        return
    async with session_lock:
        try:
            await run_session(
                socket, socket.app.state.browser, with_voice=mode == "voice",
                hold_to_talk=mode == "voice" and socket.query_params.get("talk") == "hold",
            )
        except WebSocketDisconnect:
            pass
        except (Error, OSError, RuntimeError) as exc:
            message = str(exc).splitlines()[0] or "Unexpected local error"
            with suppress(WebSocketDisconnect, RuntimeError):
                await socket.send_json({"kind": "error", "text": f"Session stopped · {message}"})
    with suppress(WebSocketDisconnect, RuntimeError):
        await socket.close()
