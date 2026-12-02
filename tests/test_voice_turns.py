import unittest
from importlib.util import find_spec
from types import SimpleNamespace
from unittest.mock import Mock

if find_spec("pywhispercpp") and find_spec("sounddevice") and find_spec("webrtcvad"):
    from voice_agent import FRAME_SAMPLES, MAX_TURN_FRAMES, TurnDetector, transcribe
else:
    TurnDetector = None


@unittest.skipIf(TurnDetector is None, "Install requirements-voice.txt to test voice turns.")
class VoiceTurnTests(unittest.TestCase):
    def setUp(self):
        self.detector = TurnDetector()
        self.detector.vad = Mock()
        self.detector.vad.is_speech.side_effect = lambda frame, rate: any(frame)
        self.silence = bytes(FRAME_SAMPLES * 2)
        self.speech = b"\xf4\x01" * FRAME_SAMPLES

    def test_turn_keeps_preroll_and_waits_for_trailing_silence(self):
        for index in range(5):
            self.assertIsNone(self.detector.feed(self.silence, index))
        for index in range(5, 11):
            self.assertIsNone(self.detector.feed(self.speech, index))
        for index in range(11, 30):
            self.assertIsNone(self.detector.feed(self.silence, index))
        turn = self.detector.feed(self.silence, 30)
        self.assertEqual(turn.pcm, self.silence * 5 + self.speech * 6 + self.silence * 5)
        self.assertEqual(turn.last_speech_at, 10)

    def test_manual_turn_waits_for_release_through_a_pause(self):
        for index in range(7):
            self.assertIsNone(self.detector.feed(self.speech, index, auto_finish=False))
        for index in range(7, 37):
            self.assertIsNone(self.detector.feed(self.silence, index, auto_finish=False))
        for index in range(37, 45):
            self.assertIsNone(self.detector.feed(self.speech, index, auto_finish=False))
        turn = self.detector.finish()
        self.assertEqual(turn.pcm, self.speech * 7 + self.silence * 30 + self.speech * 8)
        self.assertEqual(turn.last_speech_at, 44)

    def test_isolated_noise_does_not_open_a_turn(self):
        for index in range(40):
            frame = self.speech if index % 3 != 2 else self.silence
            self.assertIsNone(self.detector.feed(frame, index))
        self.assertFalse(self.detector.frames)

    def test_a_clipped_utterance_has_no_pcm_to_interpret(self):
        for index in range(MAX_TURN_FRAMES - 1):
            self.assertIsNone(self.detector.feed(self.speech, index))
        turn = self.detector.feed(self.speech, MAX_TURN_FRAMES - 1)
        self.assertTrue(turn.too_long)
        self.assertEqual(turn.pcm, b"")

    def test_noise_marker_is_not_submitted_as_a_turn(self):
        model = Mock()
        model.transcribe.return_value = [SimpleNamespace(text=" [BLANK_AUDIO]")]
        self.assertEqual(transcribe(model, self.silence), "")
        model.transcribe.return_value = [
            SimpleNamespace(text="(upbeat music) (keyboard clicking)")
        ]
        self.assertEqual(transcribe(model, self.silence), "")


@unittest.skipIf(TurnDetector is None, "Install requirements-voice.txt to test playback.")
class VoiceInterruptionTests(unittest.IsolatedAsyncioTestCase):
    async def test_speech_start_cancels_playback_and_disarms_readback(self):
        import asyncio
        from test_text_agent import DraftBrowser, ScriptedModel
        from text_agent import TextAgent, Turn
        from voice_agent import VoiceSession

        started, stopped = asyncio.Event(), asyncio.Event()

        async def speaker(text):
            started.set()
            try:
                await asyncio.Future()
            finally:
                stopped.set()

        browser = DraftBrowser()
        agent = TextAgent(browser, ScriptedModel(Turn("update", {"last_name": "Miller"})))
        voice = VoiceSession(agent, Mock(), speaker)
        confirmation = await agent.handle("new contact")
        playback = asyncio.create_task(voice._play(agent.revision, confirmation))
        await started.wait()
        revision = voice.speech_started()
        await asyncio.wait_for(stopped.wait(), 1)
        await playback
        self.assertIn("confirm", await agent.handle("save it", revision=revision))
        self.assertEqual(browser.saves, [])

    async def test_blank_browser_audio_preserves_the_initial_request(self):
        from unittest.mock import patch
        from test_text_agent import DraftBrowser, ScriptedModel
        from text_agent import Stage, TextAgent
        from voice_agent import Utterance, VoiceSession

        agent = TextAgent(DraftBrowser(), ScriptedModel())
        voice = VoiceSession(agent, Mock(), speaker=None)
        accepted = agent.begin_turn()
        revision, tentative = voice.browser_speech_started()
        self.assertTrue(tentative)
        with patch("voice_agent.transcribe", return_value=""):
            await voice.respond(revision, Utterance(b"", 0), tentative=tentative)
        self.assertEqual(agent.revision, accepted)
        self.assertIn("last name", await agent.handle("Help me create a contact.", revision=accepted))
        self.assertEqual(agent.stage, Stage.DRAFT)
        self.assertTrue(voice.browser_speech_started()[1])
        async with agent.browser_lock:
            self.assertFalse(voice.browser_speech_started()[1])


    async def test_blank_browser_audio_preserves_a_name_that_is_being_routed(self):
        import asyncio
        from unittest.mock import patch
        from test_text_agent import DraftBrowser
        from text_agent import TextAgent, Turn
        from voice_agent import Utterance, VoiceSession

        started, release = asyncio.Event(), asyncio.Event()

        class NameModel:
            async def route(self, text, observed):
                started.set()
                await release.wait()
                return Turn("update", {"first_name": "John", "last_name": "Smith"})

        browser = DraftBrowser()
        agent = TextAgent(browser, NameModel())
        voice = VoiceSession(agent, Mock(), speaker=None)
        await agent.handle("Help me create a contact.")
        processing = asyncio.create_task(agent.handle("John Smith"))
        await started.wait()
        revision, tentative = voice.browser_speech_started()
        self.assertTrue(tentative)
        with patch("voice_agent.transcribe", return_value=""):
            await voice.respond(revision, Utterance(b"", 0), tentative=tentative)
        release.set()
        self.assertIn("John Smith", await processing)
        self.assertEqual(browser.contact.last_name, "Smith")
        self.assertFalse(voice.browser_speech_started()[1])
