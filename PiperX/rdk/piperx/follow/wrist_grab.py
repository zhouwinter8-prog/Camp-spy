#!/usr/bin/env python3
"""抓一帧腕部相机画面（默认 /dev/video12）确认视角。"""
import sys
import time

import cv2

node = sys.argv[1] if len(sys.argv) > 1 else "12"
out = sys.argv[2] if len(sys.argv) > 2 else "/tmp/wrist.jpg"
idx = int(node)

cap = cv2.VideoCapture(idx, cv2.CAP_V4L2)
if not cap.isOpened():
    raise SystemExit(f"打不开 /dev/video{idx}")
cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"YUYV"))
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

n = 0
last = None
t0 = time.time()
while time.time() - t0 < 2.5:
    ok, f = cap.read()
    if ok:
        last = f
        n += 1
print(f"读帧 {n} 帧, shape={None if last is None else last.shape}")
if last is not None:
    cv2.imwrite(out, last)
    print("已保存", out)
cap.release()
