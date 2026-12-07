#!/usr/bin/env python3
"""实时手势探针：跑 15 秒，每秒打印"这一秒里 Hands 到底看到几只手"。
用来区分：模型不работ / 手没进画面 / 手太小。
"""
import sys
import time

import cv2
import mediapipe as mp
import numpy as np

from camera import resolve_source

node = resolve_source("auto")
idx = int(str(node).replace("/dev/video", ""))
cap = cv2.VideoCapture(idx, cv2.CAP_V4L2)
cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"YUYV"))
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
print(f"camera {node} opened={cap.isOpened()}", flush=True)

hands = mp.solutions.hands.Hands(static_image_mode=False, max_num_hands=2,
                                 model_complexity=0, min_detection_confidence=0.3,
                                 min_tracking_confidence=0.3)
print("[probe] 请把张开的手掌举到相机前 40-60cm，保持 15 秒", flush=True)

t0 = time.time()
sec = 0
frames = 0
dets = 0
max_area = 0.0
t_sec = time.time()
while time.time() - t0 < 15:
    ok, f = cap.read()
    if not ok:
        continue
    frames += 1
    rgb = np.ascontiguousarray(cv2.cvtColor(f, cv2.COLOR_BGR2RGB))
    res = hands.process(rgb)
    if res.multi_hand_landmarks:
        dets += 1
        for hl in res.multi_hand_landmarks:
            xs = [p.x for p in hl.landmark]
            ys = [p.y for p in hl.landmark]
            area = (max(xs) - min(xs)) * (max(ys) - min(ys))
            max_area = max(max_area, area)
    if time.time() - t_sec >= 1.0:
        sec += 1
        print(f"[{sec:2d}s] 帧 {frames:3d}  检出 {dets:3d}  最大手面积 {max_area*100:5.1f}%", flush=True)
        frames = dets = 0
        max_area = 0.0
        t_sec = time.time()

cap.release()
hands.close()
print("done", flush=True)
