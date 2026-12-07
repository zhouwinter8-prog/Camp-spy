"""MediaPipe Hands 多实例并行池（和 PosePool 一个思路）。

单实例在 A55 上约 100~130 ms/帧且只用 1 个核，开 N 个实例轮流吃帧
可以把聚合帧率拉高数倍。
"""
import queue
import threading
import time

import numpy as np


class HandsPool:
    def __init__(self, n_workers=4, min_det=0.45, log=print):
        import cv2
        import mediapipe as mp
        self.cv2 = cv2
        self.mp = mp
        self.n = n_workers
        self.min_det = min_det
        self.q = queue.Queue(maxsize=3)
        self.lock = threading.Lock()
        self.latest = None          # (seq, frame_bgr, landmarks or None, ts)
        self.seq = 0
        self.stop_evt = threading.Event()
        self.done = 0
        self.threads = [threading.Thread(target=self._worker, daemon=True)
                        for _ in range(n_workers)]
        for t in self.threads:
            t.start()

    def _worker(self):
        hands = self.mp.solutions.hands.Hands(
            static_image_mode=False, max_num_hands=1, model_complexity=0,
            min_detection_confidence=self.min_det, min_tracking_confidence=0.4)
        while not self.stop_evt.is_set():
            try:
                frame = self.q.get(timeout=0.2)
            except queue.Empty:
                continue
            small = self.cv2.resize(frame, (320, 180), interpolation=self.cv2.INTER_LINEAR)
            rgb = np.ascontiguousarray(small[:, :, ::-1])
            try:
                res = hands.process(rgb)
            except Exception:
                res = None
            lms = None
            if res and res.multi_hand_landmarks:
                lms = [[(p.x, p.y, p.z) for p in hl.landmark]
                       for hl in res.multi_hand_landmarks]
            with self.lock:
                self.seq += 1
                self.latest = (self.seq, frame, lms, time.time())
                self.done += 1
        hands.close()

    def submit(self, frame):
        try:
            self.q.put_nowait(frame)
        except queue.Full:
            try:
                self.q.get_nowait()
            except queue.Empty:
                pass
            try:
                self.q.put_nowait(frame)
            except queue.Full:
                pass

    def get(self):
        with self.lock:
            return self.latest

    def close(self):
        self.stop_evt.set()
        for t in self.threads:
            t.join(timeout=1.0)
