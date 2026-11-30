"""Adapter contract tests: no speech dependencies or network access required."""
import math
import struct
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import patch

from cooking.speech import SpeechRecognizer


def voiced():
    return b"".join(struct.pack("<h", int(5000 * math.sin(i / 8))) for i in range(8000))


class SpeechTests(unittest.TestCase):
    def recognizer(self, model):
        with patch.object(SpeechRecognizer, "_load_model", return_value=model):
            return SpeechRecognizer()

    def test_missing_model_is_unavailable_and_never_downloads(self):
        recognizer = SpeechRecognizer(model_path="missing-local-model-for-test")
        self.assertFalse(recognizer.status()["available"])
        with self.assertRaises(RuntimeError):
            recognizer.transcribe(voiced())

    def test_dependency_and_model_load_failures_report_unavailable(self):
        for error in (ImportError("missing backend"), RuntimeError("bad model"),
                      AttributeError("incompatible backend")):
            with patch.object(SpeechRecognizer, "_load_model", side_effect=error):
                recognizer = SpeechRecognizer()
            self.assertFalse(recognizer.status()["available"])
            with self.assertRaises(RuntimeError):
                recognizer.transcribe(voiced())

    def test_malformed_empty_short_long_and_wrong_rate(self):
        recognizer = self.recognizer(SimpleNamespace())
        for data in (b"", b"x", b"\x01\x00" * 20, b"\x01\x00" * 480001, "audio", None):
            with self.subTest(data_type=type(data).__name__, length=len(data) if data is not None else 0):
                with self.assertRaises(ValueError):
                    recognizer.transcribe(data)
        for rate in (8000, 48000, "16000", True, 16000.0):
            with self.assertRaises(ValueError):
                recognizer.transcribe(voiced(), rate)

    def test_silence_and_dc_offset_never_reach_model(self):
        recognizer = self.recognizer(SimpleNamespace())
        for data in (b"\x00\x00" * 16000, b"\x10\x00" * 16000):
            with self.assertRaises(ValueError):
                recognizer.transcribe(data)

    def test_transcript_uses_wave_and_mandarin_local_settings(self):
        seen = {}
        def transcribe(audio, **kwargs):
            seen.update(kwargs)
            self.assertEqual(audio.read(4), b"RIFF")
            return iter([SimpleNamespace(text=" 今晚两个人 "), SimpleNamespace(text="七点开饭")]), None
        recognizer = self.recognizer(SimpleNamespace(transcribe=transcribe))
        self.assertEqual(recognizer.transcribe(voiced()), "今晚两个人 七点开饭")
        self.assertEqual(seen["language"], "zh")
        self.assertIn("简体中文", seen["initial_prompt"])
        self.assertIn("紫菜蛋花汤", seen["initial_prompt"])
        self.assertTrue(seen["vad_filter"])
        self.assertFalse(seen["condition_on_previous_text"])

    def test_blank_or_non_speech_is_not_success(self):
        for text in ("", "   ", "。……", "[BLANK_AUDIO]"):
            model = SimpleNamespace(transcribe=lambda *a, **k: (iter([SimpleNamespace(text=text)]), None))
            with self.assertRaises(ValueError):
                self.recognizer(model).transcribe(voiced())

    def test_backend_failure_is_sanitized(self):
        def fail(*args, **kwargs):
            raise RuntimeError("private audio or path details")
        recognizer = self.recognizer(SimpleNamespace(transcribe=fail))
        with self.assertRaisesRegex(RuntimeError, "Local speech inference failed") as caught:
            recognizer.transcribe(voiced())
        self.assertNotIn("private", str(caught.exception))

    def test_lazy_segment_inference_is_serialized(self):
        lock = threading.Lock()
        counters = {"active": 0, "peak": 0}
        def segments():
            with lock:
                counters["active"] += 1
                counters["peak"] = max(counters["peak"], counters["active"])
            time.sleep(0.02)
            yield SimpleNamespace(text="两个人")
            with lock:
                counters["active"] -= 1
        model = SimpleNamespace(transcribe=lambda *a, **k: (segments(), None))
        recognizer = self.recognizer(model)
        with ThreadPoolExecutor(max_workers=3) as pool:
            self.assertEqual(list(pool.map(recognizer.transcribe, [voiced()] * 3)), ["两个人"] * 3)
        self.assertEqual(counters["peak"], 1)


if __name__ == "__main__":
    unittest.main()
