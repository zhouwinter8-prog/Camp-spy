# Local CPU speech setup

Cooking speech uses faster-whisper 1.2.1 with the multilingual **base** model,
CPU int8, four CPU threads, Mandarin language, VAD and beam size 3. A fixed
decoder vocabulary hint requests simplified Chinese and names the cooking
domain: “厨房指令，简体中文：番茄炒蛋、紫菜蛋花汤、人数、灶台、计时、开饭时间。”
This is a model decoder hint; returned words are actual decoded segments.
There are no transcript substitutions or canned transcripts. This is a
local speech model, separate from the cooking engine's explicit command grammar.
Model installation downloads public weights; inference never sends audio to a
service and requires no credentials. Runtime never downloads missing files.

Input must be signed 16-bit little-endian mono PCM at 16000 Hz, from 0.2 to 30
seconds. Odd byte counts, unsupported rates, empty, short, overlong, silent/DC
input and empty transcripts are rejected. Inference is serialized through the
end of the model's lazy segment iterator. Audio stays in memory. Low-energy
rejection and VAD reduce silence hallucinations but do not guarantee accurate
recognition; command interpretation and revision validation remain separate.

## Dedicated WSL environment

From the repository root, enter `APPs/` and run in Ubuntu WSL (not the isolated Windows Python runtime):

```bash
cd APPs
uv venv ~/.local/share/irisview-hac/cooking-venv
uv pip install --python ~/.local/share/irisview-hac/cooking-venv/bin/python -r cooking/requirements-speech.txt
```

Explicitly provision public model weights once, where network access is available:

```bash
HF_HUB_DISABLE_IMPLICIT_TOKEN=1 ~/.local/share/irisview-hac/cooking-venv/bin/python - <<'PY'
from pathlib import Path
from faster_whisper.utils import download_model
download_model('base', output_dir=str(Path.home() / '.local/share/irisview-hac/models/faster-whisper-base'), use_auth_token=False)
PY
```

The default model directory is
`~/.local/share/irisview-hac/models/faster-whisper-base`. Set `COOKING_ASR_MODEL`
before starting the cooking service to select a complete local model directory.
It must contain `model.bin`, `config.json`, and `tokenizer.json`; retain the
model's vocabulary file as well. A missing/corrupt model or backend produces
`available: false` in `SpeechRecognizer.status()`. Correct installation and
restart the service to retry loading. CPU inference errors remain errors and
are never replaced with canned transcript text.

## Offline tests

From the repository root:

```bash
cd APPs
~/.local/share/irisview-hac/cooking-venv/bin/python -m unittest discover -s cooking/tests -p test_speech.py -v
```

These unit tests use fake backends and need neither downloaded weights nor the
optional dependency. They test validation, unavailable dependency/model state,
blank output, exception sanitization, and serialization of lazy inference.

## Installation and verification record (2026-11-07)

The following is the original bridge-branch installation record, retained as
provenance. Model files, synthetic samples and local evidence are not copied by
the move into `APPs/cooking/`; this is not new microphone or model validation.

- Ubuntu WSL: system Python 3.12.3 lacked `ensurepip`; existing `uv` created
  the dedicated environment using managed CPython 3.11.15 without system changes.
- Installed faster-whisper 1.2.1, CTranslate2 4.8.5, PyAV 18.1.0, NumPy 2.4.6,
  ONNX Runtime 1.31.1. Optional dependency wheels downloaded approximately 117 MiB.
- Direct official Hugging Face access timed out from Windows and failed in WSL.
  Bounded public model download was retried through `hf-mirror.com`, pinned to
  upstream model revision `ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66`.
  This is a third-party weight download mirror, not an inference service.
- A synthetic Mandarin sample was generated locally with Windows SAPI
  `Microsoft Huihui Desktop`: “今晚两个人，七点开饭，做番茄炒蛋和紫菜蛋花汤。”
  The source WAV is Windows Temp `cooking-copilot-synthetic-mandarin.wav`;
  ffmpeg converted it to local app-data `synthetic-mandarin.pcm` at 16 kHz mono.
  It is synthetic sample audio, **not live microphone acceptance evidence**.

### Public weight provenance

Files downloaded using Windows `curl.exe -f -sS -L --connect-timeout 15
--max-time 180 --max-filesize 160000000` from
`https://hf-mirror.com/Systran/faster-whisper-base/resolve/ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66/<filename>`
directly into the dedicated WSL model directory via `\\wsl.localhost\Ubuntu`.
No proxy settings or authentication were changed. All four files total
147,882,941 bytes. These SHA256 digests record the actual downloaded artifacts;
they are not an independent signature verification of the mirror.

| File | Bytes | SHA256 |
| --- | ---: | --- |
| config.json | 2309 | `56a6d8110d311f19c8f0471e562832c7527f146b567275bfca59fcf7c184da9a` |
| model.bin | 145217532 | `d01c3014881c9c6f3133c182f3d2887eb6ca1c789a7538c5c007196857a0a6a9` |
| tokenizer.json | 2203239 | `fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab` |
| vocabulary.txt | 459861 | `34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913` |

### Real CPU inference on synthetic samples

Inference ran with `HF_HUB_OFFLINE=1` and the actual local adapter. Without a
decoder hint the 6.5773-second meal sample returned
“今晚兩個人,7點開飯,做番茄炒蛋和子菜蛋花湯。” with load 1.203 s,
first inference 0.879 s, warm inference 0.733 s. The domain hint above improved
the same sample to “今晚两个人,7点开饭,做番茄炒蛋和紫菜蛋花汤。”
in 0.827 s. That comparison motivated retaining the hint.

A second Huihui synthetic sample “改成三个人，只有一个灶。” lasts 3.6033 s;
its actual hinted output was “改成三个人,只有一个造。” in 0.710 s. This remaining
recognition error is not corrected silently and must be handled by command
clarification or a user correction. Base CPU ASR is available; accurate live
microphone capture, environmental noise tolerance and end-to-end native audio
acceptance remain separate verification tasks.

Reproduce inference from the repository root, printing only the explicitly
synthetic transcript; this requires the original local PCM samples described above:

```bash
cd APPs
HF_HUB_OFFLINE=1 ~/.local/share/irisview-hac/cooking-venv/bin/python - <<'PY'
from pathlib import Path
from time import perf_counter
from cooking.speech import SpeechRecognizer
recognizer = SpeechRecognizer()
print(recognizer.status())
for name in ('synthetic-mandarin.pcm', 'synthetic-correction.pcm'):
    audio = (Path.home() / '.local/share/irisview-hac' / name).read_bytes()
    started = perf_counter()
    print(name, recognizer.transcribe(audio), perf_counter() - started)
PY
```
