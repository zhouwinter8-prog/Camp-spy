import io
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import Mailbox, Ledger
from assistant.input.server import Pipeline
from PIL import Image

class PipelineContract(unittest.TestCase):

    def test_persistent_recall_unknown_and_available_time(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'memory.sqlite'
            m = Ledger(path)
            m.request('帮我留意厕所标识和奶茶店')
            now = time.time()
            f = dict(id=1, received=now, source_ts=29)
            r = dict(observations=[dict(text='厕所指示牌', box=[1, 2, 3, 4], verified=True, kind='restroom', evidence=['fixture'])])
            m.record(f, r)
            self.assertIn('没有', m.recall('厕所在哪里', ['restroom'], at=now - 1))
            self.assertIn('厕所指示牌', m.request('刚才厕所标识在哪'))
            self.assertNotIn('厕所指示牌', m.request('钥匙在哪里'))
            self.assertEqual([i['kind'] for i in m.pending()], ['tea'])
            m.db.close()
            m = Ledger(path)
            self.assertIn('厕所指示牌', m.request('刚才看到什么'))
            m.request('取消奶茶')
            self.assertEqual(m.pending(), [])
            m.db.close()

    def test_unverified_cannot_fulfill(self):
        with tempfile.TemporaryDirectory() as tmp:
            m = Ledger(Path(tmp) / 'm.sqlite')
            m.request('找厕所')
            alerts = m.record(dict(id=1, received=time.time(), source_ts=0), dict(observations=[dict(text='厕所', box=[1, 2, 3, 4], verified=False)]))
            self.assertEqual(alerts, [])
            self.assertEqual(len(m.pending()), 1)
            m.db.close()
if __name__ == '__main__':
    unittest.main()
