"""Bounded async Modal RPC, with a synchronous adapter for bridge callers."""
import asyncio
import time
import json
import urllib.request
from assistant.config import CONFIG


def validate_pcm(pcm, sample_rate=16000):
    cfg = CONFIG['asr']
    if type(sample_rate) is not int or sample_rate != cfg['sample_rate']:
        return 'asr-invalid-sample-rate'
    if not isinstance(pcm, bytes) or len(pcm) % 2:
        return 'asr-invalid-pcm'
    if not pcm:
        return 'asr-empty-audio'
    duration = len(pcm) / (2 * sample_rate)
    if duration < cfg['min_audio_s']:
        return 'asr-audio-too-short'
    if duration > cfg['max_audio_s']:
        return 'asr-audio-too-long'
    return None


class ASRClient:
    def __init__(self, timeout_s=None, remote=None):
        self.timeout_s = CONFIG['asr']['timeout_s'] if timeout_s is None else timeout_s
        if self.timeout_s <= 0:
            raise ValueError('timeout_s must be positive')
        self.remote = remote

    async def transcribe_async(self, pcm, sample_rate=16000):
        start = time.perf_counter()
        result = dict(text='', audio_s=0, infer_ms=0, error=validate_pcm(pcm, sample_rate))
        if isinstance(pcm, bytes) and sample_rate == 16000:
            result['audio_s'] = len(pcm) / 32000
        if not result['error']:
            async def invoke():
                remote = self.remote
                if remote is None:
                    if CONFIG['asr'].get('backend', 'modal') == 'local':
                        def local():
                            req = urllib.request.Request(CONFIG['asr']['local_url'].rstrip('/') + '/transcribe', data=pcm,
                                headers={'Content-Type': 'application/octet-stream', 'X-Sample-Rate': str(sample_rate)})
                            with urllib.request.urlopen(req, timeout=self.timeout_s) as response:
                                return json.load(response)
                        return await asyncio.to_thread(local)
                    if CONFIG['asr'].get('backend', 'modal') != 'modal':
                        raise ValueError('unsupported ASR backend')
                    import modal
                    remote = modal.Cls.from_name(CONFIG['asr']['app_name'], 'ASR')().transcribe
                return await remote.remote.aio(pcm, sample_rate)
            try:
                result.update(await asyncio.wait_for(invoke(), self.timeout_s))
            except (TimeoutError, asyncio.TimeoutError):
                result['error'] = 'asr-timeout'
            except Exception:
                result['error'] = 'asr-unavailable'
        result['total_ms'] = (time.perf_counter() - start) * 1000
        return result

    def transcribe(self, pcm, sample_rate=16000):
        """Use transcribe_async when already inside an event loop."""
        return asyncio.run(self.transcribe_async(pcm, sample_rate))

    def warmup(self):
        if self.remote is None and CONFIG['asr'].get('backend', 'modal') == 'modal':
            async def warm():
                import modal
                return await asyncio.wait_for(
                    modal.Cls.from_name(CONFIG['asr']['app_name'], 'ASR')().diagnostics.remote.aio(),
                    CONFIG['asr'].get('warmup_timeout_s', 30))
            return asyncio.run(warm())
        return self.transcribe(bytes(int(CONFIG['asr']['min_audio_s'] * 32000)))
