"""Render local speech for playback in the reviewer's browser."""

import asyncio
from pathlib import Path
import re
from tempfile import TemporaryDirectory


async def render_speech(text: str) -> bytes:
    text = re.sub(r"https://demo\.us\.espocrm\.com/\S+", "", text).strip()
    with TemporaryDirectory(prefix="reviewer-speech-") as directory:
        output = Path(directory) / "reply.wav"
        launch = asyncio.create_task(asyncio.create_subprocess_exec(
            "/usr/bin/say", "--file-format=WAVE", "--data-format=LEI16@16000",
            "-o", str(output), text,
        ))
        try:
            process = await asyncio.shield(launch)
            if await asyncio.wait_for(process.wait(), timeout=15):
                raise RuntimeError("Could not render spoken reply.")
            return output.read_bytes()
        except (asyncio.CancelledError, TimeoutError):
            process = await launch
            if process.returncode is None:
                try:
                    process.terminate()
                except ProcessLookupError:
                    pass
                await process.wait()
            raise
