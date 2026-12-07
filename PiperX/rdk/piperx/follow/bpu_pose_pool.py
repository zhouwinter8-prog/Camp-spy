"""RDK X5 硬件 BPU YOLO11n-Pose 极速推理池（~22ms/帧，零 3D 深度抖动，自动过滤背景路人）。

与 PosePool (pose_pool.py) 保持 100% 相同接口：
  submit(bgr) / latest() -> (seq, bgr, pose_dict, t_recv) / close()
"""
import argparse
import os
import queue
import sys
import threading
import time

import numpy as np

DEMO_DIR = "/app/pydev_demo/04_pose_sample/01_ultralytics_yolo11_pose"
DEMO_ROOT = "/app/pydev_demo"
MODEL_BIN = os.path.join(DEMO_DIR, "yolo11n_pose_bayese_640x640_nv12.bin")

COCO_MAP = {
    5: "left_shoulder",
    6: "right_shoulder",
    7: "left_elbow",
    8: "right_elbow",
    9: "left_wrist",
    10: "right_wrist",
    11: "left_hip",
    12: "right_hip",
}


class _Sink:
    def __init__(self):
        self.lock = threading.Lock()
        self.item = None
        self.seq = 0

    def publish(self, bgr, pose):
        with self.lock:
            self.seq += 1
            self.item = (self.seq, bgr, pose, time.time())

    def get(self):
        with self.lock:
            return self.item


class BpuPosePool:
    def __init__(self, model_path=MODEL_BIN, score_thres=0.25, log=print):
        self.model_path = model_path
        self.score_thres = score_thres
        self.log = log
        self.q = queue.Queue(maxsize=2)
        self.sink = _Sink()
        self.stop_evt = threading.Event()
        self.frames_in = 0
        self.frames_done = 0
        self.last_ms = 0.0
        self._ready = threading.Event()
        self._init_err = None

        self.thread = threading.Thread(target=self._worker, daemon=True)
        self.thread.start()
        self._ready.wait(timeout=15.0)
        if self._init_err is not None:
            raise RuntimeError(f"BPU YOLO11n-Pose init failed: {self._init_err}")

    def _load_model(self):
        for p in (DEMO_ROOT, DEMO_DIR):
            if p not in sys.path:
                sys.path.insert(0, p)
        from ultralytics_yolo11_pose import YoloV11_Pose
        opt = argparse.Namespace(
            model_path=self.model_path,
            score_thres=self.score_thres,
        )
        m = YoloV11_Pose(opt)
        m.set_scheduling_params(priority=255)
        return m

    @staticmethod
    def _to_pose_dict(boxes, kpts_xy, kpt_score, img_w, img_h):
        if boxes is None or len(boxes) == 0:
            return None
        # 自动选画面中面积最大的主操作者，过滤展馆背景路人
        areas = []
        for b in boxes:
            areas.append(max(0.0, float(b[2] - b[0])) * max(0.0, float(b[3] - b[1])))
        best = int(np.argmax(areas))
        xy = kpts_xy[best]       # (17, 2)
        sc = kpt_score[best]     # (17,)

        def _prob(v):
            v = float(v)
            if 0.0 <= v <= 1.0:
                return v
            return 1.0 / (1.0 + float(np.exp(-np.clip(v, -20.0, 20.0))))

        img_dict = {}
        for idx, name in COCO_MAP.items():
            px, py = float(xy[idx][0]), float(xy[idx][1])
            conf = _prob(sc[idx])
            img_dict[name] = (px / img_w, py / img_h, 0.0, conf)

        # 用肩宽归一化到伪 3D 世界坐标（z=0 彻底消除单目 3D 深度抖动）
        ls_x, ls_y = float(xy[5][0]), float(xy[5][1])
        rs_x, rs_y = float(xy[6][0]), float(xy[6][1])
        sw = float(np.hypot(ls_x - rs_x, ls_y - rs_y))
        scale = max(sw * 1.45, img_w * 0.14, 1.0)
        cx = 0.5 * (ls_x + rs_x)
        cy = 0.5 * (ls_y + rs_y)

        world_dict = {}
        for idx, name in COCO_MAP.items():
            px, py = float(xy[idx][0]), float(xy[idx][1])
            conf = _prob(sc[idx])
            wx = (px - cx) / scale
            wy = (py - cy) / scale
            world_dict[name] = (wx, wy, 0.0, conf)

        return {"image": img_dict, "world": world_dict}

    def _worker(self):
        try:
            model = self._load_model()
            self.log(f"[pose] BPU YOLO11n-Pose 已加载 ({os.path.basename(self.model_path)})")
        except Exception as e:
            self._init_err = e
            self._ready.set()
            return
        self._ready.set()

        while not self.stop_evt.is_set():
            try:
                bgr = self.q.get(timeout=0.2)
            except queue.Empty:
                continue
            t0 = time.monotonic()
            try:
                h, w = bgr.shape[:2]
                inp = model.pre_process(bgr)
                outs = model.forward(inp)
                _, _, boxes, kpts_xy, kpt_score = model.post_process(outs, h, w)
                res = self._to_pose_dict(boxes, kpts_xy, kpt_score, w, h)
            except Exception:
                res = None
            self.last_ms = (time.monotonic() - t0) * 1000.0
            self.frames_done += 1
            self.sink.publish(bgr, res)

    def submit(self, bgr):
        try:
            self.q.put_nowait(bgr)
        except queue.Full:
            try:
                self.q.get_nowait()
            except queue.Empty:
                pass
            try:
                self.q.put_nowait(bgr)
            except queue.Full:
                pass
        self.frames_in += 1

    def latest(self):
        return self.sink.get()

    def close(self):
        self.stop_evt.set()
        self.thread.join(timeout=1.0)
