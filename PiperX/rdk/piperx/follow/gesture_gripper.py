#!/usr/bin/env python3
"""腕部相机手势控制夹爪 v3 —— 深度线程化 + 手势多实例并行。

帧率优化：
  - 深度流独立线程阻塞读，主循环只取最新一帧（原来每轮同步读会卡 166ms）
  - MediaPipe Hands 用 3 个实例并行（单实例 ~110ms 且单核）
  - 推流降到 10 FPS

安全：三层门控（深度 120-800mm / 面积 / 居中），只为挡住别人的手。
"""
import argparse
import os
import sys
import threading
import time

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from stream import MJPEGServer
from hands_pool import HandsPool

ap = argparse.ArgumentParser()
ap.add_argument("--video", type=int, default=12)
ap.add_argument("--depth-video", type=int, default=6)
ap.add_argument("--port", type=int, default=8081)
ap.add_argument("--workers", type=int, default=3)
ap.add_argument("--open-angle", type=int, default=70000)
ap.add_argument("--close-angle", type=int, default=0)
ap.add_argument("--effort", type=int, default=1200)
ap.add_argument("--stability", type=int, default=4)
ap.add_argument("--min-det", type=float, default=0.6)
ap.add_argument("--min-depth", type=float, default=120.0)
ap.add_argument("--max-depth", type=float, default=800.0)
ap.add_argument("--min-area", type=float, default=0.04)
ap.add_argument("--no-depth", action="store_true")
ap.add_argument("--dry-run", action="store_true")
args = ap.parse_args()

# ---------------- 手臂 ----------------
arm = None
if not args.dry_run:
    from arm import PiperArm
    arm = PiperArm(can="can1", speed_rate=30)
    arm.connect()
    print("[arm] 固件", arm.firmware(), flush=True)
    if not arm.enter_can_control() or not arm.enable():
        print("[arm] 初始化失败"); sys.exit(3)
    arm.move_mode = 0x01
    arm.resend_mode()

grip_state = {"open": True}


def set_gripper(open_it):
    if arm is None:
        print(f"[grip] (dry) {'打开' if open_it else '夹紧'}", flush=True)
        return
    angle = args.open_angle if open_it else args.close_angle
    t0 = time.time()
    while time.time() - t0 < 0.7:
        arm.p.GripperCtrl(angle, args.effort, 0x01, 0x00)
        time.sleep(0.05)
    print(f"[grip] {'打开' if open_it else '夹紧'} -> {angle}", flush=True)


# ---------------- RGB 采集线程 ----------------
rgb_stop = threading.Event()
rgb_state = {"err": None, "fps": 0.0}


def rgb_loop(pool):
    cap = cv2.VideoCapture(args.video, cv2.CAP_V4L2)
    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"YUYV"))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    if not cap.isOpened():
        rgb_state["err"] = f"打不开 /dev/video{args.video}"
        return
    print(f"[cam] RGB /dev/video{args.video} ok", flush=True)
    n, t = 0, time.time()
    while not rgb_stop.is_set():
        ok, f = cap.read()
        if not ok:
            time.sleep(0.01)
            continue
        pool.submit(f)
        n += 1
        if time.time() - t >= 2.0:
            rgb_state["fps"] = n / (time.time() - t)
            n, t = 0, time.time()
    cap.release()


# ---------------- 深度线程 ----------------
class DepthThread(threading.Thread):
    def __init__(self, node):
        super().__init__(daemon=True)
        self.node = node
        self.stop_evt = threading.Event()
        self.lock = threading.Lock()
        self.last = None
        self.ts = 0.0
        self.ok = False

    def run(self):
        cap = cv2.VideoCapture(self.node, cv2.CAP_V4L2)
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"Y16 "))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 424)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 266)
        cap.set(cv2.CAP_PROP_FPS, 6)
        cap.set(cv2.CAP_PROP_CONVERT_RGB, 0)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self.ok = cap.isOpened()
        print(f"[depth] 节点 {self.node} 打开={self.ok}", flush=True)
        while not self.stop_evt.is_set() and self.ok:
            ok, f = cap.read()
            if not ok:
                time.sleep(0.01)
                continue
            flat = f.reshape(-1)
            if flat.size % 2:
                continue
            arr = flat.view(np.uint16)
            img = None
            for (h, w) in ((266, 424), (400, 640), (270, 480), (240, 424)):
                if arr.size == h * w:
                    img = arr.reshape(h, w).astype(np.int32)
                    break
            if img is None and arr.size % 640 == 0:
                img = arr.reshape(-1, 640).astype(np.int32)
            if img is not None:
                with self.lock:
                    self.last = img
                    self.ts = time.time()
        cap.release()

    def median_in(self, x0, y0, x1, y1):
        with self.lock:
            d = self.last
        if d is None:
            return None
        H, W = d.shape
        a, b = max(0, int(x0 * W)), min(W, int(x1 * W))
        c, e = max(0, int(y0 * H)), min(H, int(y1 * H))
        if b <= a or e <= c:
            return None
        roi = d[c:e, a:b]
        v = roi[(roi > 50) & (roi < 6000)]
        if v.size < 20:
            return None
        return float(np.median(v))

    def stop(self):
        self.stop_evt.set()


