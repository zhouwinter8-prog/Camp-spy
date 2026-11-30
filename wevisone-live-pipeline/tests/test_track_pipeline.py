import json
import tempfile
import time
import threading
import unittest
from pathlib import Path
from assistant.pipeline import Pipeline

class Backend:

    def __init__(self):
        self.batches = []
        self.scans = 0

    def scan_many(self, frames, seeds=()):
        self.scans += len(frames)
        return [dict(texts=[dict(text='新品牌奶茶', box=[100, 100, 260, 160], confidence=0.99)]) for _ in frames]

    def classify(self, texts):
        return dict(gpu_seconds=0.001, calls=[], results=[dict(text=t, category='奶茶店', confidence=0.9) for t in texts])

    def understand_batch(self, jobs):
        self.batches.extend(jobs)
        return dict(gpu_seconds=0.01, calls=[], results=[dict(track_id=j['track_id'], entity=dict(canonical_name='新品牌奶茶', category='奶茶店', confidence=0.9, status='verified', evidence={'classification': {'category': '奶茶店', 'confidence': 0.9}})) for j in jobs])

    def gpu_batch(self, jobs, texts):
        r = self.understand_batch(jobs)
        r['coarse_results'] = self.classify(texts)['results']
        return r

    def ground(self, jpeg, queries):
        return dict(objects=[], gpu_seconds=0.01, calls=[])

    def close(self):
        pass

class Integration(unittest.TestCase):

    def test_all_frames_deduplicated_semantic_alert_and_native_ack(self):
        from PIL import Image, ImageDraw
        import io
        im = Image.new('RGB', (960, 540))
        ImageDraw.Draw(im).text((105, 110), 'unfamiliar new brand', (255, 255, 255))
        out = io.BytesIO()
        im.save(out, 'JPEG')
        with tempfile.TemporaryDirectory() as d:
            b = Backend()
            p = Pipeline(Path(d), 10, b)
            p.command('想喝奶茶')
            t = threading.Thread(target=p.work)
            t.start()
            for i in range(4):
                p.submit(out.getvalue(), i * 0.5)
            p.mailbox.close()
            t.join(5)
            self.assertFalse(t.is_alive())
            self.assertEqual(b.scans, 4)
            self.assertEqual(len(b.batches), 0)  # High-confidence OCR needs no GPU re-reading.
            stages=[a['stage'] for a in p.alerts]
            self.assertIn(stages, (['hint','confirm'], ['confirm']))
            self.assertEqual(stages.count('confirm'),1)
            if stages==['confirm']:
                self.assertTrue(p.alerts[0]['historical'])
                self.assertEqual(p.alerts[0]['track_ids'],[])
            p.displayed({'alert_id': p.alerts[0]['alert_id']})
            self.assertIn('hud_source_ts', p.alerts[0])
            self.assertTrue(p.memory.pending())
            p.memory.close()
