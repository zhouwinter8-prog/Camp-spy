import asyncio
import unittest
from types import SimpleNamespace
from assistant.input.asr_client import ASRClient, validate_pcm

class PCMTests(unittest.TestCase):
    def test_boundaries(self):
        for pcm, rate, error in [(b'',16000,'asr-empty-audio'), (b'\0',16000,'asr-invalid-pcm'),
            (None,16000,'asr-invalid-pcm'), (bytes(9598),16000,'asr-audio-too-short'),
            (bytes(9600),16000,None), (bytes(1920000),16000,None),
            (bytes(1920002),16000,'asr-audio-too-long'), (bytes(9600),8000,'asr-invalid-sample-rate')]:
            with self.subTest(error=error, rate=rate):
                self.assertEqual(validate_pcm(pcm,rate), error)

class ClientTests(unittest.IsolatedAsyncioTestCase):
    def client(self, fn, timeout=0.05):
        return ASRClient(timeout, SimpleNamespace(remote=SimpleNamespace(aio=fn)))

    async def test_timeout(self):
        cancelled = []
        async def slow(*args):
            try:
                await asyncio.sleep(1)
            finally:
                cancelled.append(True)
        result = await self.client(slow).transcribe_async(bytes(9600))
        self.assertEqual(result['error'], 'asr-timeout')
        self.assertTrue(cancelled)
        self.assertLess(result['total_ms'], 500)

    async def test_unavailable(self):
        async def fail(*args):
            raise ConnectionError('offline')
        self.assertEqual((await self.client(fail).transcribe_async(bytes(9600)))['error'], 'asr-unavailable')

    async def test_success_and_validation(self):
        async def success(*args):
            return dict(text='奶茶', audio_s=.3, infer_ms=12, error=None)
        client = self.client(success)
        self.assertEqual((await client.transcribe_async(bytes(9600)))['text'], '奶茶')
        self.assertEqual((await client.transcribe_async(b''))['error'], 'asr-empty-audio')

class BackendTests(unittest.IsolatedAsyncioTestCase):
    async def test_local_contract(self):
        import io
        from unittest.mock import patch
        from assistant.config import CONFIG
        with patch.dict(CONFIG['asr'], backend='local', local_url='http://localhost:18768'), \
             patch('urllib.request.urlopen', return_value=io.BytesIO(b'{"text":"local","infer_ms":2,"error":null}')) as opened:
            result = await ASRClient().transcribe_async(bytes(9600))
        self.assertEqual(result['text'], 'local')
        req = opened.call_args.args[0]
        self.assertEqual(req.full_url, 'http://localhost:18768/transcribe')
        self.assertEqual(req.data, bytes(9600))
        self.assertEqual(req.get_header('X-sample-rate'), '16000')

    async def test_invalid_backend(self):
        from unittest.mock import patch
        from assistant.config import CONFIG
        with patch.dict(CONFIG['asr'], backend='invalid'):
            result = await ASRClient().transcribe_async(bytes(9600))
        self.assertEqual(result['error'], 'asr-unavailable')

class WarmupTests(unittest.TestCase):
    def test_warmup_has_separate_cold_start_timeout(self):
        import sys
        from unittest.mock import patch
        from assistant.config import CONFIG
        async def cold():
            await asyncio.sleep(.01)
            return dict(load_ms=10)
        worker = SimpleNamespace(diagnostics=SimpleNamespace(remote=SimpleNamespace(aio=cold)))
        module = SimpleNamespace(Cls=SimpleNamespace(from_name=lambda *args: lambda: worker))
        with patch.dict(sys.modules, modal=module), \
             patch.dict(CONFIG['asr'], backend='modal', warmup_timeout_s=.1):
            result = ASRClient(timeout_s=.001).warmup()
        self.assertEqual(result['load_ms'], 10)