pool = HandsPool(n_workers=args.workers, min_det=args.min_det)
threading.Thread(target=rgb_loop, args=(pool,), daemon=True).start()
depth = None
if not args.no_depth:
    depth = DepthThread(args.depth_video)
    depth.start()
time.sleep(1.5)

streamer = MJPEGServer(port=args.port).start()
TIPS, PIPS = [8, 12, 16, 20], [6, 10, 14, 18]


def classify(lm):
    def d(a, b):
        return float(np.hypot(lm[a][0] - lm[b][0], lm[a][1] - lm[b][1]))
    ext = sum(1 for t, p in zip(TIPS, PIPS) if d(t, 0) > d(p, 0) * 1.15)
    if ext <= 1:
        return "fist", ext
    if ext >= 4:
        return "open", ext
    return "other", ext


set_gripper(True)
hist = []
last_seq = -1
last_push = 0.0
t0 = time.time()
n_proc = 0
try:
    while True:
        item = pool.get()
        if item is None:
            time.sleep(0.01)
            continue
        seq, frame, lms, ts = item
        if seq == last_seq:
            time.sleep(0.005)
            continue
        last_seq = seq
        n_proc += 1

        gesture, n_ext, why, best = "none", -1, "", None
        if lms:
            for lm in lms:
                xs = [p[0] for p in lm]
                ys = [p[1] for p in lm]
                x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
                area = (x1 - x0) * (y1 - y0)
                cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
                g, e = classify(lm)
                if not (0.12 < cx < 0.88 and 0.12 < cy < 0.88):
                    why = "not_centered"; continue
                if area < args.min_area:
                    why = f"small({area*100:.1f}%)"; continue
                zd = depth.median_in(x0, y0, x1, y1) if depth is not None else None
                if depth is not None:
                    if zd is None:
                        why = "no_depth"; continue
                    if not (args.min_depth <= zd <= args.max_depth):
                        why = f"too_far({zd:.0f}mm)"; continue
                best = (g, e, zd, (x0, y0, x1, y1))
                break
            if best:
                gesture, n_ext = best[0], best[1]
                why = f"ok d={best[2]:.0f}mm" if best[2] else "ok"

        hist.append(gesture)
        if len(hist) > args.stability:
            hist.pop(0)
        if len(hist) == args.stability and len(set(hist)) == 1:
            want = None
            if hist[0] == "fist" and grip_state["open"]:
                want = False
            elif hist[0] == "open" and not grip_state["open"]:
                want = True
            if want is not None:
                set_gripper(want)
                grip_state["open"] = want

        if time.time() - last_push > 0.1:
            last_push = time.time()
            fps = pool.done / max(time.time() - t0, 1e-3)
            vis = frame.copy()
            h, w = vis.shape[:2]
            # 目标区：把手伸到这里
            cv2.rectangle(vis, (int(0.18 * w), int(0.18 * h)),
                          (int(0.82 * w), int(0.82 * h)), (60, 60, 220), 2)
            cv2.putText(vis, "PUT HAND HERE (20-50cm)", (int(0.22 * w), int(0.16 * h)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (60, 60, 220), 2, cv2.LINE_AA)
            if best:
                x0, y0, x1, y1 = best[3]
                cv2.rectangle(vis, (int(x0 * w), int(y0 * h)), (int(x1 * w), int(y1 * h)), (0, 255, 0), 2)
            lines = [
                f"HANDS={len(lms) if lms else 0}  gesture={gesture} fingers={n_ext}  {fps:4.1f}FPS  {why}",
                f"gripper={'OPEN' if grip_state['open'] else 'CLOSED'}  gate {args.min_depth:.0f}-{args.max_depth:.0f}mm",
            ]
            y = 24
            for s in lines:
                cv2.putText(vis, s, (10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2, cv2.LINE_AA)
                cv2.putText(vis, s, (10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 1, cv2.LINE_AA)
                y += 22
            o, buf = cv2.imencode(".jpg", vis, [cv2.IMWRITE_JPEG_QUALITY, 60])
            if o:
                streamer.push(buf.tobytes(), " | ".join(lines))
except KeyboardInterrupt:
    print("\n[main] 中断")
finally:
    rgb_stop.set()
    if depth:
        depth.stop()
    pool.close()
    streamer.stop()
    print("[main] 结束")
