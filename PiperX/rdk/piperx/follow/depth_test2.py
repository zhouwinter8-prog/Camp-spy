#!/usr/bin/env python3
"""读腕部相机深度流 (Y16) ——修正解码：OpenCV 返回的是原始字节。"""
import time

import cv2
import numpy as np

cap = cv2.VideoCapture(6, cv2.CAP_V4L2)
cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"Y16 "))
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 400)
cap.set(cv2.CAP_PROP_CONVERT_RGB, 0)
cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
print(f"opened={cap.isOpened()} negotiated {w}x{h}")

t0 = time.time()
depth = None
n = 0
while time.time() - t0 < 2.0:
    ok, f = cap.read()
    if not ok:
        continue
    n += 1
    flat = f.reshape(-1)
    if flat.size % 2:
        continue
    arr = flat.view(np.uint16)
    total = arr.size
    if total % 640 == 0:
        depth = arr.reshape(-1, 640)
    elif total % w == 0:
        depth = arr.reshape(-1, w)
print(f"读帧 {n}, depth shape={None if depth is None else depth.shape}")

if depth is not None:
    d = depth.astype(np.int32)
    valid = d[(d > 0) & (d < 5000)]
    print(f"有效深度点 {valid.size}/{d.size}")
    if valid.size:
        print(f"深度 min/median/max = {valid.min()} / {int(np.median(valid))} / {valid.max()} mm")
    H, W = d.shape
    c = d[H//4:3*H//4, W//4:3*W//4]
    cv2_ = c[(c > 0) & (c < 5000)]
    if cv2_.size:
        print(f"中心区域 median = {int(np.median(cv2_))} mm")
cap.release()
