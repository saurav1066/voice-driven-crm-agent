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
