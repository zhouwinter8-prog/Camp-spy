"""Persistent local ASR worker. Raw audio stays in memory and is never logged."""
import base64
import io
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'vendor' / 'voice'))
os.environ['HF_HUB_OFFLINE'] = '1'
os.environ['HF_HUB_DISABLE_TELEMETRY'] = '1'
os.environ['HF_HUB_CACHE'] = str(ROOT / 'models' / 'cache')

def emit(value):
    print(json.dumps(value, ensure_ascii=True), flush=True)

try:
    import numpy as np
    import av
    from faster_whisper import WhisperModel
    from faster_whisper.audio import decode_audio
    model = WhisperModel(str(ROOT / 'models' / 'whisper-base'), device='cpu', compute_type='int8', cpu_threads=4, local_files_only=True)
    emit({'event': 'ready', 'model': 'Whisper base', 'local': True})
except Exception as error:
    emit({'event': 'startup-error', 'error': '本地语音模型或依赖未就绪，请运行语音安装命令。', 'kind': type(error).__name__})
    sys.exit(1)

for line in sys.stdin:
    request_id = None
    try:
        request = json.loads(line)
        request_id = request['id']
        audio_bytes = base64.b64decode(request['audio'], validate=True)
        if not 100 <= len(audio_bytes) <= 8 * 1024 * 1024:
            raise ValueError('audio_size')
        with av.open(io.BytesIO(audio_bytes)) as container:
            if not container.streams.audio:
                raise ValueError('no_audio')
            if container.duration is not None and container.duration / av.time_base > 65:
                raise ValueError('audio_duration')
        audio = decode_audio(io.BytesIO(audio_bytes), sampling_rate=16000)
        if len(audio) > 16000 * 65:
            raise ValueError('audio_duration')
        if len(audio) < 1600 or np.sqrt(np.mean(audio ** 2)) < 0.0001:
            emit({'id': request_id, 'text': '', 'duration': len(audio) / 16000, 'language': 'zh'})
            continue
        segments, info = model.transcribe(audio, language='zh', beam_size=3, vad_filter=True, condition_on_previous_text=False, no_speech_threshold=0.6)
        text = ''.join(segment.text for segment in segments).strip()
        emit({'id': request_id, 'text': text[:4000], 'duration': round(len(audio) / 16000, 2), 'language': info.language})
    except Exception as error:
        reason = str(error)
        message = '录音不能超过 60 秒。' if reason == 'audio_duration' else '无法识别这段音频，请重新录制清晰的人声。'
        emit({'id': request_id, 'error': message})
