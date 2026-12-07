#!/usr/bin/env python3
"""抓一段彩色流，测帧率，存一张图。"""
import sys
import time

import cv2

from camera import resolve_source

arg = sys.argv[1] if len(sys.argv) > 1 else "auto"
out = sys.argv[2] if len(sys.argv) > 2 else "/tmp/cam_test.jpg"
src = resolve_source(arg)
idx = int(str(src).replace("/dev/video", "")) if isinstance(src, str) else src
print(f"使用节点: {src}")

cap = cv2.VideoCapture(idx, cv2.CAP_V4L2)
if not cap.isOpened():
    raise SystemExit(f"打不开 {src}")

cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"YUYV"))
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
cap.set(cv2.CAP_PROP_FPS, 30)
cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
print(f"negotiated: {w}x{h} @ {cap.get(cv2.CAP_PROP_FPS):.0f} fps, fourcc={int(cap.get(cv2.CAP_PROP_FOURCC))}")

t0 = time.time()
n = 0
last = None
while time.time() - t0 < 3.0:
    ok, frame = cap.read()
    if not ok:
        print("read fail")
        break
    last = frame
    n += 1
dt = time.time() - t0
print(f"frames={n} in {dt:.2f}s -> {n/dt:.1f} FPS, shape={None if last is None else last.shape}")

if last is not None:
    cv2.imwrite(out, last)
    print("saved", out)
    # 简单亮度统计，判断是不是黑屏
    print("mean brightness:", float(last.mean()))
cap.release()
