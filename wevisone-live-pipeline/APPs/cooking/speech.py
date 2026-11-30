"""Offline Mandarin CPU ASR. Model provisioning is an explicit, separate action.

Input is signed 16-bit little-endian mono PCM at 16 kHz, 0.2 to 30 seconds.
No user audio is logged, written to disk, or sent to a remote service.
"""
from array import array
import io
import math
import os
from pathlib import Path
import sys
import threading
import wave


class SpeechRecognizer:
    SAMPLE_RATE = 16000
    MAX_SECONDS = 30

    def __init__(self, model_path=None):
        self._lock = threading.Lock()
        self._model_path = Path(model_path or os.environ.get("COOKING_ASR_MODEL") or
                                Path.home() / ".local/share/irisview-hac/models/faster-whisper-base")
        self._model = None
        self._reason = "Local speech model is unavailable; see APPs/cooking/SPEECH-SETUP.md."
        try:
            self._model = self._load_model()
            self._reason = None
        except Exception:
            # Do not expose exception text: libraries can include local paths or URLs.
            pass

    def _load_model(self):
        # Requiring a complete directory prevents tokenizer or model fallback downloads.
        required = ("model.bin", "config.json", "tokenizer.json")
        if not all((self._model_path / name).is_file() for name in required):
            raise FileNotFoundError("Local model files are incomplete")
        from faster_whisper import WhisperModel
        return WhisperModel(str(self._model_path), device="cpu", compute_type="int8",
                            cpu_threads=4, num_workers=1, local_files_only=True)

    def status(self):
        return {"available": self._model is not None, "adapter": "faster-whisper",
                "model": self._model_path.name, "device": "cpu", "compute_type": "int8",
                "sample_rate": self.SAMPLE_RATE, "max_audio_seconds": self.MAX_SECONDS,
                "reason": self._reason}

    def transcribe(self, pcm_bytes, sample_rate=16000):
        if type(sample_rate) is not int or sample_rate != self.SAMPLE_RATE:
            raise ValueError("Audio must be mono PCM at 16000 Hz.")
        if not isinstance(pcm_bytes, bytes) or len(pcm_bytes) % 2:
            raise ValueError("Audio must contain signed 16-bit little-endian PCM bytes.")
        if not 6400 <= len(pcm_bytes) <= self.SAMPLE_RATE * self.MAX_SECONDS * 2:
            raise ValueError("Audio must last between 0.2 and 30 seconds.")
        samples = array("h")
        samples.frombytes(pcm_bytes)
        if sys.byteorder != "little":
            samples.byteswap()
        mean = sum(samples) / len(samples)
        ac_rms = math.sqrt(sum((sample - mean) ** 2 for sample in samples) / len(samples))
        if ac_rms < 50:
            raise ValueError("Audio is silent or too quiet; please speak again.")
        if self._model is None:
            raise RuntimeError(self._reason)
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(sample_rate)
            wav.writeframes(pcm_bytes)
        buffer.seek(0)
        # faster-whisper returns a lazy iterator: keep the lock through iteration.
        with self._lock:
            try:
                segments, _ = self._model.transcribe(
                    buffer, language="zh", task="transcribe", beam_size=3,
                    initial_prompt="厨房指令，简体中文：番茄炒蛋、紫菜蛋花汤、人数、灶台、计时、开饭时间。",
                    vad_filter=True, condition_on_previous_text=False,
                    temperature=0, no_speech_threshold=0.6, log_prob_threshold=-1.0)
                transcript = " ".join(segment.text.strip() for segment in segments).strip()
            except Exception:
                raise RuntimeError("Local speech inference failed; please retry.") from None
        if (not any(char.isalnum() for char in transcript) or
                transcript.upper() in ("[BLANK_AUDIO]", "[SILENCE]", "[NO_SPEECH]")):
            raise ValueError("No speech was recognized; please speak again.")
        return transcript
