#!/usr/bin/env python3
"""多实例并行：N 个 MediaPipe Pose 实例轮流吃帧，测聚合吞吐。"""
import sys
import threading
import time

import cv2
import numpy as np
import mediapipe as mp


def run(n_workers=4, secs=8.0, complexity=0):
    cap = cv2.VideoCapture(6, cv2.CAP_V4L2)
    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"YUYV"))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

    stop = threading.Event()
    counts = [0] * n_workers
    lat = [0.0] * n_workers

    def worker(i):
        pose = mp.solutions.pose.Pose(static_image_mode=False, model_complexity=complexity,
                                      smooth_landmarks=True)
        q = queues[i]
        ts = 0
        while not stop.is_set():
            try:
                frame = q.pop(0)
            except IndexError:
                time.sleep(0.002)
                continue
            rgb = np.ascontiguousarray(frame[:, :, ::-1])
            t0 = time.perf_counter()
            ts += 33
            pose.process(rgb)
            lat[i] = time.perf_counter() - t0
            counts[i] += 1
        pose.close()

    global queues
    queues = [[] for _ in range(n_workers)]
    ths = [threading.Thread(target=worker, args=(i,), daemon=True) for i in range(n_workers)]
    for t in ths:
        t.start()

    t0 = time.time()
    n_sent = 0
    while time.time() - t0 < secs:
        ok, frame = cap.read()
        if not ok:
            continue
        # 派给最空的队列
        k = min(range(n_workers), key=lambda i: (len(queues[i]), counts[i]))
        if len(queues[k]) < 2:
            queues[k].append(frame)
            n_sent += 1
    stop.set()
    time.sleep(0.6)
    cap.release()
    total = sum(counts)
    print(f"workers={n_workers}  聚合 {total/secs:5.1f} FPS   "
          f"单帧耗时 ~{1000*sum(lat)/max(n_workers,1):.0f} ms   发出 {n_sent} 帧")


if __name__ == "__main__":
    for n in (1, 2, 4):
        run(n_workers=n, secs=6.0)
