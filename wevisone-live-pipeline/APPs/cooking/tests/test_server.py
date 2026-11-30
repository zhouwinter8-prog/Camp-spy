"""Behavioral API tests; no model, audio device or remote services."""
import base64
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from cooking.engine import KitchenStore
from cooking.server import KitchenHTTPServer


class SilentRecognizer:
    def status(self):
        return {"available": False, "reason": "test: no ASR configured"}

    def transcribe(self, pcm_bytes, sample_rate=16000):
        raise RuntimeError("test: no ASR configured")


class APITests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = KitchenStore(Path(self.tmp.name) / "meal.sqlite")
        self.server = KitchenHTTPServer(("127.0.0.1", 0), self.store,
                                        SilentRecognizer(), Path(self.tmp.name))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.thread.join(3)
        self.server.server_close()
        self.store.close()
        self.tmp.cleanup()

    def call(self, path, body=None, origin=None):
        headers = {"Content-Type": "application/json"}
        if origin:
            headers["Origin"] = origin
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(self.url + path, data=data, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=3) as response:
                return response.status, json.load(response)
        except urllib.error.HTTPError as error:
            return error.code, json.load(error)

    def test_independent_text_correction_preserves_meal(self):
        _, initial = self.call("/state")
        code, state = self.call("/command", {"text": "今晚两个人，七点开饭，做番茄炒蛋和紫菜蛋花汤",
            "source": "text", "base_revision": initial["revision"], "request_id": "first"})
        self.assertEqual(code, 200)
        code, corrected = self.call("/command", {"text": "改成三个人，只有一个灶",
            "source": "text", "base_revision": state["revision"], "request_id": "second"})
        self.assertEqual(code, 200)
        self.assertEqual(corrected["meal"]["servings"], 3)
        self.assertEqual(corrected["meal"]["burners"], 1)
        self.assertEqual(corrected["meal"]["dishes"], state["meal"]["dishes"])

    def test_stale_command_rejected_without_overwriting(self):
        _, initial = self.call("/state")
        _, newest = self.call("/command", {"text": "只显示当前步骤", "base_revision": initial["revision"], "request_id": "new"})
        code, _ = self.call("/command", {"text": "显示总览", "base_revision": initial["revision"], "request_id": "old"})
        self.assertEqual(code, 409)
        _, state = self.call("/state")
        self.assertEqual(state["revision"], newest["revision"])
        self.assertEqual(state["layout"], "focus")

    def test_packaged_art_is_served_with_correct_content_types(self):
        with urllib.request.urlopen(self.url + '/assets/kitchen/pepper-prep.png') as response:
            self.assertEqual(response.headers.get_content_type(), 'image/png')
            self.assertTrue(response.read().startswith(b'\x89PNG\r\n\x1a\n'))
        code, manifest = self.call('/assets/kitchen/manifest.json')
        self.assertEqual(code, 200)
        self.assertEqual(manifest['textureWidth'], 384)

    def test_art_route_does_not_expose_other_files_or_traversal(self):
        for path in ['/assets/kitchen/missing.png', '/assets/kitchen/../../engine.py',
                     '/assets/kitchen/%2e%2e/engine.py', '/assets/kitchen/other.json',
                     '/assets/../meal.sqlite', '/assets/private/manifest.json',
                     '/assets/tutorial/%2f..%2fengine.py']:
            with self.subTest(path=path):
                self.assertEqual(self.call(path)[0], 404)

    def test_every_tutorial_asset_referenced_by_manifest_is_reachable(self):
        code, manifest = self.call('/assets/tutorial/manifest.json')
        self.assertEqual(code, 200)
        files = list(manifest['frames'].values()) + [item['file'] for item in manifest['overlays'].values()]
        for filename in files:
            with self.subTest(filename=filename), urllib.request.urlopen(self.url + '/assets/tutorial/' + filename) as response:
                self.assertEqual(response.headers.get_content_type(), 'image/png')
                self.assertTrue(response.read().startswith(b'\x89PNG'))

    def test_unavailable_asr_does_not_change_meal(self):
        _, before = self.call("/state")
        code, result = self.call("/audio", {"pcm_base64": base64.b64encode(b"\x00\x00" * 8000).decode(),
            "sample_rate": 16000, "base_revision": before["revision"], "request_id": "audio-1"})
        self.assertEqual(code, 503)
        self.assertIn("ASR", result["error"])
        _, after = self.call("/state")
        self.assertEqual(after["meal"], before["meal"])
        self.assertEqual(after["status"], "error")

    def test_browser_origin_cannot_mutate_from_other_site(self):
        code, _ = self.call("/command", {"text": "改成三个人"}, "https://unrelated.example")
        self.assertEqual(code, 403)

    def test_bad_audio_and_non_object_json_are_rejected(self):
        self.assertEqual(self.call("/audio", {"pcm_base64": "%%%", "sample_rate": 16000})[0], 400)
        self.assertEqual(self.call("/command", ["not an object"])[0], 400)
        self.assertEqual(self.call("/command", {"text": "显示总览", "base_revision": -1})[0], 400)

    def test_stale_audio_is_rejected_before_unavailable_asr(self):
        _, before = self.call("/state")
        self.call("/command", {"text": "显示总览", "request_id": "advance"})
        code, result = self.call("/audio", {"pcm_base64": base64.b64encode(b"\x00\x00" * 8000).decode(),
            "sample_rate": 16000, "base_revision": before["revision"], "request_id": "late-audio"})
        self.assertEqual(code, 409)
        self.assertIn("版本", result["error"])

    def test_display_receipt_requires_current_revision_and_request(self):
        _, state = self.call("/command", {"text": "只显示当前步骤", "request_id": "view-1"})
        self.assertEqual(self.call("/displayed", {"revision": state["revision"], "request_id": "wrong"})[0], 409)
        code, receipt = self.call("/displayed", {"revision": state["revision"], "request_id": "view-1", "presented_at": 1})
        self.assertEqual(code, 200)
        self.assertTrue(receipt["accepted"])
        self.assertGreaterEqual(receipt["latency_ms"], 0)


if __name__ == "__main__":
    unittest.main()
