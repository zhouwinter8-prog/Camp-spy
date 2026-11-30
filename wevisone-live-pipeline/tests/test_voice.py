import http.client
import struct
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from http.server import ThreadingHTTPServer
from assistant.config import CONFIG
from assistant.input.server import Handler
from assistant.input.voice import VoiceInput

PCM = struct.pack('<h', 2000) * 4800


class FakeBrain:
    def __init__(self):
        self.state = {}
        self.history = []
        self.calls = 0
        self.lock = threading.Lock()
        self.entered = threading.Event()
        self.release = threading.Event()
        self.block = False

    def snapshot(self):
        return dict(self.state)

    def command(self, text, source='text'):
        with self.lock:
            self.calls += 1
            rid = self.calls
            self.state['agent'] = dict(request_id=rid)
        if self.block and source == 'voice':
            self.entered.set()
            self.release.wait(2)
        with self.lock:
            if rid != self.calls:
                return '旧请求已作废'
            self.history.append((text, source))
            return '|'.join(t for t, _ in self.history)


class VoiceTests(unittest.TestCase):
    def setUp(self):
        self.brain = FakeBrain()
        self.calls = []
        def recognize(pcm):
            self.calls.append(pcm)
            return dict(text='奶茶', audio_s=.3, infer_ms=10, total_ms=11, error=None)
        self.client = SimpleNamespace(transcribe=recognize, warmup=lambda: {})
        self.voice = VoiceInput(self.brain, self.client)

    def test_silence_and_invalid(self):
        for pcm in [bytes(9600), b'', b'x', bytes(10), bytes(1920002)]:
            result = self.voice.transcribe(pcm)
            self.assertEqual(result['reply'], '')
        self.assertFalse(self.calls)
        self.assertFalse(self.brain.history)

    def test_failure_timeout_and_injection(self):
        for error in ['asr-timeout', 'asr-unavailable', 'asr-inference-failed']:
            self.client.transcribe = lambda _: dict(error=error)
            self.assertEqual(self.voice.transcribe(PCM)['error'], error)
            self.assertEqual(self.brain.state['voice']['state'], 'error')
        with patch.dict(CONFIG['asr'], inject_failure=True):
            self.assertEqual(self.voice.transcribe(PCM)['error'], 'asr-injected-failure')
            self.assertTrue(self.brain.state['voice']['injected'])
        self.assertFalse(self.brain.history)

    def test_cross_input_context_and_request_id(self):
        self.assertEqual(self.voice.transcribe(PCM)['request_id'], 1)
        self.voice.invalidate()
        self.brain.command('咖啡')
        result = self.voice.transcribe(PCM)
        self.assertEqual(result['reply'], '奶茶|咖啡|奶茶')
        self.assertEqual(result['request_id'], 3)
        self.assertEqual([s for _, s in self.brain.history], ['voice', 'text', 'voice'])

    def test_stale_recognition(self):
        entered, release = threading.Event(), threading.Event()
        def recognize(_):
            entered.set()
            release.wait(2)
            return dict(text='奶茶')
        self.client.transcribe = recognize
        results = []
        thread = threading.Thread(target=lambda: results.append(self.voice.transcribe(PCM)))
        thread.start()
        self.assertTrue(entered.wait(1))
        self.voice.invalidate()
        self.brain.command('咖啡')
        release.set()
        thread.join(2)
        self.assertEqual(results[0]['error'], 'voice-stale-request')
        self.assertEqual(self.brain.history, [('咖啡', 'text')])
        self.assertEqual(self.brain.state['voice']['state'], 'idle')

    def test_stale_brain_request(self):
        self.brain.block = True
        results = []
        thread = threading.Thread(target=lambda: results.append(self.voice.transcribe(PCM)))
        thread.start()
        self.assertTrue(self.brain.entered.wait(1))
        self.voice.invalidate()
        self.brain.command('咖啡')
        self.brain.release.set()
        thread.join(2)
        self.assertEqual(results[0]['error'], 'voice-stale-request')
        self.assertEqual(self.brain.history, [('咖啡', 'text')])

    def test_start_is_async(self):
        entered, release = threading.Event(), threading.Event()
        def warm():
            entered.set()
            release.wait(2)
            return {}
        self.client.warmup = warm
        self.assertEqual(self.voice.start()['state'], 'recording')
        self.assertTrue(entered.wait(1))
        release.set()

    def test_http_routes(self):
        self.brain.voice_input = self.voice
        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        server.pipeline = self.brain
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        conn = http.client.HTTPConnection(*server.server_address, timeout=2)
        import json
        def request(method, path, body=None):
            conn.request(method, path, body)
            response = conn.getresponse()
            self.assertEqual(response.status, 200)
            return json.loads(response.read())
        try:
            self.assertEqual(request('GET', '/state')['voice']['state'], 'idle')
            self.assertEqual(request('POST', '/voice')['error'], 'asr-empty-audio')
            self.assertEqual(request('POST', '/voice/start')['state'], 'recording')
            self.assertEqual(request('POST', '/voice', PCM)['text'], '奶茶')
            request('POST', '/command', json.dumps(dict(text='咖啡')))
            self.assertEqual(request('POST', '/voice', PCM)['reply'], '奶茶|咖啡|奶茶')
        finally:
            conn.close()
            server.shutdown()
            server.server_close()
            thread.join(2)
