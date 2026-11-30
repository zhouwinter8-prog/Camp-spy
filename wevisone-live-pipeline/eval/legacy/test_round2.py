import io
import tempfile
import threading
import time
import unittest
from pathlib import Path
from PIL import Image
from core import Mailbox
from assistant.input.server import Pipeline
from perception import verify_candidates

class RoundTwo(unittest.TestCase):

    def test_adjacent_segments_keep_multiple_and_clearest(self):
        box = Mailbox(max_span=10)
        for i, (pixel, sharp) in enumerate([(0, 4), (1, 9), (180, 8), (181, 2), (10, 3)]):
            box.put(dict(id=i, source_ts=i / 2, _thumbnail=bytes([pixel] * 16), sharpness=sharp))
        box.close()
        self.assertEqual([box.take()['id'] for _ in range(3)], [1, 2, 4])
        self.assertIsNone(box.take())
        self.assertEqual(box.dropped, 2)

    def test_scanner_continues_while_verification_waits(self):
        entered = threading.Event()
        release = threading.Event()

        class Backend:

            def scan(self, jpeg):
                return dict(texts=[dict(text='茶', box=[1, 1, 10, 10], confidence=0.9)])

            def infer(self, *args):
                entered.set()
                release.wait(3)
                return dict(description='', observations=[], calls=[], started_at=time.time(), finished_at=time.time())

            def close(self):
                pass
        with tempfile.TemporaryDirectory() as tmp:
            p = Pipeline(Path(tmp), backend=Backend())
            t = threading.Thread(target=p.work)
            t.start()
            b = io.BytesIO()
            Image.new('RGB', (64, 36)).save(b, 'JPEG')
            p.submit(b.getvalue(), 0)
            p.submit(b.getvalue(), 1)
            self.assertTrue(entered.wait(2))
            for i in range(2, 8):
                p.submit(b.getvalue(), i)
            p.mailbox.close()
            end = time.time() + 2
            while p.scanned < 8 and time.time() < end:
                time.sleep(0.01)
            self.assertEqual(p.scanned, 8)
            self.assertEqual(p.state['processed'], 0)
            release.set()
            t.join(3)
            self.assertFalse(t.is_alive())

    def test_budget_caps_gpu_but_all_keyframes_are_scanned(self):

        class Backend:

            def scan(self, jpeg):
                return dict(texts=[dict(text='茶', box=[1, 1, 10, 10])])

            def infer(self, *args):
                return dict(description='', observations=[], calls=[], started_at=time.time(), finished_at=time.time())

            def close(self):
                pass
        with tempfile.TemporaryDirectory() as tmp:
            p = Pipeline(Path(tmp), backend=Backend())
            b = io.BytesIO()
            Image.new('RGB', (64, 36)).save(b, 'JPEG')
            for i in range(35):
                p.submit(b.getvalue(), i)
            p.mailbox.close()
            p.work()
            self.assertEqual(p.scanned, 35)
            self.assertEqual(p.state['processed'], 24)
            self.assertEqual(p.gpu_submitted, 24)

    def test_negative_first_answer_skips_second(self):
        calls = []

        def predict(im, task, query='', cap=1):
            calls.append(task)
            return '商店标志' if task == 'freeform' else 'boxes'

        def parse(*args):
            return {'sign': [dict(type='box', coords=[10, 10, 20, 20])]}
        result = verify_candidates(Image.new('RGB', (100, 100)), ['restroom'], predict, parse, [], True)
        self.assertEqual(calls, ['referring', 'freeform'])
        self.assertFalse(result['observations'])
