"""Independent CPU-only SenseVoice service. No vision worker imports."""
import time
from pathlib import Path
import modal
from assistant.config import CONFIG, ROOT
from assistant.input.asr_client import validate_pcm

CFG = CONFIG['asr']
MODEL_DIR = Path('/models') / CFG['model_name']
volume = modal.Volume.from_name(CFG['volume_name'], create_if_missing=True)
image = (modal.Image.debian_slim(python_version='3.12')
         .apt_install('ffmpeg', 'espeak-ng')
         .pip_install('sherpa-onnx==1.12.40', 'numpy==2.2.6', 'edge-tts==7.2.7', 'psutil==7.2.2', 'gTTS==2.5.4')
         .add_local_dir(str(ROOT / 'assistant'), '/opt/assistant', copy=True, ignore=['**/__pycache__/**', '**/*.pyc'])
         .add_local_file(str(ROOT / 'config.yaml'), '/opt/config.yaml', copy=True)
         .env({'PYTHONPATH': '/opt'}))
app = modal.App(CFG['app_name'], include_source=False)

@app.cls(image=image, cpu=CFG['cpu'], memory=CFG['memory_mb'],
         min_containers=0, max_containers=1, scaledown_window=min(CFG['scaledown_s'], 60),
         timeout=600, retries=0, volumes={'/models': volume})
class ASR:
    @modal.enter()
    def load(self):
        import hashlib
        import tarfile
        import urllib.request
        import sherpa_onnx
        self.started_at = time.time()
        if not (MODEL_DIR / 'model.int8.onnx').exists():
            archive = Path('/models/model.tar.bz2')
            url = ('https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/'
                   + CFG['model_name'] + '.tar.bz2')
            urllib.request.urlretrieve(url, archive)
            with archive.open("rb") as src:
                digest = hashlib.file_digest(src, "sha256").hexdigest()
            if digest != "7d1efa2138a65b0b488df37f8b89e3d91a60676e416f515b952358d83dfd347e":
                archive.unlink()
                raise RuntimeError("ASR model archive checksum mismatch")
            with tarfile.open(archive) as tar:
                tar.extractall('/models', filter='data')
            archive.unlink()
            volume.commit()
        self.recognizer = sherpa_onnx.OfflineRecognizer.from_sense_voice(
            model=str(MODEL_DIR / 'model.int8.onnx'), tokens=str(MODEL_DIR / 'tokens.txt'),
            num_threads=CFG['num_threads'], use_itn=True, language='zh', provider='cpu')
        self.load_ms = (time.time() - self.started_at) * 1000

    @modal.method()
    def transcribe(self, pcm: bytes, sample_rate=16000):
        error = validate_pcm(pcm, sample_rate)
        duration = len(pcm) / 32000 if isinstance(pcm, bytes) else 0
        if error:
            return dict(text='', audio_s=duration, infer_ms=0, error=error)
        import numpy as np
        start = time.perf_counter()
        try:
            stream = self.recognizer.create_stream()
            stream.accept_waveform(sample_rate, np.frombuffer(pcm, dtype='<i2').astype(np.float32) / 32768)
            self.recognizer.decode_stream(stream)
            return dict(text=stream.result.text, audio_s=duration,
                        infer_ms=(time.perf_counter()-start)*1000, error=None)
        except Exception:
            return dict(text='', audio_s=duration, infer_ms=(time.perf_counter()-start)*1000,
                        error='asr-inference-failed')

    @modal.method()
    def diagnostics(self):
        import psutil
        return dict(model_bytes=(MODEL_DIR/'model.int8.onnx').stat().st_size,
                    rss_bytes=psutil.Process().memory_info().rss, load_ms=self.load_ms,
                    started_at=self.started_at, observed_at=time.time())

    @modal.method()
    def fixtures(self):
        """Synthesize and convert only in this CPU container; cache audio in Volume."""
        import asyncio
        import subprocess
        import numpy as np
        import edge_tts
        fixture_dir = Path('/models/fixtures-v1')
        fixture_dir.mkdir(exist_ok=True)
        commands = ['找奶茶和厕所', '不要奶茶了，找咖啡', '先找厕所', '不对，是奶茶',
                    '只停咖啡', '全部清空', '帮我找一家吃饭的地方', '刚才看到什么']
        rows = []
        for i, text in enumerate(commands):
            mp3 = fixture_dir / f'{i}.mp3'
            if not mp3.exists() or mp3.stat().st_size == 0:
                # Edge's public service may reject cloud IPs (HTTP 403).
                # Google Translate TTS is an independent free synthesis fallback.
                try:
                    asyncio.run(edge_tts.Communicate(text, 'zh-CN-XiaoxiaoNeural', rate='-15%').save(str(mp3)))
                    (fixture_dir / f'{i}.source').write_text('edge-tts XiaoxiaoNeural rate=-15%')
                except Exception:
                    from gtts import gTTS
                    gTTS(text, lang='zh-CN', timeout=15).save(str(mp3))
                    (fixture_dir / f'{i}.source').write_text('gTTS zh-CN')
            pcm = subprocess.check_output(['ffmpeg','-v','error','-i',str(mp3),'-ar','16000','-ac','1','-f','s16le','-'])
            rows.append(dict(id=f'command-{i}', expected=text, group='clean', tts=(fixture_dir / f'{i}.source').read_text(), pcm=pcm))
        for i in (0, 1):
            x = np.frombuffer(rows[i]['pcm'], dtype='<i2').astype(np.float64)
            noise = np.random.default_rng(2026+i).normal(size=x.size)
            noise *= np.sqrt(np.mean(x*x) / (10 * np.mean(noise*noise)))
            noisy = np.clip(np.rint(x+noise), -32768, 32767).astype('<i2').tobytes()
            rows.append(dict(id=f'noise-{i}', expected=commands[i], group='noise-10db', pcm=noisy))
        # Official Chinese fixture's transcript from the model's test_wavs/zh.wav.
        for wav in sorted((MODEL_DIR/'test_wavs').glob('*.wav')):
            pcm = subprocess.check_output(['ffmpeg','-v','error','-i',str(wav),'-ar','16000','-ac','1','-f','s16le','-'])
            rows.append(dict(id='official-'+wav.stem, expected=None, group='official', pcm=pcm))
        volume.commit()
        return rows
