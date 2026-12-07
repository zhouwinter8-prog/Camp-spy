"""多实例并行的 MediaPipe Pose 池。

单个 MediaPipe Pose 实例是单线程的（实测并行度 1.00 核，184 ms/帧），
在 8 核 A55 上严重浪费算力。这里开 N 个独立实例轮流吃帧，
聚合吞吐近似线性：1 实例 4.3 FPS → 4 实例 15.2 FPS。
"""
import queue
import threading
import time

import numpy as np

from pose_mp import PoseEstimator


class _Sink:
    def __init__(self):
        self.lock = threading.Lock()
        self.item = None          # (seq, bgr, pose, t_recv)
        self.seq = 0

    def publish(self, bgr, pose):
        with self.lock:
            self.seq += 1
            self.item = (self.seq, bgr, pose, time.time())

    def get(self):
        with self.lock:
            return self.item


class PosePool:
    def __init__(self, n_workers=4, complexity=0, log=print):
        self.n = n_workers
        self.q = queue.Queue(maxsize=max(2, n_workers * 2))
        self.sink = _Sink()
        self.stop_evt = threading.Event()
        self.log = log
        self.frames_in = 0
        self.frames_done = 0
        self._ts = 0
        self._ts_lock = threading.Lock()
        self.threads = [threading.Thread(target=self._worker, args=(i,), daemon=True)
                        for i in range(n_workers)]
        for t in self.threads:
            t.start()

    def _next_ts(self):
        with self._ts_lock:
            self._ts += 33
            return self._ts

    def _worker(self, idx):
        est = PoseEstimator(running_mode="video", complexity=0)
        while not self.stop_evt.is_set():
            try:
                bgr, rgb = self.q.get(timeout=0.2)
            except queue.Empty:
                continue
            try:
                res = est.process(rgb, self._next_ts())
            except Exception:
                res = None
            self.frames_done += 1
            self.sink.publish(bgr, res)
        est.close()

    def submit(self, bgr):
        """提交一帧（BGR）。队列满就丢最旧的，保证低延迟。"""
        rgb = np.ascontiguousarray(bgr[:, :, ::-1])
        item = (bgr, rgb)
        try:
            self.q.put_nowait(item)
        except queue.Full:
            try:
                self.q.get_nowait()
            except queue.Empty:
                pass
            try:
                self.q.put_nowait(item)
            except queue.Full:
                pass
        self.frames_in += 1

    def latest(self):
        return self.sink.get()

    def fps(self, window=2.0):
        t0 = time.time()
        n0 = self.frames_done
        time.sleep(window)
        return (self.frames_done - n0) / (time.time() - t0)

    def close(self):
        self.stop_evt.set()
        for t in self.threads:
            t.join(timeout=1.0)
