"""Local macOS microphone and spoken replies for the EspoCRM workflow."""

import argparse
import asyncio
from collections import deque
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import aclosing
from dataclasses import dataclass
from pathlib import Path
import re
import sys
from time import perf_counter

import numpy as np
import sounddevice as sd
import webrtcvad
from playwright.async_api import Error, async_playwright
from pywhispercpp.model import Model

from crm_browser import ContactBrowser
from text_agent import LocalModel, TextAgent

SAMPLE_RATE = 16_000
FRAME_MS = 30
FRAME_SAMPLES = SAMPLE_RATE * FRAME_MS // 1_000
MAX_TURN_FRAMES = 500
MIN_VOICED_RMS = 100


@dataclass(frozen=True)
class Utterance:
    pcm: bytes
    last_speech_at: float
    too_long: bool = False


class TurnDetector:
    """Collect one 16 kHz mono PCM turn with leading and trailing context."""

    def __init__(self) -> None:
        self.vad = webrtcvad.Vad(2)
        self.pre_roll: deque[bytes] = deque(maxlen=10)
        self.frames: list[bytes] = []
        self.onset = 0
        self.silence = 0
        self.voiced_frames = 0
        self.last_speech_at = 0.0

    def finish(self) -> Utterance | None:
        if self.voiced_frames < 6:
            return None
        end = len(self.frames) - max(0, self.silence - 5)
        return Utterance(b"".join(self.frames[:end]), self.last_speech_at)

    def feed(
        self, frame: bytes, captured_at: float, *, auto_finish: bool = True,
    ) -> Utterance | None:
        vad_speech = self.vad.is_speech(frame, SAMPLE_RATE)
        samples = np.frombuffer(frame, dtype="<i2").astype(np.float32)
        voiced = vad_speech and np.mean(samples * samples) >= MIN_VOICED_RMS ** 2
        if not self.frames:
            self.pre_roll.append(frame)
            self.onset = self.onset + 1 if voiced else 0
            if self.onset == 3:
                self.frames.extend(self.pre_roll)
                self.voiced_frames = self.onset
                self.last_speech_at = captured_at
            return None

        self.frames.append(frame)
        if voiced:
            self.voiced_frames += 1
            self.last_speech_at = captured_at
            self.silence = 0
        else:
            self.silence += 1
        if auto_finish and self.silence >= 20:
            if turn := self.finish():
                return turn
            self.frames.clear()
            self.pre_roll.clear()
            self.onset = 0
            self.voiced_frames = 0
        if len(self.frames) >= MAX_TURN_FRAMES:
            return Utterance(b"", self.last_speech_at, too_long=True)
        return None


async def microphone(
    on_start: Callable[[], int], device: int | None, on_ready: Callable[[], None],
) -> AsyncIterator[tuple[int, Utterance]]:
    loop = asyncio.get_running_loop()
    frames: asyncio.Queue[tuple[bytes, float] | None] = asyncio.Queue()
    detector = TurnDetector()
    revision = 0

    def capture(indata, frame_count, time_info, status):
        frame = (bytes(indata), perf_counter()) if not status and frame_count == FRAME_SAMPLES else None
        loop.call_soon_threadsafe(frames.put_nowait, frame)

    with sd.RawInputStream(
        samplerate=SAMPLE_RATE, channels=1, dtype="int16",
        blocksize=FRAME_SAMPLES, callback=capture, device=device,
    ):
        on_ready()
        while True:
            try:
                sample = await asyncio.wait_for(frames.get(), timeout=2)
            except TimeoutError:
                raise RuntimeError("The microphone stopped sending audio.") from None
            if sample is None:
                raise RuntimeError("The microphone lost audio frames. Restart the voice session.")
            was_active = bool(detector.frames)
            turn = detector.feed(*sample)
            if not was_active and detector.frames:
                revision = on_start()
            if turn is not None:
                detector = TurnDetector()
                yield revision, turn


def load_transcriber() -> Model:
    return Model(
        "base.en",
        models_dir=str(Path(__file__).resolve().parent / ".models"),
        print_progress=False,
        print_realtime=False,
        print_timestamps=False,
        redirect_whispercpp_logs_to=None,
    )


def transcribe(model: Model, pcm: bytes) -> str:
    samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32_768
    segments = model.transcribe(samples, language="en", no_context=True)
    text = " ".join(segment.text.strip() for segment in segments)
    text = re.sub(
        r"\[[^\]]*\]|\([^()]*(?:music|clicking|typing|laughter|applause|noise|silence|inaudible)[^()]*\)",
        " ", text, flags=re.IGNORECASE,
    )
    return re.sub(r"\s+", " ", text).strip()


async def speak(text: str) -> None:
    speech = re.sub(r"https://demo\.us\.espocrm\.com/\S+", "", text).strip()
    launch = asyncio.create_task(asyncio.create_subprocess_exec("/usr/bin/say", speech))
    try:
        process = await asyncio.shield(launch)
        if await process.wait():
            raise RuntimeError("macOS could not play the spoken reply.")
    except asyncio.CancelledError:
        process = await launch
        if process.returncode is None:
            try:
                process.terminate()
            except ProcessLookupError:
                pass
            await process.wait()
        raise


