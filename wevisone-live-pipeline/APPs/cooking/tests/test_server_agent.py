"""HTTP checks for recognized text recovery and confirmed model plans."""
import base64
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from cooking.engine import KitchenStore
from cooking.profile import ProfileStore
from cooking.server import KitchenHTTPServer


class Recognizer:
    def status(self): return {'available': True}
    def transcribe(self, pcm, sample_rate=16000): return '我想知道辣椒炒肉怎么做'


class Interpreter:
    metadata = {'provider': 'zion', 'model': 'fixture'}
    def __init__(self): self.fail = False
    def interpret(self, payload):
        if self.fail: raise RuntimeError('provider unavailable')
        return {'summary': '菜谱', 'actions': [{'op':'recipe.preview', 'dish':'辣椒炒肉'}], 'clarification': None}


class AgentAPITests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = KitchenStore(Path(self.tmp.name) / 'meal.sqlite')
        self.profile = ProfileStore(Path(self.tmp.name) / 'meal.sqlite')
        self.model = Interpreter()
        self.server = KitchenHTTPServer(('127.0.0.1', 0), self.store, Recognizer(), self.tmp.name,
                                        profile=self.profile, interpreter=self.model)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown(); self.thread.join(3); self.server.server_close()
        self.profile.close(); self.store.close(); self.tmp.cleanup()

    def post(self, path, body):
        request = urllib.request.Request(f'http://127.0.0.1:{self.server.server_port}' + path,
            json.dumps(body).encode(), {'Content-Type':'application/json'})
        try:
            with urllib.request.urlopen(request, timeout=3) as response: return response.status, json.load(response)
        except urllib.error.HTTPError as error: return error.code, json.load(error)

    def audio(self):
        return self.post('/audio', {'pcm_base64':base64.b64encode(b'\x00\x00' * 8000).decode(),
            'base_revision':self.store.snapshot()['revision'], 'request_id':'microphone'})

    def test_real_transcript_drives_read_only_recipe_and_is_returned(self):
        before = self.store.snapshot()['meal']
        code, result = self.audio()
        self.assertEqual(code, 200)
        self.assertEqual(result['transcript'], '我想知道辣椒炒肉怎么做')
        self.assertEqual(result['response']['recipe']['name'], '辣椒炒肉')
        self.assertEqual(result['meal'], before)
        self.assertEqual(result['agent_trace']['mode'], 'model')
        self.assertIn('profile', result)

    def test_provider_failure_preserves_transcript_and_does_not_blame_asr(self):
        self.model.fail = True
        before = self.store.snapshot()
        code, result = self.audio()
        self.assertEqual(code, 503)
        self.assertEqual(result['transcript'], '我想知道辣椒炒肉怎么做')
        self.assertIn('理解', result['error'])
        self.assertEqual(self.store.snapshot()['meal'], before['meal'])
        self.assertEqual(result['state']['status'], 'error')

    def test_stale_transcript_remains_editable(self):
        def transcribe(pcm, sample_rate=16000):
            self.store.command('显示总览', request_id='newer')
            return '我想知道辣椒炒肉怎么做'
        self.server.recognizer.transcribe = transcribe
        code, result = self.audio()
        self.assertEqual(code, 409)
        self.assertEqual(result['transcript'], '我想知道辣椒炒肉怎么做')

    def test_unexpected_failure_still_returns_recognized_text(self):
        def fail(payload): raise OSError('test storage failure')
        self.model.interpret = fail
        with self.assertLogs('cooking', level='ERROR'):
            code, result = self.audio()
        self.assertEqual(code, 500)
        self.assertEqual(result['transcript'], '我想知道辣椒炒肉怎么做')
        self.assertNotIn('test storage', result['error'])

    def test_proposal_endpoint_applies_only_confirmed_changes(self):
        self.model.interpret = lambda payload: {'summary':'安排', 'actions':[{'op':'meal.update','servings':3}], 'clarification':None}
        code, pending = self.post('/command', {'text':'今晚三位', 'request_id':'plan'})
        self.assertEqual(code, 200)
        self.assertNotEqual(pending['meal']['servings'], 3)
        code, done = self.post('/proposal', {'proposal_id':pending['proposal']['id'], 'decision':'confirm',
            'base_revision':pending['revision'], 'request_id':'confirm'})
        self.assertEqual(code, 200)
        self.assertEqual(done['meal']['servings'], 3)
        self.assertIsNone(done['proposal'])


if __name__ == '__main__': unittest.main()