class VoiceSession:
    def __init__(
        self, agent: TextAgent, transcriber: Model | None,
        speaker: Callable[[str], Awaitable[None]] | None = speak,
        on_event: Callable[[str, str], None] | None = None,
    ):
        self.agent = agent
        self.transcriber = transcriber
        self.speaker = speaker
        self.on_event = on_event
        self.transcription_lock = asyncio.Lock()
        self.playback: asyncio.Task[None] | None = None
        self.finished = asyncio.Event()

    def speech_started(self) -> int:
        playing = self.playback is not None and not self.playback.done()
        revision = self.agent.begin_turn(interrupted_playback=playing)
        if playing:
            self.playback.cancel()
            self._emit("listening", "Playback interrupted · listening")
        return revision

    def browser_speech_started(self) -> tuple[int, bool]:
        # While the model is thinking, wait for words before superseding a recognized request.
        # Keep immediate interruption during playback, browser actions, or an armed Save.
        if (
            self.agent.pending is None
            and not self.agent.browser_lock.locked()
            and self.playback is None
        ):
            return self.agent.revision, True
        return self.speech_started(), False

    async def respond(self, revision: int, turn: Utterance, *, tentative: bool = False) -> None:
        if self.finished.is_set():
            return
        if turn.too_long:
            if tentative:
                return
            self.agent.abandon_turn(revision)
            await self._play(revision, "That turn was too long. Please try a shorter sentence.")
            return
        if self.transcriber is None:
            raise RuntimeError("Speech recognition is unavailable in this session.")
        async with self.transcription_lock:
            if revision != self.agent.revision:
                return
            if not tentative:
                self._emit("transcribing", "Transcribing")
            text = await asyncio.to_thread(transcribe, self.transcriber, turn.pcm)
        if revision != self.agent.revision:
            return
        if not text:
            if tentative:
                return
            self.agent.abandon_turn(revision)
            self._emit("listening", "No words recognized · try again")
            return
        if tentative:
            # This utterance began before any current readback was available to confirm.
            self.agent.abandon_turn(revision)
            revision = self.speech_started()
        if text.lower().rstrip(".!") == "end session":
            self.finished.set()
            return
        self._emit("timing", f"Speech to transcript {perf_counter() - turn.last_speech_at:.2f}s")
        await self.respond_text(revision, text)

    async def respond_text(self, revision: int, text: str) -> None:
        if self.finished.is_set() or revision != self.agent.revision:
            return
        self._emit("user", text)
        self._emit("thinking", "Thinking")
        started = perf_counter()
        reply = await self.agent.handle(text, revision=revision)
        if reply and revision == self.agent.revision:
            self._emit("timing", f"Workflow {perf_counter() - started:.2f}s")
            await self._play(revision, reply)
        elif reply and reply == self.agent.save_result:
            self._emit("result", reply)

    def _emit(self, kind: str, message: str) -> None:
        if self.on_event is not None:
            self.on_event(kind, message)
        else:
            print(f"{kind.capitalize()}: {message}", flush=True)

    async def _play(self, revision: int, reply: str) -> None:
        if revision != self.agent.revision:
            return
        kind = "result" if reply == self.agent.save_result else "agent"
        self._emit(kind, reply)
        if self.speaker is None:
            self._emit("listening", "Ready for text")
            return
        self._emit("speaking", "Speaking")
        playback = asyncio.create_task(self.speaker(reply))
        self.playback = playback
        try:
            await playback
        except asyncio.CancelledError:
            if revision == self.agent.revision:
                raise
        finally:
            if self.playback is playback:
                self.playback = None
                if revision == self.agent.revision:
                    self._emit("listening", "Listening")

    async def run(self, device: int | None) -> None:
        tasks: set[asyncio.Task[None]] = set()

        def turn_done(task: asyncio.Task[None]) -> None:
            tasks.discard(task)
            if not task.cancelled() and task.exception():
                self._emit("error", f"Voice turn failed: {task.exception()}")

        async def capture() -> None:
            stream = microphone(
                self.speech_started, device,
                lambda: self._emit("listening", "Listening"),
            )
            async with aclosing(stream):
                async for revision, turn in stream:
                    task = asyncio.create_task(self.respond(revision, turn))
                    tasks.add(task)
                    task.add_done_callback(turn_done)

        print("Listening continuously. Use headphones for interruptions.", flush=True)
        capture_task = asyncio.create_task(capture())
        exit_task = asyncio.create_task(self.finished.wait())
        try:
            await asyncio.wait((capture_task, exit_task), return_when=asyncio.FIRST_COMPLETED)
            if capture_task.done():
                await capture_task
        finally:
            self.speech_started()
            capture_task.cancel()
            exit_task.cancel()
            await asyncio.gather(capture_task, exit_task, return_exceptions=True)
            # Let a browser action already handed off to Playwright settle.
            async with self.agent.browser_lock:
                if self.agent.save_result:
                    print(self.agent.save_result, flush=True)
            remaining = tuple(tasks)
            for task in remaining:
                task.cancel()
            await asyncio.gather(*remaining, return_exceptions=True)


async def run(model: str, device: int | None) -> None:
    print("Loading local speech recognition. Use fictional details. Press Ctrl+C to end.", flush=True)
    transcriber = await asyncio.to_thread(load_transcriber)
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(channel="chrome")
        try:
            page = await browser.new_page()
            page.set_default_timeout(10_000)
            agent = TextAgent(ContactBrowser(page), LocalModel(model))
            await VoiceSession(agent, transcriber).run(device)
        finally:
            await browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="qwen3:4b")
    parser.add_argument("--device", type=int, help="Input device index from --list-devices.")
    parser.add_argument("--list-devices", action="store_true")
    args = parser.parse_args()
    if args.list_devices:
        print(sd.query_devices())
    elif sys.platform != "darwin":
        parser.error("The voice prototype uses macOS speech playback.")
    else:
        try:
            asyncio.run(run(args.model, args.device))
        except KeyboardInterrupt:
            pass
        except (OSError, sd.PortAudioError, RuntimeError, Error) as exc:
            parser.exit(1, f"Voice session stopped: {exc}\n")
